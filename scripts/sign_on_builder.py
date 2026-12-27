#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Linux side of builder.py. Standard output is reserved for the SSH protocol."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import signal
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from apex_inventory import scan
from manifest import ROOT
from signing import FEED_URL, check_zip, digest, inventory, key_files, plan, properties, read, require, unique
from verify_ota_trust import der

MAX_KEY = 128 * 1024
MAX_REVIEW = 8 << 20


def send(message):
    print(json.dumps(message, sort_keys=True), flush=True)


def preflight():
    require(platform.system() == 'Linux' and platform.machine() == 'x86_64' and os.geteuid() != 0,
            'Use an unprivileged Linux x86-64 builder')
    for tool in ('java', 'openssl', 'findmnt', 'unzip', 'zip', 'python3', 'git', 'repo'):
        require(shutil.which(tool), f'Missing {tool}; run scripts/setup.sh on the builder')
    fs = subprocess.check_output(['findmnt', '-no', 'FSTYPE', '-T', '/dev/shm'], text=True)
    require(fs.strip() == 'tmpfs' and os.access('/dev/shm', os.W_OK), 'Need writable tmpfs at /dev/shm')
    require(len(Path('/proc/swaps').read_text().splitlines()) == 1, 'Use a builder without active swap')
    require(not subprocess.check_output(['git', '-C', ROOT, 'status', '--porcelain']), 'Dirty builder kit')
    return subprocess.check_output(['git', '-C', ROOT, 'rev-parse', 'HEAD'], text=True).strip()


def unpack_tools(archive, dest, review):
    # The original public certs must be accessible relative to the tools' cwd
    # or releasetools can silently skip mac_permissions.xml substitutions.
    with ZipFile(archive) as z:
        check_zip(z, [name + '.x509.pem' for name in review['certificates']])
        for entry in z.infolist():
            mode = entry.external_attr >> 16
            require(not stat.S_ISLNK(mode), 'Unexpected symlink in otatools')
            if entry.is_dir():
                continue
            path = dest / entry.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            with z.open(entry) as src, path.open('xb') as out:
                shutil.copyfileobj(src, out)
            if entry.filename.startswith('bin/') or mode & 0o111:
                path.chmod(0o700)


def receive_keys(stream, directory, names):
    # Only the locally derived filenames are used. No archive or client paths.
    for name in names:
        header = stream.readline(12)
        require(header.endswith(b'\n') and header[:-1].isdigit(), 'Invalid key frame')
        size = int(header)
        require(0 < size <= MAX_KEY, 'Invalid key length')
        data = stream.read(size)
        require(len(data) == size, 'Interrupted key transfer')
        with (directory / name).open('xb') as f:
            f.write(data)
    require(not stream.read(1), 'Unexpected trailing input')


def run(argv, cwd, temp):
    # Do not inherit Android build variables, credentials or a password file.
    java = shutil.which('java')
    require(java, 'Java runtime missing')
    env = {'HOME': str(temp), 'TMPDIR': str(temp), 'LANG': 'C.UTF-8',
           'PATH': f'{cwd}/bin:{Path(java).parent}:/usr/bin:/bin', 'ANDROID_HOST_OUT': str(cwd)}
    print('Running', Path(argv[0]).name, file=sys.stderr, flush=True)
    # Releasetools can be very verbose. Do not send their logs down the key channel.
    subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=True, timeout=3600)


def verify_images(signed, work, keys, aliases, execute):
    images = work / 'images'
    images.mkdir()
    with ZipFile(signed) as z:
        check_zip(z, [])
        for part in ('boot', 'recovery', 'dtbo', 'vbmeta', 'vbmeta_system', 'system',
                     'system_ext', 'product', 'vendor', 'odm'):
            name = part + '.img'
            with z.open('IMAGES/' + name) as src, (images / name).open('xb') as out:
                shutil.copyfileobj(src, out, 1 << 20)
    # RMX2061 has a separate recovery chain. The main image chains
    # vbmeta_system in rollback location 1, potentially with a different key.
    child = images / 'system.avbpubkey'
    execute(['avbtool', 'extract_public_key', '--key', keys / (aliases['vbmeta_system'] + '.pem'),
             '--output', child])
    for part in ('vbmeta_system', 'recovery', 'vbmeta'):
        args = ['avbtool', 'verify_image', '--image', images / (part + '.img'),
                '--key', keys / (aliases[part] + '.pem')]
        if part == 'vbmeta':
            args += ['--expected_chain_partition', f'vbmeta_system:1:{child}']
        execute(args)
    return images


def sign(folder, work, keys, review, commands):
    tools = work / 'tools'
    temp = work / 'tmp'
    temp.mkdir()
    execute = lambda argv: run(argv, tools, temp)
    signer = review['certificates'][review['ota_signer']]
    expected = der((keys / (signer + '.x509.pem')).read_bytes())
    signed = work / 'signed-target-files.zip'
    ota = work / 'ota.zip'

    def invoke(tool, source, dest):
        options = [arg.replace('@KEYS@/', str(keys) + '/') for arg in commands[tool][:-2]]
        execute([tools / 'bin' / tool, '-p', tools, *options, source, dest])

    invoke('sign_target_files_apks', folder / 'target-files.zip', signed)
    with ZipFile(signed) as z:
        require(properties(z, 'SYSTEM/build.prop').get('lineage.updater.uri') == FEED_URL
                and 'SYSTEM_EXT/priv-app/Updater/Updater.apk' in z.namelist(),
                'Signed target files lost the community Updater configuration')
        for name in ('SYSTEM/etc/security/otacerts.zip', 'RECOVERY/RAMDISK/system/etc/security/otacerts.zip'):
            with ZipFile(io.BytesIO(read(z, name))) as store:
                check_zip(store, [])
                certs = [der(read(store, n, 65536)) for n in store.namelist() if not n.endswith('/')]
                require(certs == [expected], f'Unexpected trust in signed {name}')
    images = verify_images(signed, work, keys, review['avb'], execute)
    invoke('ota_from_target_files', signed, ota)
    with ZipFile(ota) as z:
        for part in ('recovery.img', 'boot.img', 'dtbo.img', 'vbmeta.img', 'vbmeta_system.img'):
            require(hashlib.sha256(read(z, part, 96 << 20)).hexdigest() == digest(images / part),
                    f'OTA differs from signed target files: {part}')
    return ota


def serve(folder, report, stream):
    line = stream.readline(MAX_REVIEW + 1)
    require(len(line) <= MAX_REVIEW and line.endswith(b'\n'), 'Invalid review size')
    reviewed = json.loads(line, object_pairs_hook=unique)
    commands = plan(report, reviewed)
    require(not commands['policy_blockers'], 'Signing blocked: ' + ', '.join(commands['policy_blockers']))
    require(shutil.disk_usage(folder).free >= 40 << 30, 'Need 40 GiB of free signing scratch space')
    review = reviewed['review']
    with TemporaryDirectory(prefix='.rmx-sign-', dir=folder) as scratch:
        work = Path(scratch)
        unpack_tools(folder / 'otatools.zip', work / 'tools', review)
        nested = report['target'].get('nested_apks')
        require(nested is not None, 'Missing nested APK inventory; re-export signing inputs')
        require(scan(folder / 'target-files.zip', work / 'tools/bin') == nested,
                'Nested APK inventory changed')
        with TemporaryDirectory(prefix='rmx-keys-', dir='/dev/shm') as private:
            names = key_files(review)
            keys = Path(private)
            signal.alarm(120)
            try:
                send({'ready': hashlib.sha256(line).hexdigest()})
                receive_keys(stream, keys, names)
            finally:
                signal.alarm(0)
            ota = sign(folder, work, keys, review, commands)
        # Remove the staging directory before the potentially slow download.
        send({'size': ota.stat().st_size, 'sha256': digest(ota)})
        with ota.open('rb') as src:
            shutil.copyfileobj(src, sys.stdout.buffer, 1 << 20)


def stop(sig, frame):
    raise SystemExit(128 + sig)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=('check', 'prepare', 'sign'))
    cli.add_argument('revision')
    cli.add_argument('folder', nargs='?', type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGHUP, stop)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGALRM, stop)
    require(preflight() == args.revision, 'Builder kit revision differs from the Mac')
    if args.action == 'check':
        send({'revision': args.revision})
        return
    require(args.folder and args.folder.is_absolute(), 'Supply an absolute signing export path')
    folder = args.folder.resolve(strict=True)
    require(folder.is_dir() and folder.stat().st_uid == os.geteuid() and not folder.stat().st_mode & 0o077,
            'Use the private 0700 export directory created by build.sh')
    require(' ' not in str(folder) and ROOT not in folder.parents and folder != ROOT,
            'Use a private export directory outside the kit')
    report = inventory(folder)
    require(report['kit_revision'] == args.revision, 'Export came from another kit revision')
    if args.action == 'prepare':
        send(report)
    else:
        serve(folder, report, sys.stdin.buffer)


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f'{Path(exc.cmd[0]).name} failed (status {exc.returncode}); no output accepted')
    except subprocess.TimeoutExpired:
        sys.exit('Signing tool timed out; no output accepted')
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as exc:
        sys.exit(f'Builder stopped: {exc}')
