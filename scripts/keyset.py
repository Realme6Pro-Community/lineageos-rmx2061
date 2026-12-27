#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Local RMX2061 signing-key generation, authenticated backup and recovery."""
import argparse
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import warnings
from zipfile import BadZipFile, ZipFile

from manifest import ROOT
from signing import check_zip, key_files, plan, read, require, slots, unique
from sign_on_builder import MAX_KEY, MAX_REVIEW
from verify_ota_trust import ANDROID_TEST_CERT, der

MAX_ARCHIVE = 32 << 20
REVIEW = 'signing-review.json'


def outside(path):
    path = path.expanduser()
    require(not path.is_symlink(), 'Choose a direct path, not a symbolic link')
    path = path.resolve()
    require(path != ROOT and ROOT not in path.parents, 'Keep review, keys and outputs outside the kit')
    return path


def review_map(doc):
    require(doc['schema'] == 1, 'Unsupported signing review version')
    expected = dict(doc, review=slots(doc['target']))
    commands = plan(expected, doc)
    require(not commands['policy_blockers'], 'Signing blocked: ' + ', '.join(commands['policy_blockers']))
    review = doc['review']
    require(set(review['avb']) == {'vbmeta', 'vbmeta_system', 'recovery'}, 'Unexpected AVB roles')
    names = key_files(review)
    require(len({n.casefold() for n in names}) == len(names), 'Key names must also be unique on macOS')
    return review


def load_file(directory, name):
    with os.fdopen(os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        st = os.fstat(f.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and 0 < st.st_size <= MAX_KEY,
                f'Expected a regular user-owned file: {name}')
        if not name.endswith('.x509.pem'):
            require(not st.st_mode & 0o077, f'Private file must be owner-only: {name}')
        data = f.read(MAX_KEY + 1)
        require(len(data) == st.st_size, 'Key file changed during read')
        return data


def load_directory(directory, review):
    require(directory.is_dir() and directory.stat().st_uid == os.getuid() and not directory.stat().st_mode & 0o077,
            'Use a private user-owned key directory (0700)')
    return {name: load_file(directory, name) for name in key_files(review)}


def check_keys(files):
    """Validate noninteractive keys. Only public output is captured during checks."""
    def public(name, *args):
        result = subprocess.run(['openssl', *args], input=files[name], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=20)
        require(result.returncode == 0 and result.stdout, f'Cannot read {name} noninteractively')
        return result.stdout

    seen = set()
    for name in files:
        if name.endswith('.x509.pem'):
            continue
        args = ['pkey', '-pubout', '-passin', 'pass:']
        if name.endswith('.pk8'):
            cert = name[:-4] + '.x509.pem'
            require(hashlib.sha256(der(files[cert])).hexdigest() != ANDROID_TEST_CERT,
                    'Known Android test certificate in signing set')
            identity = public(name, *args, '-inform', 'DER')
            require(identity == public(cert, 'x509', '-noout', '-pubkey'),
                    f'Certificate does not match {name}')
        else:
            identity = public(name, *args)
        require(identity not in seen, f'Same key under multiple filenames: {name}')
        seen.add(identity)


def check_permanent_review(review):
    aliases = [alias.casefold() for group in ('certificates', 'external_apks', 'apex_containers',
                                               'apex_payloads', 'avb') for alias in review[group].values()]
    require(len(aliases) == len(set(aliases)), 'Use distinct aliases for permanent signing roles')
    require(not any('rehearsal' in a or 'disposable' in a for a in aliases),
            'Replace rehearsal aliases before creating permanent keys')


def generate(review, *, permanent):
    """Keep private material in memory and pass it to OpenSSL over pipes."""
    def openssl(*args, data=b''):
        return subprocess.check_output(['openssl', *args], input=data, stderr=subprocess.DEVNULL, timeout=180)

    if permanent:
        days, subject = '10000', '/O=Realme6Pro Community/CN=RMX2061 release'
    else:
        days, subject = '7', '/O=RMX2061/CN=DISPOSABLE signing rehearsal'
    files = {}
    containers = set(review['apex_containers'].values())
    names = [n for n in key_files(review) if not n.endswith('.x509.pem')]
    for index, name in enumerate(names, 1):
        apk = name.endswith('.pk8')
        bits = 2048 if apk and name[:-4] not in containers else 4096
        pem = openssl('genpkey', '-algorithm', 'RSA', '-pkeyopt', f'rsa_keygen_bits:{bits}')
        if apk:
            files[name] = openssl('pkcs8', '-topk8', '-nocrypt', '-outform', 'DER', data=pem)
            files[name[:-4] + '.x509.pem'] = openssl(
                'req', '-new', '-x509', '-sha256', '-days', days, '-key', '/dev/stdin',
                '-subj', subject, data=pem)
        else:
            files[name] = pem
        if index % 10 == 0 or index == len(names):
            print(f'Generated {index}/{len(names)} signing keys.', flush=True)
    return files


def age():
    try:
        import pyrage
    except ImportError as exc:
        raise ValueError('Install scripts/requirements-keys.txt in a local virtual environment') from exc
    return pyrage


def prompt(confirm=False):
    # Do not allow getpass to fall back to echoed terminal or piped input.
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            password = getpass.getpass('Backup passphrase: ')
            if confirm:
                require(len(password.strip()) >= 16, 'Use a long, unique passphrase (minimum 16 characters)')
                require(password == getpass.getpass('Repeat passphrase: '), 'Passphrases differ')
    except (getpass.GetPassWarning, EOFError) as exc:
        raise ValueError('A private interactive terminal is required') from exc
    require(password, 'Missing passphrase')
    return password


def unpack(ciphertext, password):
    lib = age()
    require(0 < len(ciphertext) <= MAX_ARCHIVE, 'Invalid archive size')
    try:
        payload = lib.passphrase.decrypt(ciphertext, password)
    except lib.DecryptError as exc:
        raise ValueError('Cannot authenticate backup: incorrect passphrase or damaged archive') from exc
    with ZipFile(io.BytesIO(payload)) as z:
        check_zip(z, [REVIEW])
        require(sum(i.file_size for i in z.infolist()) <= MAX_ARCHIVE, 'Oversized archive contents')
        doc = json.loads(read(z, REVIEW, MAX_REVIEW), object_pairs_hook=unique)
        names = key_files(review_map(doc))
        require(set(z.namelist()) == {REVIEW, *names}, 'Unexpected or missing backup entries')
        files = {name: read(z, name, MAX_KEY) for name in names}
    check_keys(files)
    return doc, files


def unlock(path):
    age()
    require(path.is_file() and path.stat().st_size <= MAX_ARCHIVE, 'Expected a local .age backup')
    return unpack(path.read_bytes(), prompt())


def save(path, doc, files, password):
    require(path.suffix == '.age' and not path.exists(), 'Choose a new .age file')
    require(len(password.strip()) >= 16, 'Use a long, unique passphrase (minimum 16 characters)')
    require(set(files) == set(key_files(review_map(doc))), 'Key set differs from review')
    check_keys(files)
    payload = io.BytesIO()
    with ZipFile(payload, 'w') as z:
        z.writestr(REVIEW, json.dumps(doc, sort_keys=True))
        for name, data in files.items():
            z.writestr(name, data)
    lib = age()
    try:
        encrypted = lib.passphrase.encrypt(payload.getvalue(), password)
    except lib.EncryptError as exc:
        raise ValueError('Backup encryption failed') from exc
    # Verify the actual file, then link it into place without replacing a backup.
    with TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / 'backup'
        stage.write_bytes(encrypted)
        stage.chmod(0o600)
        require(unpack(stage.read_bytes(), password) == (doc, files), 'Backup round trip failed')
        os.link(stage, path)


def restore(dest, doc, files):
    require(not dest.exists(), 'Restore needs a new directory')
    require(set(files) == set(key_files(review_map(doc))), 'Key set differs from review')
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)
        for name, data in {**files, REVIEW: json.dumps(doc, indent=2, sort_keys=True).encode()}.items():
            with os.fdopen(os.open(stage / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as out:
                out.write(data)
        require(load_directory(stage, doc['review']) == files, 'Restored bytes differ')
        require(not dest.exists(), 'Restore destination exists')
        stage.rename(dest)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest='action', required=True)
    for name, help_text in [('setup', 'Generate keys in a new encrypted archive'),
                            ('backup', 'Back up the reviewed files from an unlocked directory'),
                            ('verify', 'Decrypt and check the archive in memory'),
                            ('restore', 'Write unlocked keys to a new private directory')]:
        action = actions.add_parser(name, help=help_text)
        if name == 'setup':
            mode = action.add_mutually_exclusive_group(required=True)
            mode.add_argument('--disposable', action='store_true', help='Seven-day rehearsal certificates')
            mode.add_argument('--permanent', action='store_true', help='One-time release key setup')
        if name in ('setup', 'backup'):
            action.add_argument('review', type=Path)
        if name == 'backup':
            action.add_argument('directory', type=Path)
        action.add_argument('archive', type=Path)
        if name == 'restore':
            action.add_argument('destination', type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    path = outside(args.archive)
    if args.action in ('setup', 'backup'):
        require(path.suffix == '.age' and not path.exists() and path.parent.is_dir(), 'Choose a new .age file')
        doc = json.loads(outside(args.review).read_text(), object_pairs_hook=unique)
        review = review_map(doc)
        if args.action == 'setup' and args.permanent:
            check_permanent_review(review)
            print('Creating permanent RMX2061 signing keys. Keep this archive for every future update.')
            print('Encrypted backup:', path, flush=True)
        age()
        password = prompt(confirm=True)
        if args.action == 'setup':
            if args.disposable:
                print('Generating DISPOSABLE identities for a rehearsal only.', flush=True)
            files = generate(review, permanent=args.permanent)
        else:
            files = load_directory(outside(args.directory), review)
        print('Encrypting and verifying the backup...', flush=True)
        save(path, doc, files, password)
        print('Saved encrypted backup:', path)
    else:
        doc, files = unlock(path)
        if args.action == 'restore':
            restore(outside(args.destination), doc, files)
            print('Restored unlocked files. Protect the directory and remove it after use.')
    review = doc['review']
    cert = review['certificates'][review['ota_signer']] + '.x509.pem'
    print('Verified', len(files), 'key/certificate files. OTA certificate SHA-256:',
          hashlib.sha256(der(files[cert])).hexdigest())


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit(f'Key operation stopped: {exc}')
