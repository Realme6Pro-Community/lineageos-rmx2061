#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Validate the release lock, device subset and optional resolved checkout."""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / 'manifests/lineage-24.0.lock.xml'
DEVICE = ROOT / 'manifests/RMX2061.xml'


def projects(root):
    result = {}
    for item in root.iter('project'):
        path = item.get('path', item.get('name', ''))
        if (not path or path == '.' or Path(path).as_posix() != path or Path(path).is_absolute()
                or '..' in Path(path).parts or path in result):
            raise ValueError(f'Invalid or duplicate project path: {path}')
        if not re.fullmatch('[0-9a-f]{40}', item.get('revision', '')):
            raise ValueError(f'Unpinned revision: {path}')
        result[path] = item
    return result


def validate(lock=LOCK, device=DEVICE, resolved=None):
    root = ET.parse(lock).getroot()
    subset = ET.parse(device).getroot()
    full, local = projects(root), projects(subset)
    remotes = {r.get('name'): r.get('fetch') for r in root.findall('remote')}
    expected = {'community': 'https://github.com/Realme6Pro-Community/',
                'realme-atoll': 'https://github.com/realme-atoll/'}
    if ({r.get('name'): r.get('fetch') for r in subset.findall('remote')} != expected
            or any(remotes.get(k) != v for k, v in expected.items())):
        raise ValueError('Device mirror or vendor remote mismatch')
    if not full or not local or set(local) != {k for k, v in full.items()
                                               if v.get('remote') in ('community', 'realme-atoll')}:
        raise ValueError('Device projects differ from the lock')
    for path, item in local.items():
        expected_remote = 'community' if path.startswith(('device/', 'kernel/')) else 'realme-atoll'
        if item.get('remote') != expected_remote:
            raise ValueError(f'Unexpected mirror routing: {path}')
        for field in ('name', 'revision', 'remote', 'upstream'):
            if not item.get(field) or item.get(field) != full[path].get(field):
                raise ValueError(f'{field} mismatch: {path}')
    if resolved:
        actual = projects(ET.parse(resolved).getroot())
        for path in sorted(full.keys() | actual.keys()):
            if path not in actual or path not in full or actual[path].get('revision') != full[path].get('revision'):
                raise ValueError(f'Checkout differs from lock: {path}')
    return {path: item.get('revision') for path, item in full.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resolved', type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--local-mirrors', type=Path, help='Directory containing the three bare repos')
    source.add_argument('--upstream', action='store_true', help='Fetch the same pins directly from realme-atoll')
    parser.add_argument('--output', type=Path, help='Write standalone input for repo init')
    args = parser.parse_args()
    try:
        pins = validate(resolved=args.resolved)
        if (args.local_mirrors or args.upstream) and not args.output:
            parser.error('Source overrides require --output')
        if args.output:
            tree = ET.parse(LOCK)
            if args.upstream:
                for item in tree.findall("project[@remote='community']"):
                    item.set('remote', 'realme-atoll')
            elif args.local_mirrors:
                directory = args.local_mirrors.resolve()
                for item in tree.findall("project[@remote='community']"):
                    repo = directory / (item.get('name') + '.git')
                    if not (repo / 'HEAD').is_file():
                        raise ValueError(f'Missing local mirror: {repo}')
                tree.find("remote[@name='community']").set('fetch', directory.as_uri() + '/')
            with args.output.open('xb') as out:
                tree.write(out, encoding='utf-8', xml_declaration=True)
        print(f'Validated {len(pins)} project pins')
    except (OSError, ValueError, ET.ParseError) as exc:
        parser.exit(1, f'{exc}\n')
