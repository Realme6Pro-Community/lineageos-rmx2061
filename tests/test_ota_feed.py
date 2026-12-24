# SPDX-License-Identifier: Apache-2.0
import datetime
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ota_feed
import signing


class FeedTests(unittest.TestCase):
    def test_repository_feed_and_product(self):
        root = ota_feed.ROOT
        product = (root / 'patches/device/realme/RMX2061/0003-use-community-ota-feed.patch').read_text()
        self.assertIn('lineage.updater.uri=' + signing.FEED_URL + '\n', product)
        self.assertLessEqual(len(signing.FEED_URL.encode()), 91)
        feed = json.loads((root / 'ota.json').read_text(), object_pairs_hook=signing.unique)
        self.assertIsInstance(feed, list)
        self.assertLessEqual(len(feed), 1)
        if feed:
            entry, = feed
            self.assertEqual((entry['version'], entry['type']), ('24.0', 'unofficial'))
            self.assertIs(type(entry['datetime']), int)
            self.assertGreater(entry['datetime'], 0)
            asset, = entry['files']
            self.assertEqual(asset['os_sdk_level'], 37)
            datetime.date.fromisoformat(asset['os_patch_level'])
            self.assertRegex(asset['filename'], r'^[A-Za-z0-9][A-Za-z0-9_.-]*\.zip$')
            self.assertRegex(asset['sha256'], '^[0-9a-f]{64}$')
            self.assertTrue(0 < asset['size'] < 2 << 30)
            self.assertRegex(asset['url'], '^https://github.com/' + re.escape(signing.REPOSITORY)
                             + r'/releases/download/[A-Za-z0-9._-]+/' + re.escape(asset['filename']) + '$')

    def test_missing_update_configuration_blocks_signing(self):
        data = {'vbmeta_flags': {'vbmeta': 0}, 'avb_args': '', 'updater_uri': signing.FEED_URL,
                'updater_included': True, 'ota': {'trusted': ['one'], 'extra_ota': [], 'extra_recovery': []}}
        self.assertEqual(signing.policy_blockers(data), [])
        for changes in ({'updater_uri': ''}, {'updater_included': False}):
            self.assertTrue(signing.policy_blockers({**data, **changes}))

    def test_metadata(self):
        meta = ('ota-type=BLOCK\npre-device=RMX2061\npost-sdk-level=37\npost-timestamp=123\n'
                'post-security-patch-level=2026-12-01\npost-build-incremental=123\n')
        props = ('ro.lineage.device=RMX2061\nro.lineage.releasetype=UNOFFICIAL\nro.lineage.build.version=24.0\n'
                 'ro.build.version.sdk=37\nro.build.date.utc=123\nro.build.version.incremental=123\n'
                 'ro.build.version.security_patch=2026-12-01\n')

        def parse(raw, ramdisk=props):
            with ZipFile(io.BytesIO(), 'w') as archive, patch.object(
                    ota_feed, 'ramdisk_files', return_value=[('prop.default', ramdisk)]):
                archive.writestr('META-INF/com/android/metadata', raw)
                archive.writestr('recovery.img', b'fixture')
                return ota_feed.metadata(archive)

        self.assertEqual(parse(meta), (123, '123', datetime.date(2026, 12, 1)))
        for invalid in (meta + 'ota-wipe=yes', meta + 'pre-build-incremental=121',
                        meta.replace('2061', '2063'), meta + 'post-timestamp=222', meta.replace('BLOCK', 'AB')):
            with self.assertRaises(ValueError):
                parse(invalid)
        with self.assertRaises(ValueError):
            parse(meta, props.replace('UNOFFICIAL', 'NIGHTLY'))

    def test_update_pair(self):
        first = (100, '100', datetime.date(2026, 12, 1))
        second = (200, '200', first[2])
        with tempfile.TemporaryDirectory() as tmp, patch.object(ota_feed, 'inspect') as inspect, \
                patch.object(ota_feed.subprocess, 'check_output', return_value=b'fixture') as subject:
            old, new, cert = (Path(tmp) / n for n in ('old.zip', 'new.zip', 'pub.pem'))
            new.write_bytes(b'candidate')
            inspect.side_effect = [first, second]
            result = ota_feed.generate(old, new, cert, 'v24.0-test')
            self.assertEqual([c.args for c in inspect.call_args_list], [(old, cert), (new, cert)])
            asset = result[0]['files'][0]
            self.assertEqual(result[0]['datetime'], 200)
            self.assertEqual(asset['size'], 9)
            self.assertEqual(asset['sha256'], hashlib.sha256(b'candidate').hexdigest())
            self.assertEqual(asset['url'], f'https://github.com/{signing.REPOSITORY}/releases/download/v24.0-test/new.zip')
            for invalid in (first, (99, '99', first[2]), (200, '100', first[2]),
                            (200, '200', datetime.date(2026, 11, 1))):
                inspect.side_effect = [first, invalid]
                with self.assertRaises(ValueError):
                    ota_feed.generate(old, new, cert, 'v24.0-test')
            with self.assertRaises(ValueError):
                ota_feed.generate(old, new, cert, '../bad')
            subject.return_value = b'CN=DISPOSABLE signing rehearsal'
            with self.assertRaisesRegex(ValueError, 'disposable'):
                ota_feed.generate(old, new, cert, 'v24.0-test')
