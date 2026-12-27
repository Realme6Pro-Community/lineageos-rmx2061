# SPDX-License-Identifier: Apache-2.0
"""Synthetic metadata and trust decisions only. No signing material or external tools."""
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import manifest
import signing
import apex_inventory
import verify_ota_trust as trust


def archive(entries):
    buf = io.BytesIO()
    with ZipFile(buf, 'w') as f:
        for name, contents in entries.items():
            f.writestr(name, contents)
    return buf.getvalue()


def vbmeta(flags):
    image = bytearray(256)
    image[:4] = b'AVB0'
    struct.pack_into('>I', image, 120, flags)
    return image


class SigningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        shutil.copyfile(manifest.LOCK, self.root / 'manifest.xml')
        (self.root / 'build-kit-revision.txt').write_text('a' * 40 + '\n')
        (self.root / 'kernel_configs.txt').write_text('CONFIG_TEST=y')
        (self.root / 'check_vintf_compatible.log').write_text('COMPATIBLE')
        (self.root / 'source-status.txt').write_text('fixture')
        tools = ['sign_target_files_apks', 'ota_from_target_files', 'avbtool', 'apexer', 'apksigner']
        self.tools = {'bin/' + name: 'fixture' for name in tools}
        self.tools['framework/signapk.jar'] = 'fixture'
        self.tf = {
            'SYSTEM/build.prop': 'ro.product.system.device=RMX2061\nro.build.version.sdk=37\n'
                                 'ro.build.version.incremental=123\n'
                                 f'lineage.updater.uri={signing.FEED_URL}\n',
            'SYSTEM/etc/security/otacerts.zip': 'fixture',
            'RECOVERY/RAMDISK/system/etc/security/otacerts.zip': 'fixture',
            'IMAGES/boot.img': 'fixture', 'IMAGES/recovery.img': 'fixture', 'IMAGES/dtbo.img': 'fixture',
            'IMAGES/vbmeta.img': vbmeta(3), 'IMAGES/vbmeta_system.img': vbmeta(0),
            'META/kernel_configs.txt': 'CONFIG_TEST=y', 'META/kernel_version.txt': '4.14.357',
            'META/misc_info.txt': 'use_dynamic_partitions=true\navb_enable=true\n'
                                  'default_system_dev_certificate=dev/testkey\n'
                                  'extra_recovery_keys=vendor/lineage\n'
                                  'avb_vbmeta_args=--set_hashtree_disabled_flag --flags 2\n' + ''.join(
                                      f'avb_{p}_key_path=test/key.pem\navb_{p}_algorithm=SHA256_RSA4096\n'
                                      for p in ('recovery', 'vbmeta', 'vbmeta_system')),
            'META/otakeys.txt': 'dev/testkey.x509.pem\n',
            'META/apkcerts.txt': 'name="A.apk" certificate="dev/platform.x509.pem" '
                                 'private_key="dev/platform.pk8" compressed="gz" partition="system"\n'
                                 'name="B.apk" certificate="PRESIGNED" private_key=""\n'
                                 'name="C.apk" certificate="EXTERNAL" private_key=""\n'
                                 'name="Updater.apk" certificate="dev/platform.x509.pem" '
                                 'private_key="dev/platform.pk8" partition="system_ext"\n',
            'META/apexkeys.txt': 'name="media.apex" public_key="media.avbpubkey" private_key="media.pem" '
                                 'container_certificate="dev/testkey.x509.pem" '
                                 'container_private_key="dev/testkey.pk8" partition="system"\n'
                                 'name="shim.apex" public_key="PRESIGNED" private_key="PRESIGNED" '
                                 'container_certificate="PRESIGNED" container_private_key="PRESIGNED"\n',
            'SYSTEM/app/A/A.apk.gz': 'a', 'PRODUCT/app/B/B.apk': 'b', 'VENDOR/app/C/C.apk': 'c',
            'SYSTEM_EXT/priv-app/Updater/Updater.apk': 'updater',
            'SYSTEM/apex/media.capex': 'media', 'SYSTEM/apex/shim.apex': 'shim',
        }

    def inventory(self):
        (self.root / 'target-files.zip').write_bytes(archive(self.tf))
        (self.root / 'otatools.zip').write_bytes(archive(self.tools))
        return signing.inventory(self.root)

    def reviewed(self, inv):
        result = deepcopy(inv)
        result['review'] = {
            'certificates': {'dev/testkey': 'release', 'dev/platform': 'platform', 'vendor/lineage': 'secondary'},
            'ota_signer': 'dev/testkey', 'external_apks': {'C.apk': 'external'},
            'apex_containers': {'media.apex': 'container'}, 'apex_payloads': {'media.apex': 'payload'},
            'avb': {'vbmeta': 'root', 'recovery': 'recovery', 'vbmeta_system': 'system'},
            'presigned': {'B.apk': 'KEEP', 'shim.apex': 'KEEP'},
        }
        return result

    def test_review_only(self):
        self.tf['SYSTEM/priv-app/CredentialManager/CredentialManager.apk.prof'] = 'ART profile'
        inv = self.inventory()
        self.assertNotIn('CredentialManager.apk', inv['target']['installed'])
        self.assertEqual(inv['target']['installed']['media.apex'], 'SYSTEM/apex/media.capex')
        self.assertEqual(inv['target']['ota']['extra_recovery'], ['vendor/lineage'])
        self.assertEqual(inv['target']['vbmeta_flags'], {'vbmeta': 3, 'vbmeta_system': 0})
        with self.assertRaises(ValueError):
            signing.plan(inv, inv)
        plan = signing.plan(inv, self.reviewed(inv))
        args = plan['sign_target_files_apks']
        for value in ('--replace_ota_keys', 'dev/platform=@KEYS@/platform', 'C.apk=@KEYS@/external',
                      'vendor/lineage=@KEYS@/secondary', 'media.apex=@KEYS@/container',
                      'media.apex=@KEYS@/payload.pem', '--avb_vbmeta_system_key', '@KEYS@/recovery.pem'):
            self.assertIn(value, args)
        self.assertEqual(plan['presigned'], ['B.apk', 'shim.apex'])
        self.assertEqual(plan['ota_from_target_files'][1], '@KEYS@/release')
        self.assertEqual(plan['policy_blockers'], ['nonzero or overridden input AVB flags', 'additional OTA or recovery trust'])
        duplicate = self.reviewed(inv)
        duplicate['review']['certificates']['vendor/lineage'] = 'release'
        with self.assertRaisesRegex(ValueError, 'Duplicate trust'):
            signing.plan(inv, duplicate)

    def test_changed_input_or_unreviewed_exception(self):
        inv = self.inventory()
        for key, val in [('presigned', {}), ('ota_signer', 'vendor/lineage'),
                         ('apex_payloads', {'media.apex': '../bad'}), ('apex_containers', {}),
                         ('apex_payloads', {'media.apex': 'root'}), ('external_apks', {'C.apk': 'testkey'})]:
            edited = self.reviewed(inv)
            edited['review'][key] = val
            with self.subTest(key=key, val=val), self.assertRaises(ValueError):
                signing.plan(inv, edited)
        self.tools['bin/avbtool'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'changed'):
            signing.plan(self.inventory(), self.reviewed(inv))
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON'):
            json.loads('{"x":0,"x":1}', object_pairs_hook=signing.unique)

    def test_bad_inputs(self):
        for key, value in [('SYSTEM/build.prop', 'ro.product.system.device=RMX2063\nro.build.version.incremental=1'),
                           ('SYSTEM/build.prop', self.tf['SYSTEM/build.prop'] + 'ro.lineage.version=BOOTDIAG'),
                           ('IMAGES/vbmeta.img', b'bad'), ('META/kernel_configs.txt', 'wrong'),
                           ('META/misc_info.txt', self.tf['META/misc_info.txt'] + 'ab_update=true'),
                           ('META/apexkeys.txt', self.tf['META/apexkeys.txt'].replace('"media.pem"', '"PRESIGNED"')),
                           ('META/apkcerts.txt', self.tf['META/apkcerts.txt'].replace('platform.pk8', 'other.pk8')),
                           ('META/apkcerts.txt', 'garbage'), ('SYSTEM/app/Missing.apk', 'unmapped'),
                           ('PRODUCT/apex/media.apex', 'ambiguous'), ('../outside', 'unsafe')]:
            with self.subTest(key=key), patch.dict(self.tf, {key: value}), self.assertRaises(ValueError):
                self.inventory()
        del self.tools['bin/avbtool']
        with self.assertRaisesRegex(ValueError, 'avbtool'):
            self.inventory()

    def test_install_zip_rejected(self):
        with ZipFile(io.BytesIO(archive({'META-INF/com/android/metadata': 'ota-type=BLOCK'}))) as z:
            with self.assertRaisesRegex(ValueError, 'install OTA'):
                signing.inspect_target(z)

    def test_nested_inventory_keeps_payload_apps_and_excludes_unshipped_tests(self):
        self.tf['META/apkcerts.txt'] += ('name="Inner.apk" certificate="dev/inner.x509.pem" private_key="dev/inner.pk8"\n'
                                        'name="Unused.apk" certificate="cts/unit.x509.pem" private_key="cts/unit.pk8"\n')
        nested = self.root / 'nested-apks.json'
        nested.write_text(json.dumps({'media.apex': ['Inner.apk'], 'shim.apex': []}))
        result = self.inventory()
        self.assertIn('dev/inner', result['review']['certificates'])
        self.assertNotIn('cts/unit', result['review']['certificates'])
        self.assertIn('nested-apks.json', result['sha256'])
        for wrong in ({'media.apex': []}, {'media.apex': ['Unknown.apk'], 'shim.apex': []}):
            nested.write_text(json.dumps(wrong))
            with self.assertRaises(ValueError):
                self.inventory()

    def test_scan_compressed_apex_and_skip_presigned(self):
        original = archive({'apex_pubkey': struct.pack('>I', 4096) + b'fixture'})
        self.tf['SYSTEM/apex/media.capex'] = archive({'original_apex': original})
        target = self.root / 'target-files.zip'
        target.write_bytes(archive(self.tf))
        with patch.object(apex_inventory.subprocess, 'check_output',
                          return_value='./lib64/media.so\n./app/nested/Inner.apk\n') as listing:
            self.assertEqual(apex_inventory.scan(target, self.root),
                             {'media.apex': ['Inner.apk'], 'shim.apex': []})
            listing.assert_called_once()
        self.tf['SYSTEM/apex/media.capex'] = archive({'original_apex': archive({'apex_pubkey': bytes(8)})})
        target.write_bytes(archive(self.tf))
        with self.assertRaisesRegex(ValueError, 'payload key size'):
            apex_inventory.scan(target, self.root)

    def test_empty_ota_list_uses_default_and_extras_are_explicit(self):
        self.tf['META/otakeys.txt'] = '\n'
        self.tf['META/misc_info.txt'] += 'extra_ota_keys=vendor/secondary\n'
        inv = self.inventory()
        self.assertEqual(inv['target']['ota']['trusted'], ['dev/testkey'])
        self.assertIn('vendor/secondary', inv['review']['certificates'])
        with self.assertRaisesRegex(ValueError, 'Incomplete certificates'):
            signing.plan(inv, self.reviewed(inv))

    def test_distinct_payloads_and_custom_tools(self):
        line = self.tf['META/apexkeys.txt'].splitlines()[0]
        self.tf['META/apexkeys.txt'] += line.replace('media.apex', 'second.apex') + '\n'
        self.tf['SYSTEM/apex/second.apex'] = 'second'
        inv = self.inventory()
        edited = self.reviewed(inv)
        edited['review']['apex_containers']['second.apex'] = 'second'
        edited['review']['apex_payloads']['second.apex'] = 'payload'
        with self.assertRaisesRegex(ValueError, 'distinct keys'):
            signing.plan(inv, edited)
        self.tf['META/apexkeys.txt'] = line + ' sign_tool="external"\n'
        with self.assertRaisesRegex(ValueError, 'Custom signing tool'):
            self.inventory()

    def test_changed_lock_is_rejected(self):
        self.inventory()
        lock = self.root / 'manifest.xml'
        pin = next(iter(manifest.validate().values()))
        lock.write_text(lock.read_text().replace(pin, 'b' * 40))
        with self.assertRaisesRegex(ValueError, 'differs from lock'):
            signing.inventory(self.root)


class TrustTests(unittest.TestCase):
    def test_footer(self):
        record = b'PK\x05\x06' + bytes(16) + struct.pack('<H', 9)
        footer = struct.pack('<HHH', 9, 0xffff, 9)
        self.assertEqual(trust.footer(io.BytesIO(record + b'abc' + footer)), (20, b'abc'))
        for data in (b'', record + bytes(9), record + b'abc' + footer[:-1],
                     record[:4] + b'PK\x05\x06' + record[8:] + b'abc' + footer):
            with self.assertRaises(ValueError):
                trust.footer(io.BytesIO(data))

    def test_unexpected_trust_and_flags(self):
        # Stand-in certificate identities: no cryptographic operation in this fixture.
        for certs, flags, error in [({'one': 'a'}, 0, None), ({'one': 'b'}, 0, 'does not trust'),
                                    ({'one': 'a', 'two': 'b'}, 0, 'additional recovery'),
                                    ({'one': 'a'}, 3, 'nonzero AVB')]:
            data = archive({'META-INF/com/android/otacert': 'a', 'recovery.img': 'fixture',
                            'vbmeta.img': vbmeta(flags), 'vbmeta_system.img': vbmeta(0)})
            entries = [('system/etc/security/otacerts.zip', archive(certs))]
            with ZipFile(io.BytesIO(data)) as z, patch.object(trust, 'der', lambda c: c), \
                    patch.object(trust, 'ramdisk_entries', return_value=entries):
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        trust.check_trust(z, b'a')
                else:
                    trust.check_trust(z, b'a')
