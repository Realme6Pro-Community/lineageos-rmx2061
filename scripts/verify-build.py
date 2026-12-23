#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline structural checks for a local RMX2061 build. No signature or hardware verification."""
import argparse
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from check_recovery import check

LIMITS = {'boot': 64 << 20, 'recovery': 96 << 20, 'dtbo': 24 << 20,
          'vbmeta': 65536, 'vbmeta_system': 65536}
LOGICAL = {'system', 'system_ext', 'vendor', 'product', 'odm'}


def verify(path):
    with ZipFile(path) as ota:
        if len(ota.namelist()) != len(set(ota.namelist())):
            raise ValueError('Duplicate ZIP entries')
        meta = dict(line.split('=', 1) for line in ota.read('META-INF/com/android/metadata').decode().splitlines() if line)
        if (meta.get('pre-device') != 'RMX2061' or meta.get('post-sdk-level') != '37'
                or meta.get('ota-type') != 'BLOCK' or meta.get('ota-wipe') == 'yes'
                or 'pre-build' in meta or 'pre-build-incremental' in meta):
            raise ValueError('Expected full RMX2061 SDK 37 block OTA without forced wipe')
        script = ota.read('META-INF/com/google/android/updater-script').decode()
        targets = set(re.findall(r'/dev/block/[^"\s]*/by-name/([\w.-]+)', script))
        if ('getprop("ro.product.device") == "RMX2061"' not in script or
                targets != set(LIMITS) - {'recovery'} or re.search(r'\bformat\s*\(', script)):
            raise ValueError('Unexpected installer assertion, partition targets or format command')
        for name, limit in LIMITS.items():
            if not 0 < ota.getinfo(name + '.img').file_size <= limit:
                raise ValueError(f'Invalid size for {name}')
        ops = ota.read('dynamic_partitions_op_list').decode().splitlines()
        sizes = {}
        for op in ops:
            if op.startswith('resize '):
                _, name, size = op.split()
                if name in sizes or int(size) <= 0:
                    raise ValueError(f'Unexpected resize for {name}')
                sizes[name] = int(size)
        if set(sizes) != LOGICAL or sum(sizes.values()) > 8178892800:
            raise ValueError('Unexpected logical partitions or group overflow')
        check(ota.read('recovery.img'))
        corrupt = ota.testzip()
        if corrupt:
            raise ValueError(f'Corrupt ZIP entry: {corrupt}')
        print(f"{path.name}: layout and CRCs passed; incremental {meta['post-build-incremental']}")


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('zip', type=Path)
    try:
        verify(cli.parse_args().zip)
    except (BadZipFile, OSError, ValueError, KeyError) as exc:
        cli.exit(1, f'OTA check failed: {exc}\n')
