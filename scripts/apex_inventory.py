#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""List nested APKs on the Linux builder using reviewed Android host tools."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

from signing import packages, require


def scan(target, tools):
    result = {}
    with ZipFile(target) as archive, tempfile.TemporaryDirectory() as work:
        data = packages(archive)
        for name, row in data['apexes'].items():
            path = data['installed'][name]
            # An untouched presigned module is reviewed as a whole.
            if row['payload'] == 'PRESIGNED':
                result[name] = []
                continue
            apex = Path(work) / 'module.apex'
            with archive.open(path) as src, apex.open('wb') as dest:
                shutil.copyfileobj(src, dest, 1 << 20)
            if path.endswith('.capex'):
                compressed = apex.rename(Path(work) / 'module.capex')
                with ZipFile(compressed) as outer, outer.open('original_apex') as src, apex.open('wb') as dest:
                    shutil.copyfileobj(src, dest, 1 << 20)
            with ZipFile(apex) as module:
                with module.open('apex_pubkey') as public:
                    require(int.from_bytes(public.read(4), 'big') == 4096,
                            f'Review unsupported APEX payload key size: {name}')
            listing = subprocess.check_output([tools / 'deapexer', '--debugfs_path', tools / 'debugfs_static',
                                               '--fsckerofs_path', tools / 'fsck.erofs', 'list', apex],
                                              text=True, timeout=90)
            require(listing.strip(), f'No APEX file listing: {name}')
            result[name] = sorted(Path(item).name for item in listing.splitlines() if item.endswith('.apk'))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path)
    parser.add_argument('tools', type=Path, help='Matched host bin directory')
    args = parser.parse_args()
    print(json.dumps(scan(args.target, args.tools.resolve()), sort_keys=True, indent=2))
