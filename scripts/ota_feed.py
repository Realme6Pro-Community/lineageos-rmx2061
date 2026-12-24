#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Prepare a LineageOS 24 Updater feed for a reviewed, same-signer GitHub Release."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import BadZipFile, ZipFile

from check_recovery import ramdisk_files
from manifest import ROOT
from signing import REPOSITORY, digest, read, require
from verify_ota_trust import verify


def metadata(archive):
    raw = read(archive, 'META-INF/com/android/metadata').decode()
    values = {}
    for line in raw.splitlines():
        if not line:
            continue
        name, sep, value = line.partition('=')
        require(sep and name not in values, 'Invalid or duplicate OTA metadata')
        values[name] = value
    require(values['ota-type'] == 'BLOCK' and values['pre-device'] == 'RMX2061'
            and values['post-sdk-level'] == '37', 'Wrong OTA device, type or Android version')
    require(not any(k in values for k in ('pre-build', 'pre-build-incremental', 'ota-downgrade',
                                          'ota-wipe', 'spl-downgrade')), 'Expected a full, non-wipe update')
    require(re.fullmatch('[0-9]{1,18}', values['post-build-incremental']), 'Unexpected incremental ID')
    stamp = int(values['post-timestamp'])
    require(0 < stamp < 2**63, 'Invalid OTA timestamp')
    patch = date.fromisoformat(values['post-security-patch-level'])
    # The inherited vendor fingerprint does not identify the LineageOS channel.
    props = dict(ramdisk_files(read(archive, 'recovery.img', 96 << 20)))['prop.default']
    for key, value in {'ro.lineage.device': 'RMX2061', 'ro.lineage.releasetype': 'UNOFFICIAL',
                       'ro.lineage.build.version': '24.0', 'ro.build.version.sdk': '37',
                       'ro.build.date.utc': str(stamp), 'ro.build.version.security_patch': patch.isoformat(),
                       'ro.build.version.incremental': values['post-build-incremental']}.items():
        require({line.partition('=')[2] for line in props.splitlines() if line.startswith(key + '=')} == {value},
                f'Recovery and OTA disagree on {key} or unsupported update channel')
    return stamp, values['post-build-incremental'], patch


def inspect(path, certificate):
    require(0 < path.stat().st_size < 2 << 30, 'GitHub release assets must be under 2 GiB')
    verify(path, certificate)
    subprocess.run([sys.executable, ROOT / 'scripts/verify-build.py', path], check=True)
    with ZipFile(path) as archive:
        return metadata(archive)


def generate(previous, candidate, certificate, tag):
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}', tag) and '..' not in tag,
            'Use a simple immutable release tag')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*\.zip', candidate.name), 'Invalid asset name')
    subject = subprocess.check_output(['openssl', 'x509', '-in', certificate, '-noout', '-subject'])
    require(b'DISPOSABLE' not in subject.upper(), 'Never advertise a disposable rehearsal build')
    old_stamp, old_id, old_patch = inspect(previous, certificate)
    stamp, incremental, patch = inspect(candidate, certificate)
    require(stamp > old_stamp and incremental != old_id, 'Updater requires a newer, distinct build')
    require(patch >= old_patch, 'Security patch level went backwards')
    # The pinned Updater consumes a JSON array and uses the first file. This
    # device uses recovery block OTAs, with no A/B streaming payload ranges.
    asset = {'filename': candidate.name, 'sha256': digest(candidate), 'size': candidate.stat().st_size,
             'url': f'https://github.com/{REPOSITORY}/releases/download/{tag}/{candidate.name}',
             'os_patch_level': patch.isoformat(), 'os_sdk_level': 37}
    return [{'datetime': stamp, 'type': 'unofficial', 'version': '24.0', 'files': [asset]}]


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('previous', type=Path, help='Previously installed signed baseline ZIP')
    cli.add_argument('candidate', type=Path, help='New signed ZIP with its exact release asset filename')
    cli.add_argument('--certificate', required=True, type=Path, help='Independently trusted public OTA certificate')
    cli.add_argument('--tag', required=True, help='GitHub release tag for the new ZIP')
    cli.add_argument('--output', required=True, type=Path, help='New private JSON preview outside the kit')
    args = cli.parse_args()
    try:
        require(ROOT not in args.output.resolve().parents, 'Prepare outside the kit before publishing')
        result = generate(args.previous, args.candidate, args.certificate, args.tag)
        with args.output.open('x') as f:
            json.dump(result, f, indent=2)
            f.write('\n')
        print('Local preview only. Confirm the uploaded file size and SHA-256 before updating ota.json.')
    except (OSError, BadZipFile, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        cli.exit(1, f'Cannot prepare feed: {exc}\n')
