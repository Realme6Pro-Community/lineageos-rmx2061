#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Inventory RMX2061 target files and produce an offline, key-free signing plan."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import struct
from zipfile import BadZipFile, ZipFile

from manifest import validate

REPOSITORY = 'Realme6Pro-Community/lineageos-rmx2061'
FEED_URL = f'https://raw.githubusercontent.com/{REPOSITORY}/main/ota.json'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(4 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_zip(archive, required):
    names = archive.namelist()
    require(len(names) == len(set(names)), 'Duplicate ZIP entries')
    for name in names:
        path = PurePosixPath(name)
        require(not path.is_absolute() and '..' not in path.parts and '\\' not in name
                and str(path) == name.removesuffix('/'),
                'Unsafe archive path')
    for name in required:
        require(name in names and archive.getinfo(name).file_size, f'Missing or empty {name}')


def read(archive, name, limit=8 << 20):
    require(archive.getinfo(name).file_size <= limit, f'Oversized {name}')
    return archive.read(name)


def properties(archive, name):
    result = {}
    for line in read(archive, name).decode().splitlines():
        if not line.strip() or line.lstrip().startswith('#') or '=' not in line:
            continue
        key, value = map(str.strip, line.split('=', 1))
        if name == 'META/misc_info.txt' or key.startswith(('ro.build.version.', 'ro.product.system.device',
                                                          'lineage.updater.uri')):
            require(result.get(key, value) == value, f'Conflicting {key} in {name}')
        result[key] = value
    return result


def reference(value):
    # All paths are metadata labels. Never open files named by an input ZIP.
    require(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_+@./-]*', value) and
            '..' not in PurePosixPath(value).parts and str(PurePosixPath(value)) == value,
            'Invalid source key reference')
    return value


def certificate(cert, private):
    if cert in ('PRESIGNED', 'EXTERNAL') and not private:
        return cert
    require(cert.endswith('.x509.pem') and private == cert[:-9] + '.pk8',
            'Mismatched certificate/private key names')
    return reference(cert[:-9])


def declarations(archive, apex=False):
    # Follow the field order and special values of the pinned releasetools.
    file = 'META/apexkeys.txt' if apex else 'META/apkcerts.txt'
    pattern = (r'name="([^"/]+\.apex)"\s+public_key="([^"]+)"\s+private_key="([^"]+)"'
               r'\s+container_certificate="([^"]+)"\s+container_private_key="([^"]+)"'
               r'(?:\s+partition="[^"]*")?(?:\s+sign_tool="([^"]*)")?' if apex else
               r'name="([^"/]+\.apk)"\s+certificate="([^"]+)"\s+private_key="([^"]*)"'
               r'(?:\s+compressed="([^"]+)")?(?:\s+partition="[^"]*")?')
    entries = {}
    for n, line in enumerate(read(archive, file).decode().splitlines(), 1):
        if not line.strip():
            continue
        row = re.fullmatch(pattern, line.strip())
        require(row, f'Unsupported record in {file}:{n}')
        name = reference(row[1])
        if apex:
            public, private, cert, key, tool = row.groups()[1:]
            require(not tool, f'Custom signing tool requires separate review: {name}')
            if 'PRESIGNED' in (public, private, cert, key):
                require({public, private, cert, key} == {'PRESIGNED'}, f'Partly presigned {name}')
                entry = {'container': 'PRESIGNED', 'payload': 'PRESIGNED'}
            else:
                require(public.endswith('.avbpubkey') and private.endswith('.pem'),
                        f'Unknown APEX key format: {name}')
                entry = {'container': certificate(cert, key), 'payload': reference(private),
                         'public': reference(public)}
        else:
            entry = {'certificate': certificate(row[2], row[3]), 'compression': row[4]}
        require(entries.get(name, entry) == entry, f'Conflicting declarations for {name}')
        entries[name] = entry
    return entries


def packages(archive):
    apks, apexes = declarations(archive), declarations(archive, apex=True)
    installed = {}
    for path in archive.namelist():
        name = PurePosixPath(path).name
        if name.endswith(('.capex', '.apex')):
            if name.endswith('.capex'):
                name = name[:-6] + '.apex'
            require(name in apexes, f'No APEX signing record for {name}')
        elif name.endswith('.apk.prof'):
            # ART baseline profiles accompany APKs but have no signing identity.
            continue
        elif '.apk.' in name or name.endswith('.apk'):
            name, _, compression = name.rpartition('.apk')
            name += '.apk'
            require(name in apks, f'No APK signing record for {name}')
            ext = apks[name]['compression']
            require(compression == ('.' + ext if ext else ''), f'Unexpected compression for {name}')
        else:
            continue
        require(name not in installed, f'Ambiguous installed basename {name}')
        installed[name] = path
    require(installed.keys() & apks.keys() and installed.keys() & apexes.keys(),
            'No installed APKs or APEXes')
    # Keep declarations for APKs inside APEXes: releasetools also uses them.
    return {'installed': installed, 'apks': apks, 'apexes': apexes}


def vbmeta_flags(image):
    require(len(image) >= 256 and image[:4] == b'AVB0', 'Invalid vbmeta header')
    return struct.unpack_from('>I', image, 120)[0]


def inspect_target(tf):
    require('META/misc_info.txt' in tf.namelist(),
            'Expected Android target-files.zip; an install OTA cannot be used')
    check_zip(tf, ['SYSTEM/build.prop', 'META/kernel_configs.txt', 'META/kernel_version.txt',
                   'SYSTEM/etc/security/otacerts.zip', 'RECOVERY/RAMDISK/system/etc/security/otacerts.zip',
                   'IMAGES/boot.img', 'IMAGES/recovery.img', 'IMAGES/dtbo.img'])
    props = properties(tf, 'SYSTEM/build.prop')
    misc = properties(tf, 'META/misc_info.txt')
    build = props['ro.build.version.incremental']
    require(props['ro.product.system.device'] == 'RMX2061' and props['ro.build.version.sdk'] == '37'
            and build.isdigit() and not any('BOOTDIAG' in v for v in props.values()),
            'Expected normal RMX2061 SDK 37 target files')
    require(misc.get('ab_update', 'false') == 'false' and misc.get('use_dynamic_partitions') == 'true'
            and misc.get('avb_enable') == 'true', 'Unexpected partition or AVB configuration')
    default = reference(misc['default_system_dev_certificate'])
    keys = read(tf, 'META/otakeys.txt').decode().split()
    require(all(k.endswith('.x509.pem') for k in keys), 'Invalid OTA certificate name')
    ota = {'default': default, 'trusted': [reference(k[:-9]) for k in keys] or [default],
           'extra_ota': [reference(k) for k in misc.get('extra_ota_keys', '').split()],
           'extra_recovery': [reference(k) for k in misc.get('extra_recovery_keys', '').split()]}
    avb = {k[4:-9]: reference(v) for k, v in misc.items() if k.startswith('avb_') and k.endswith('_key_path') and v}
    require(set(avb) == {'recovery', 'vbmeta', 'vbmeta_system'}, 'Review changed AVB partition keys')
    for part in avb:
        require(misc[f'avb_{part}_algorithm'] == 'SHA256_RSA4096', 'Review changed AVB algorithm')
    flags = {p: vbmeta_flags(read(tf, 'IMAGES/' + p + '.img', 65536)) for p in ('vbmeta', 'vbmeta_system')}
    data = packages(tf)
    data.update(incremental=build, ota=ota, avb=avb, vbmeta_flags=flags,
                updater_uri=props.get('lineage.updater.uri', ''),
                updater_included='SYSTEM_EXT/priv-app/Updater/Updater.apk' in tf.namelist(),
                avb_args=misc.get('avb_vbmeta_args', ''),
                device_extension='META/releasetools.py' in tf.namelist())
    return data


def slots(data):
    ota = data['ota']
    certs = {ota['default'], *ota['trusted'], *ota['extra_ota'], *ota['extra_recovery']}
    review = {'certificates': {}, 'external_apks': {}, 'apex_containers': {},
              'apex_payloads': {}, 'avb': dict.fromkeys(data['avb']), 'presigned': {}, 'ota_signer': None}
    for name, row in data['apks'].items():
        source = row['certificate']
        if source == 'PRESIGNED':
            review['presigned'][name] = None
        elif source == 'EXTERNAL':
            review['external_apks'][name] = None
        else:
            certs.add(source)
    review['certificates'] = dict.fromkeys(certs)
    for name, row in data['apexes'].items():
        if row['payload'] == 'PRESIGNED':
            review['presigned'][name] = None
        else:
            review['apex_containers'][name] = None
            review['apex_payloads'][name] = None
    return review


def include_nested(data, nested):
    """Select the APKs scanned from the export, excluding unrelated test modules."""
    require(isinstance(nested, dict) and nested.keys() == data['apexes'].keys(),
            'Nested APK inventory must cover every APEX')
    names = set(data['installed']) & data['apks'].keys()
    for apex, entries in nested.items():
        require(isinstance(entries, list) and all(isinstance(n, str) and n in data['apks'] for n in entries),
                f'Invalid nested APK inventory for {apex}')
        if data['apexes'][apex]['payload'] != 'PRESIGNED':
            names.update(entries)
    data['nested_apks'] = nested
    data['apks'] = {name: data['apks'][name] for name in sorted(names)}


def inventory(folder):
    validate(resolved=folder / 'manifest.xml')
    revision = (folder / 'build-kit-revision.txt').read_text().strip()
    require(re.fullmatch('[0-9a-f]{40}', revision), 'Invalid kit revision')
    with ZipFile(folder / 'otatools.zip') as tools:
        check_zip(tools, ['bin/sign_target_files_apks', 'bin/ota_from_target_files',
                          'bin/avbtool', 'bin/apexer', 'bin/apksigner', 'framework/signapk.jar'])
    with ZipFile(folder / 'target-files.zip') as tf:
        data = inspect_target(tf)
        require(read(tf, 'META/kernel_configs.txt') == (folder / 'kernel_configs.txt').read_bytes(),
                'Kernel configuration mismatch')
    files = ['target-files.zip', 'otatools.zip', 'kernel_configs.txt', 'manifest.xml',
             'build-kit-revision.txt', 'check_vintf_compatible.log', 'source-status.txt']
    nested = folder / 'nested-apks.json'
    if nested.exists():
        include_nested(data, json.loads(nested.read_text(), object_pairs_hook=unique))
        files.append(nested.name)
    return {'schema': 1, 'kit_revision': revision, 'sha256': {n: digest(folder / n) for n in files},
            'target': data, 'review': slots(data)}


def policy_blockers(data):
    blockers = []
    if data.get('updater_uri') != FEED_URL or not data.get('updater_included'):
        blockers.append('missing Updater or unexpected community feed URL')
    if any(data['vbmeta_flags'].values()) or re.search(r'--(?:set_hashtree_disabled_flag|flags)\b', data['avb_args']):
        blockers.append('nonzero or overridden input AVB flags')
    if len(data['ota']['trusted']) != 1 or data['ota']['extra_ota'] or data['ota']['extra_recovery']:
        blockers.append('additional OTA or recovery trust')
    return blockers


def plan(report, reviewed):
    """Only emit placeholder arguments. Never load keys, run a tool or extract a ZIP."""
    review = reviewed['review']
    require({**reviewed, 'review': report['review']} == report, 'Inputs or inventory changed; review again')
    require(isinstance(review, dict) and review.keys() == report['review'].keys(), 'Invalid review sections')
    for group, template in report['review'].items():
        if group == 'ota_signer':
            continue
        mappings = review[group]
        require(isinstance(mappings, dict) and mappings.keys() == template.keys(), f'Incomplete {group}')
        for name, alias in mappings.items():
            valid = isinstance(alias, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', alias)
            if group == 'presigned':
                require(alias == 'KEEP', f'Review presigned exception: {name}')
            else:
                require(valid and alias not in ('KEEP', 'PRESIGNED', 'EXTERNAL', 'testkey', 'devkey'),
                        f'Missing or invalid alias: {group}/{name}')
    data = report['target']
    require(review['ota_signer'] in data['ota']['trusted'], 'Select a primary OTA trust entry')
    # WriteOtacerts writes one ZIP member per mapping without deduplication.
    # Mapping a recovery-only entry to the primary alias would duplicate it.
    for extra in ('extra_ota', 'extra_recovery'):
        aliases = [review['certificates'][k] for k in data['ota']['trusted'] + data['ota'][extra]]
        require(len(aliases) == len(set(aliases)), f'Duplicate trust entry after mapping {extra}')
    require(len(set(review['apex_payloads'].values())) == len(review['apex_payloads']),
            'APEX payloads must use distinct keys')
    require(not set(review['apex_payloads'].values()).intersection(review['avb'].values()),
            'Do not reuse APEX payload keys for AVB')
    args = ['--replace_ota_keys']
    for group, option, suffix in [('certificates', '--key_mapping', ''),
                                  ('external_apks', '--extra_apks', ''),
                                  ('apex_containers', '--extra_apks', ''),
                                  ('apex_payloads', '--extra_apex_payload_key', '.pem')]:
        for name, alias in sorted(review[group].items()):
            args.extend([option, f'{name}=@KEYS@/{alias}{suffix}'])
    for part, alias in sorted(review['avb'].items()):
        args.extend([f'--avb_{part}_key', f'@KEYS@/{alias}.pem',
                     f'--avb_{part}_algorithm', 'SHA256_RSA4096'])
    signer = review['certificates'][review['ota_signer']]
    args.extend(['--package_key', '@KEYS@/' + signer])
    return {'purpose': 'review only; no keys loaded or tools executed', 'sha256': report['sha256'],
            'policy_blockers': policy_blockers(data),
            'input_vbmeta_flags': data['vbmeta_flags'], 'input_avb_args': data['avb_args'],
            'presigned': sorted(review['presigned']),
            'sign_target_files_apks': args + ['target-files.zip', 'signed-target-files.zip'],
            'ota_from_target_files': ['--package_key', '@KEYS@/' + signer, 'signed-target-files.zip', 'ota.zip'],
            'recovery_source': 'signed-target-files.zip:IMAGES/recovery.img'}


def key_files(review):
    """Derive the exact transfer list locally from a validated review, never from SSH output."""
    files = set()
    for group in ('certificates', 'external_apks', 'apex_containers', 'apex_payloads', 'avb'):
        for alias in review[group].values():
            require(isinstance(alias, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', alias),
                    'Invalid key alias')
            suffixes = ('.pem',) if group in ('apex_payloads', 'avb') else ('.pk8', '.x509.pem')
            require(not alias.endswith('.x509'), 'Alias conflicts with certificate suffix')
            for suffix in suffixes:
                files.add(alias + suffix)
    return sorted(files)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'Duplicate JSON key')
    return obj


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='action', required=True)
    inspect = sub.add_parser('inventory')
    inspect.add_argument('folder', type=Path)
    inspect.add_argument('--require-signing-profile', action='store_true')
    dry = sub.add_parser('plan')
    dry.add_argument('folder', type=Path)
    dry.add_argument('review', type=Path)
    args = cli.parse_args()
    try:
        result = inventory(args.folder)
        if args.action == 'inventory' and args.require_signing_profile:
            blockers = policy_blockers(result['target'])
            require(not blockers, 'Signing profile failed: ' + ', '.join(blockers))
        if args.action == 'plan':
            result = plan(result, json.loads(args.review.read_text(), object_pairs_hook=unique))
        print(json.dumps(result, indent=2, sort_keys=True))
    except (BadZipFile, OSError, KeyError, ValueError, TypeError) as exc:
        cli.exit(1, f'Signing preflight failed: {exc}\n')
