#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run the RMX2061 signing workflow on a trusted builder via a pinned SSH host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from manifest import ROOT
from sign_on_builder import MAX_KEY, MAX_REVIEW
from signing import digest, key_files, plan, policy_blockers, properties, read, require, slots, unique
from verify_ota_trust import ANDROID_TEST_CERT, der, verify


def git(*args):
    return subprocess.check_output(['git', '-C', ROOT, *args])


def ssh(host, command):
    require(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.@-]*', host), 'Use an SSH alias or user@host')
    return ['ssh', '-T', '-oBatchMode=yes', '-oStrictHostKeyChecking=yes', '-oForwardAgent=no',
            '-oClearAllForwardings=yes', '-oServerAliveInterval=30', '-oConnectTimeout=20', host, command]


def deploy(host, kit, revision):
    # The new VM needs neither GitHub credentials nor the kit's old history.
    # Include the tip and only its tree. Mark the tip shallow on the remote.
    paths = git('ls-tree', '-rz', '--name-only', revision).decode().split('\0')
    for path in filter(None, paths):
        require(not re.search(r'(^|/)(keys|\.local|artifacts|results|signing-inputs|recovery-kit)/|'
                              r'(^|/)(\.env(\..*)?|signing-review.json|signing-plan.json|inventory.json)$|'
                              r'\.(pem|pk8|key|jks|p12|pfx|zip|img|bin|der|p8|keystore|pkcs12|bundle|tar|gz)$',
                              path, re.I), 'Refusing to deploy a tree containing private or binary files')
    objects = revision.encode() + b'\n' + git('rev-list', '--objects', '--no-object-names', revision + '^{tree}')
    pack = subprocess.check_output(['git', '-C', ROOT, 'pack-objects', '--stdout'], input=objects)
    command = f'''set -eu
umask 077
mkdir -- {kit}
cd {kit}
git init -q
git index-pack --stdin >/dev/null
echo {revision} > .git/shallow
git checkout -q --detach {revision}
test "$(git rev-parse HEAD)" = {revision}
test -z "$(git status --porcelain)"
'''
    subprocess.run(ssh(host, command), input=pack, check=True)
    print(f'Deployed {revision} to {host}:{kit}')


def outside(path):
    path = path.expanduser().resolve()
    require(path != ROOT and ROOT not in path.parents, 'Keep review, keys and outputs outside the kit')
    return path


def message(stream):
    line = stream.readline(MAX_REVIEW + 1)
    require(len(line) <= MAX_REVIEW and line.endswith(b'\n'), 'Incomplete builder response')
    return json.loads(line, object_pairs_hook=unique)


def local_plan(reviewed, revision):
    require(reviewed['kit_revision'] == revision, 'Use the kit revision that produced this export')
    expected = dict(reviewed, review=slots(reviewed['target']))
    commands = plan(expected, reviewed)
    require(not commands['policy_blockers'], 'Signing blocked: ' + ', '.join(commands['policy_blockers']))
    return commands


def prepare(response, revision, review_path, reuse=None):
    require(response['kit_revision'] == revision and response['review'] == slots(response['target']),
            'Unexpected inventory')
    blockers = policy_blockers(response['target'])
    require(not blockers, 'Signing blocked: ' + ', '.join(blockers))
    if reuse:
        previous = json.loads(outside(reuse).read_text(), object_pairs_hook=unique)
        # Reuse only the operator's aliases. Never carry old input hashes or
        # silently approve a newly installed package, role or trust setting.
        def policy(report):
            return {k: v for k, v in report['target'].items() if k != 'incremental'}
        require(previous['schema'] == response['schema'] and policy(previous) == policy(response),
                'Package or signing policy changed; prepare a fresh review without --reuse')
        response['review'] = previous['review']
        local_plan(response, revision)
    with outside(review_path).open('x') as f:
        json.dump(response, f, indent=2, sort_keys=True)
        f.write('\n')
    print('Review build', response['target']['incremental'], 'and input hashes in', review_path)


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


def check_keys(files):
    """Validate the noninteractive keys locally. Only public output is captured."""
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


def transfer(cmd, reviewed, files, ota):
    # This list comes from the operator's reviewed local map. The server cannot
    # request additional filenames, change aliases or supply a key directory.
    line = json.dumps(reviewed, sort_keys=True).encode() + b'\n'
    require(len(line) <= MAX_REVIEW, 'Review too large')
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            proc.stdin.write(line)
            proc.stdin.flush()
            require(message(proc.stdout) == {'ready': hashlib.sha256(line).hexdigest()},
                    'Builder did not confirm the exact review')
            for data in files.values():
                proc.stdin.write(f'{len(data)}\n'.encode())
                proc.stdin.write(data)
            proc.stdin.close()
            receipt = message(proc.stdout)
            left = receipt['size']
            require(isinstance(left, int) and 0 < left <= 10 << 30, 'Invalid download size')
            h = hashlib.sha256()
            with ota.open('xb') as dest:
                while left:
                    chunk = proc.stdout.read(min(1 << 20, left))
                    require(chunk, 'Interrupted download')
                    h.update(chunk)
                    dest.write(chunk)
                    left -= len(chunk)
            require(not proc.stdout.read(1) and proc.wait() == 0 and h.hexdigest() == receipt['sha256'],
                    'Transfer or checksum failure')
        except BaseException:
            proc.terminate()
            raise


def sign(cmd, revision, review_path, keys, output):
    reviewed = json.loads(outside(review_path).read_text(), object_pairs_hook=unique)
    local_plan(reviewed, revision)
    review = reviewed['review']
    keys, output = outside(keys), outside(output)
    require(not output.exists() and output.parent.is_dir() and keys not in output.parents,
            'Choose a new output directory outside the key folder')
    require(keys.is_dir() and keys.stat().st_uid == os.getuid() and not keys.stat().st_mode & 0o077,
            'Use a private user-owned key directory (0700)')
    cert = review['certificates'][review['ota_signer']] + '.x509.pem'
    # Validate the entire local set before opening the signing connection.
    files = {name: load_file(keys, name) for name in key_files(review)}
    check_keys(files)
    public = files[cert]
    fingerprint = hashlib.sha256(der(public)).hexdigest()
    print('Local OTA signer SHA-256:', fingerprint, flush=True)
    with TemporaryDirectory(dir=output.parent, prefix='.sign-') as tmp:
        stage = Path(tmp)
        ota = stage / 'ota.zip'
        pinned = stage / 'ota.x509.pem'
        pinned.write_bytes(public)
        transfer(cmd, reviewed, files, ota)
        verify(ota, pinned)
        subprocess.run([sys.executable, ROOT / 'scripts/verify-build.py', ota], check=True)
        with ZipFile(ota) as archive:
            meta = properties(archive, 'META-INF/com/android/metadata')
            require(meta['post-build-incremental'] == reviewed['target']['incremental'], 'Wrong build returned')
            # The worker checks byte equality with IMAGES/recovery.img before sending.
            (stage / 'recovery.img').write_bytes(read(archive, 'recovery.img', 96 << 20))
        (stage / 'SHA256SUMS').write_text(''.join(
            f'{digest(stage / name)}  {name}\n' for name in ('ota.zip', 'recovery.img', pinned.name)))
        require(not output.exists(), 'Output directory already exists')
        stage.rename(output)
    print('Verified private candidate:', output)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('host', help='Trusted SSH alias configured locally')
    cli.add_argument('--kit', default='rmx-kit', help='Remote kit path, relative to home or absolute')
    actions = cli.add_subparsers(dest='action', required=True)
    actions.add_parser('deploy', help='Copy the current clean kit into a new directory')
    actions.add_parser('check', help='Verify VM prerequisites without sending any keys')
    build = actions.add_parser('build', help='Build and export signing inputs on a prepared VM')
    build.add_argument('source', type=Path, help='Absolute path to the pinned Android checkout on the VM')
    build.add_argument('--jobs', type=int, default=12)
    for name in ('prepare', 'sign'):
        action = actions.add_parser(name, help='Create a local review from the export' if name == 'prepare'
                                    else 'Sign on the trusted VM and verify the returned OTA locally')
        action.add_argument('inputs', help='Absolute builder path to a --signing-inputs run')
        action.add_argument('review', type=Path, help='Local signing-review.json')
        if name == 'prepare':
            action.add_argument('--reuse', type=Path, help='Reuse aliases from an unchanged earlier review')
        else:
            action.add_argument('--keys', required=True, type=Path)
            action.add_argument('--output', required=True, type=Path)
            action.add_argument('--trust-builder', action='store_true', required=True,
                                help='Allow this VM to handle the reviewed private keys temporarily')
    args = cli.parse_args()
    os.umask(0o077)
    require(not git('status', '--porcelain'), 'Commit or isolate kit changes before connecting')
    revision = git('rev-parse', 'HEAD').decode().strip()
    require(re.fullmatch('[0-9a-f]{40}', revision), 'Expected a Git SHA-1 commit ID')
    require(re.fullmatch(r'[a-zA-Z0-9_/][a-zA-Z0-9_./-]*', args.kit) and '..' not in Path(args.kit).parts,
            'Invalid builder kit path')
    if args.action == 'deploy':
        deploy(args.host, args.kit, revision)
        return
    if args.action == 'build':
        require(args.source.is_absolute() and 1 <= args.jobs <= 20, 'Use an absolute source path and 1–20 jobs')
        check = shlex.join(['python3', '-B', 'scripts/sign_on_builder.py', 'check', revision])
        build = shlex.join(['bash', 'scripts/build.sh', str(args.source), '--signing-inputs'])
        subprocess.run(ssh(args.host, f'cd {args.kit} && {check} && BUILD_JOBS={args.jobs} {build}'),
                       stdin=subprocess.DEVNULL, check=True)
        return
    argv = ['python3', '-B', 'scripts/sign_on_builder.py', args.action, revision]
    if args.action != 'check':
        require(Path(args.inputs).is_absolute(), 'Use an absolute input path')
        argv.append(args.inputs)
    cmd = ssh(args.host, f'cd {args.kit} && exec {shlex.join(argv)}')
    if args.action == 'sign':
        sign(cmd, revision, args.review, args.keys, args.output)
    else:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL) as proc:
            response = message(proc.stdout)
            require(not proc.stdout.read(1) and proc.wait() == 0, 'Builder check failed')
        if args.action == 'check':
            require(response == {'revision': revision}, 'Wrong builder revision')
            print('Builder prerequisites and kit revision verified.')
        else:
            prepare(response, revision, args.review, args.reuse)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit(f'Builder command failed: {exc}')
