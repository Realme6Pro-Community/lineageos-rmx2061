#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check Build 09 tree IDs using Git's temporary index; no checkout changes."""
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from patches import ROOT, git, load_series, validate

# Original upstream tree (before device patches), then the Build 09 source tree.
TREES = {
    'device/realme/RMX2061': ('de144eca135c34adfaa8a776ff1169f246dd2079',
                            'b2343816c2db2e5e0f9480e99a7580de964c1e14'),
    'device/realme/sm7125-common': ('a8e1b6bdd12b9a1a3618cbcbfed871378c33595c',
                                  '4842604e805f0341aa0971b1c5c186991db43b5a'),
    'kernel/realme/sm7125': ('301bbf9c1997952489ac95c8777d2dd4eb61f662',
                            '301bbf9c1997952489ac95c8777d2dd4eb61f662'),
}


def check(root):
    pins = validate()
    for path, (normal, extra) in load_series(ROOT / 'patches', pins).items():
        repo = root / path
        if normal and path not in TREES:
            raise SystemExit(f'Unexpected baseline modification: {path}')
        if git(repo, 'rev-parse', 'HEAD') != pins[path]:
            raise SystemExit(f'Wrong checkout: {path}')
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / 'index'))
            def tree():
                return git(repo, 'write-tree', env=env)
            git(repo, 'read-tree', 'HEAD', env=env)
            original = tree()
            pristine = original
            for patch in normal:
                git(repo, 'apply', '--cached', '--whitespace=nowarn', str(patch), env=env)
                if patch.name.startswith('0000-'):
                    pristine = tree()
            result = tree()
            if normal and (pristine, result) != TREES[path]:
                raise SystemExit(f'Baseline mismatch: {path} {pristine} {result}')
            for patch in extra:
                git(repo, 'apply', '--cached', '--whitespace=nowarn', str(patch), env=env)
            for patch in reversed(normal + extra):
                git(repo, 'apply', '-R', '--cached', '--whitespace=nowarn', str(patch), env=env)
            if tree() != original:
                raise SystemExit(f'Failed reversal: {path}')
            print(f'{path}: {result} OK')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python3 tests/check_baseline.py /path/to/checkout')
    check(Path(sys.argv[1]).resolve())
