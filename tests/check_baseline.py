#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the tested RMX2061 trees and the subsequent candidate changes separately."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from patches import ROOT, git, load_series, validate

# Original upstream tree (before device patches), then the tested source tree.
TREES = {
    'device/realme/RMX2061': ('de144eca135c34adfaa8a776ff1169f246dd2079',
                            'b2343816c2db2e5e0f9480e99a7580de964c1e14'),
    'device/realme/sm7125-common': ('a8e1b6bdd12b9a1a3618cbcbfed871378c33595c',
                                  '4842604e805f0341aa0971b1c5c186991db43b5a'),
    'kernel/realme/sm7125': ('301bbf9c1997952489ac95c8777d2dd4eb61f662',
                            '301bbf9c1997952489ac95c8777d2dd4eb61f662'),
}


# Number of normal patches in the hardware-tested series, then the independently
# generated tree of the current candidate. Leave TREES as the historical record.
CANDIDATES = {
    'device/realme/RMX2061': (2, '3830b71751eabe8c81d8d17b65e44c6650f36261'),
    'device/realme/sm7125-common': (5, '45d41e0539fed569f88ef58e83678002b9f8c2a9'),
    'kernel/realme/sm7125': (1, 'a08e456d89bb9eb8ba3480e3d6fa54a9a2d1ebbc'),
    'hardware/dolby': (0, 'ad1c7c4c9bb0e4daff0bed6c23941f211043289b'),
    'prebuilts/extract-tools': (0, '3a6b00516cd584f15789f593b25fae5ae5eb2cb7'),
    'vendor/lineage': (0, '4af46f4c97e22d72f75bf66448c308f6df1849d2'),
}


def check(root, tested_only=False):
    pins = validate()
    groups = load_series(ROOT / 'patches', pins)
    if (TREES.keys() | CANDIDATES.keys()) - groups.keys():
        raise SystemExit('Missing expected patch series')
    for path, (normal, extra) in groups.items():
        repo = root / path
        count, expected = CANDIDATES.get(path, (len(normal), None))
        if count > len(normal) or (count and path not in TREES):
            raise SystemExit(f'Unexpected baseline modification: {path}')
        if tested_only and not count and not extra:
            continue
        if git(repo, 'rev-parse', 'HEAD') != pins[path]:
            raise SystemExit(f'Wrong checkout: {path}')
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / 'index'))
            def tree():
                return git(repo, 'write-tree', env=env)
            git(repo, 'read-tree', 'HEAD', env=env)
            original = tree()
            pristine = original
            baseline = normal[:count]
            candidate = [] if tested_only else normal[count:]
            for patch in baseline:
                git(repo, 'apply', '--cached', '--whitespace=nowarn', str(patch), env=env)
                if patch.name.startswith('0000-'):
                    pristine = tree()
            if path in TREES and (pristine, tree()) != TREES[path]:
                raise SystemExit(f'Baseline mismatch: {path} {pristine} {tree()}')
            for patch in candidate:
                git(repo, 'apply', '--cached', '--whitespace=nowarn', str(patch), env=env)
                if path == 'hardware/dolby' and patch.name.startswith('0001-'):
                    if tree() != 'dce7c44de98826d450270a46e7419557391dee40':
                        raise SystemExit('Dolby launcher baseline mismatch')
                if path == 'device/realme/sm7125-common' and patch.name.startswith('0005-'):
                    if tree() != '259986452c9b9a9012af4d144b45fc736ac86075':
                        raise SystemExit('Thermal candidate tree mismatch')
            result = tree()
            if not tested_only and expected and result != expected:
                raise SystemExit(f'Candidate mismatch: {path} {result}')
            for patch in extra:
                git(repo, 'apply', '--cached', '--whitespace=nowarn', str(patch), env=env)
            for patch in reversed(baseline + candidate + extra):
                git(repo, 'apply', '-R', '--cached', '--whitespace=nowarn', str(patch), env=env)
            if tree() != original:
                raise SystemExit(f'Failed reversal: {path}')
            print(f'{path}: {result} OK')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    parser.add_argument('--tested-only', action='store_true', help='Check only the original four projects')
    args = parser.parse_args()
    check(args.checkout.resolve(), args.tested_only)
