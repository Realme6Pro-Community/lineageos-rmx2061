#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Explicit local smoke test with disposable keys, no connection to a builder."""
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_keyset import example_review
import keyset
from signing import require


def main():
    os.umask(0o077)
    password = secrets.token_urlsafe(32)

    def cli(*args):
        with patch.object(sys, 'argv', ['keyset.py', *map(str, args)]), \
                patch.object(keyset.getpass, 'getpass', return_value=password):
            keyset.main()

    with TemporaryDirectory(prefix='rmx2061-disposable-') as tmp:
        root = Path(tmp)
        review = root / keyset.REVIEW
        doc = example_review()
        review.write_text(json.dumps(doc))
        archive = root / 'test.age'
        cli('setup', '--disposable', review, archive)
        cli('verify', archive)
        original = archive.read_bytes()
        require(original.startswith(b'age-encryption.org/v1\n'), 'Wrong backup format')
        damaged = original[:-1] + bytes([original[-1] ^ 1])
        for data, phrase in ((original, secrets.token_urlsafe(32)), (damaged, password)):
            try:
                keyset.unpack(data, phrase)
            except ValueError as exc:
                require('authenticate' in str(exc), 'Unexpected failure mode')
            else:
                raise RuntimeError('Invalid archive was accepted')
        print('Rejected incorrect passphrase and modified ciphertext')
        restored = root / 'restored'
        cli('restore', archive, restored)
        files = keyset.load_directory(restored, doc['review'])
        require(len(files) == 12 and all(item.stat().st_mode & 0o777 == 0o600
                                         for item in restored.iterdir()), 'Unexpected restore contents or permissions')
        second = root / 'second.age'
        (restored / 'unrelated').write_text('do not include')
        cli('backup', restored / keyset.REVIEW, restored, second)
        require(keyset.unpack(second.read_bytes(), password) == (doc, files), 'Recreated backup differs')
        require(original != second.read_bytes(),
                'Expected independently encrypted backups')
    require(not root.exists(), 'Disposable directory remains')
    print('Round trip passed. Removed temporary keys and backups.')


if __name__ == '__main__':
    main()
