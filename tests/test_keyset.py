# SPDX-License-Identifier: Apache-2.0
"""File and review checks without generating real signing keys."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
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

    def test_setup_requires_one_explicit_mode(self):
        for modes in ([], ['--disposable', '--permanent']):
            args = ['keyset.py', 'setup', *modes, 'review.json', 'backup.age']
            with self.subTest(modes=modes), patch.object(sys, 'argv', args), \
                    redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                keyset.main()
            self.assertEqual(exc.exception.code, 2)

    def test_permanent_setup_only_creates_an_encrypted_backup(self):
        review = self.root / 'review.json'
        archive = self.root / 'backup.age'
        review.write_text(json.dumps(self.doc))
        args = ['keyset.py', 'setup', '--permanent', str(review), str(archive)]
        with patch.object(sys, 'argv', args), redirect_stdout(io.StringIO()), \
                patch.object(keyset.os, 'umask'), patch.object(keyset.resource, 'setrlimit'), \
                patch.object(keyset, 'age') as age, patch.object(keyset, 'check_keys'), \
                patch.object(keyset, 'der', lambda c: c), patch.object(keyset, 'prompt', return_value='a' * 20) as prompt, \
                patch.object(keyset, 'generate', return_value=self.files) as generate:
            cipher = age.return_value.passphrase
            cipher.encrypt.return_value = b'encrypted'
            cipher.decrypt.side_effect = lambda data, password: cipher.encrypt.call_args.args[0]
            keyset.main()
            with self.assertRaisesRegex(ValueError, 'new .age'):
                keyset.main()
            prompt.assert_called_once_with(confirm=True)
            generate.assert_called_once_with(self.doc['review'], permanent=True)
            cipher.decrypt.assert_called_once_with(b'encrypted', 'a' * 20)
        self.assertEqual(archive.read_bytes(), b'encrypted')
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
        self.assertEqual(set(self.root.iterdir()), {review, archive})

    def test_reject_rehearsal_or_shared_alias_before_permanent_setup(self):
        review = self.doc['review']
        keyset.check_permanent_review(review)
        for alias in ('rehearsal-ota', 'DISPOSABLE', 'platform'):
            with self.subTest(alias=alias), self.assertRaises(ValueError):
                review['certificates'][review['ota_signer']] = alias
                keyset.check_permanent_review(review)

    def test_signing_profiles(self):
        for permanent, days in [(False, '7'), (True, '10000')]:
            with self.subTest(permanent=permanent), redirect_stdout(io.StringIO()), \
                    patch.object(keyset.subprocess, 'check_output', return_value=b'fixture') as openssl:
                self.assertEqual(keyset.generate(self.doc['review'], permanent=permanent), self.files)
                commands = [call.args[0] for call in openssl.call_args_list]
                certs = [cmd for cmd in commands if cmd[1] == 'req']
                self.assertEqual(len(certs), 4)
                for cmd in certs:
                    self.assertEqual(cmd[cmd.index('-days') + 1], days)
                    self.assertEqual('DISPOSABLE' in cmd[cmd.index('-subj') + 1], not permanent)
                    self.assertEqual(cmd[cmd.index('-key') + 1], '/dev/stdin')
                sizes = [cmd[-1] for cmd in commands if cmd[1] == 'genpkey']
                self.assertEqual(sizes.count('rsa_keygen_bits:2048'), 3)
                self.assertEqual(sizes.count('rsa_keygen_bits:4096'), 5)
                self.assertFalse(any('-out' in cmd for cmd in commands))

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
