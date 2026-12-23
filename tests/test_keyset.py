# SPDX-License-Identifier: Apache-2.0
"""File and review checks; real key generation lives in the opt-in rehearsal."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_signing as fixtures
import builder
import keyset
import signing


def example_review():
    fixture = fixtures.SigningTests('test_review_only')
    fixture.setUp()
    try:
        fixture.tf['META/misc_info.txt'] = '\n'.join(
            line for line in fixture.tf['META/misc_info.txt'].splitlines()
            if not line.startswith(('extra_recovery_keys=', 'avb_vbmeta_args=')))
        fixture.tf['IMAGES/vbmeta.img'] = fixtures.vbmeta(0)
        doc = fixture.reviewed(fixture.inventory())
        del doc['review']['certificates']['vendor/lineage']
        return doc
    finally:
        fixture.doCleanups()


class KeysetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.doc = example_review()
        self.files = {name: b'fixture' for name in signing.key_files(self.doc['review'])}

    def test_review_and_path_guards(self):
        with self.assertRaisesRegex(ValueError, 'outside the kit'):
            keyset.outside(keyset.ROOT / 'backup.age')
        with self.assertRaisesRegex(ValueError, 'unique on macOS'):
            self.doc['review']['certificates']['dev/testkey'] = 'PLATFORM'
            keyset.review_map(self.doc)
        self.doc['review']['certificates']['dev/testkey'] = '../outside'
        with self.assertRaisesRegex(ValueError, 'invalid alias'):
            keyset.review_map(self.doc)

    def test_restore_only_exact_contents(self):
        dest = self.root / 'keys'
        with self.assertRaisesRegex(ValueError, 'differs'):
            keyset.restore(dest, self.doc, {**self.files, '../escape': b'bad'})
        self.assertFalse(dest.exists())
        keyset.restore(dest, self.doc, self.files)
        self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in dest.iterdir()))
        self.assertEqual(json.loads((dest / keyset.REVIEW).read_text()), self.doc)
        with self.assertRaisesRegex(ValueError, 'new directory'):
            keyset.restore(dest, self.doc, self.files)

    def test_invalid_archive_entries(self):
        class Fixture:
            @staticmethod
            def decrypt(data, password):
                return data

        with patch.object(keyset, 'age') as age, patch.object(keyset, 'check_keys') as check:
            age.return_value.passphrase = Fixture
            items = {keyset.REVIEW: json.dumps(self.doc), **self.files}
            for bad in ({**items, '../escape': 'x'}, {**items, 'extra.pk8': 'x'},
                        {k: v for k, v in items.items() if k != 'release.pk8'}):
                with self.assertRaises(ValueError):
                    keyset.unpack(fixtures.archive(bad), 'fixture')
            check.assert_not_called()

    def test_password_confirmation(self):
        with patch.object(keyset.getpass, 'getpass', side_effect=['short']):
            with self.assertRaisesRegex(ValueError, 'minimum'):
                keyset.prompt(True)
        with patch.object(keyset.getpass, 'getpass', side_effect=['a' * 20, 'b' * 20]):
            with self.assertRaisesRegex(ValueError, 'differ'):
                keyset.prompt(True)
        with patch.object(keyset.getpass, 'getpass', side_effect=keyset.getpass.GetPassWarning()):
            with self.assertRaisesRegex(ValueError, 'interactive terminal'):
                keyset.prompt()

    def test_archive_must_match_current_aliases_before_ssh(self):
        current = deepcopy(self.doc)
        current['review']['avb']['vbmeta'] = 'newroot'
        review = self.root / 'review.json'
        review.write_text(json.dumps(current))
        with patch.object(builder, 'unlock', return_value=(self.doc, self.files)), \
                patch.object(builder, 'transfer') as send, self.assertRaisesRegex(ValueError, 'aliases differ'):
            builder.sign([], current['kit_revision'], review, None, self.root / 'out', self.root / 'test.age')
        send.assert_not_called()

    def test_archive_handoff_only_sends_reviewed_files(self):
        current = deepcopy(self.doc)
        current['target']['incremental'] = '124'
        review = self.root / 'review.json'
        review.write_text(json.dumps(current))
        sent = []

        def receive(cmd, reviewed, files, out):
            self.assertEqual(reviewed, current)
            sent.extend(files)
            raise OSError('simulated disconnect')

        with patch.object(builder, 'unlock', return_value=(self.doc, dict(self.files))), \
                patch.object(builder, 'der', lambda c: c), patch.object(builder, 'transfer', receive), \
                self.assertRaisesRegex(OSError, 'simulated disconnect'):
            builder.sign([], current['kit_revision'], review, None, self.root / 'out', self.root / 'test.age')
        self.assertEqual(sent, signing.key_files(current['review']))
        self.assertEqual(list(self.root.iterdir()), [review])

    def test_no_partial_restore_or_overwrite(self):
        dest = self.root / 'keys'
        with patch.object(keyset, 'load_directory', return_value={}), self.assertRaises(ValueError):
            keyset.restore(dest, self.doc, self.files)
        self.assertEqual(list(self.root.iterdir()), [])
        archive = self.root / 'backup.age'
        archive.write_bytes(b'original')
        with self.assertRaisesRegex(ValueError, 'new .age'):
            keyset.save(archive, self.doc, self.files, 'a' * 20)
        self.assertEqual(archive.read_bytes(), b'original')
