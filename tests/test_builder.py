# SPDX-License-Identifier: Apache-2.0
"""Exercise the VM handoff without SSH, Android builds or signing keys."""
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import test_signing as fixtures
import builder
import keyset
import sign_on_builder as worker
import signing


class BuilderTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.SigningTests('test_review_only')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.folder = fixture.root
        fixture.tf['META/misc_info.txt'] = '\n'.join(
            line for line in fixture.tf['META/misc_info.txt'].splitlines()
            if not line.startswith(('extra_recovery_keys=', 'avb_vbmeta_args=')))
        fixture.tf['IMAGES/vbmeta.img'] = fixtures.vbmeta(0)
        for name in ('platform', 'testkey'):
            fixture.tools[f'dev/{name}.x509.pem'] = 'fixture'
        self.nested = {'media.apex': [], 'shim.apex': []}
        (self.folder / 'nested-apks.json').write_text(json.dumps(self.nested))
        self.report = fixture.inventory()
        self.review = fixture.reviewed(self.report)
        del self.review['review']['certificates']['vendor/lineage']
        self.revision = self.report['kit_revision']
        self.keys = self.folder / 'local'
        self.keys.mkdir(mode=0o700)
        for name in signing.key_files(self.review['review']):
            file = self.keys / name
            file.write_bytes(b'only test data')
            file.chmod(0o600)
        self.review_path = self.folder / 'review.json'
        self.review_path.write_text(json.dumps(self.review))

    def test_policy_and_review(self):
        self.assertEqual(builder.local_plan(self.review, self.revision), self.review['review'])
        cmd = signing.plan(self.report, self.review)
        self.assertIn('--package_key', cmd['sign_target_files_apks'])
        for key, value in [('vbmeta_flags', {'vbmeta': 3}), ('avb_args', '--flags 2')]:
            with patch.dict(self.review['target'], {key: value}), self.assertRaisesRegex(ValueError, 'blocked'):
                builder.local_plan(self.review, self.revision)
        with self.assertRaisesRegex(ValueError, 'revision'):
            builder.local_plan(self.review, '0' * 40)
        current = deepcopy(self.report)
        current['target']['incremental'] = '124'
        current['sha256']['target-files.zip'] = 'b' * 64
        out = self.folder / 'new.json'
        builder.prepare(current, self.revision, out, self.review_path)
        updated = json.loads(out.read_text())
        self.assertEqual(updated['review'], self.review['review'])
        self.assertEqual(updated['sha256'], current['sha256'])
        current = deepcopy(self.report)
        current['target']['installed']['A.apk'] = 'new/A.apk'
        with self.assertRaisesRegex(ValueError, 'changed'):
            builder.prepare(current, self.revision, out, self.review_path)

    def test_key_allowlist(self):
        extra = self.keys / 'unrelated.pk8'
        extra.write_bytes(b'unrelated')
        extra.chmod(0o644)
        names = signing.key_files(self.review['review'])
        self.assertNotIn(extra.name, names)
        self.assertEqual(len(names), 12)
        item = self.keys / names[0]
        item.unlink()
        item.symlink_to(extra)
        with self.assertRaises(OSError):
            keyset.load_file(self.keys, item.name)
        with self.assertRaises(ValueError):
            keyset.load_file(self.keys, extra.name)
        with patch.dict(self.review['review']['avb'], {'vbmeta': '../outside'}), self.assertRaises(ValueError):
            signing.key_files(self.review['review'])

    def test_key_pair_failure_and_reuse(self):
        def result(data):
            return subprocess.CompletedProcess([], 0, stdout=data)
        with patch.object(keyset, 'der', lambda data: data), patch.object(subprocess, 'run') as openssl:
            openssl.side_effect = [result(b'one'), result(b'two')]
            with self.assertRaisesRegex(ValueError, 'does not match'):
                keyset.check_keys({'a.pk8': b'fixture', 'a.x509.pem': b'fixture'})
            openssl.side_effect = [result(b'one'), result(b'one')]
            with self.assertRaisesRegex(ValueError, 'multiple filenames'):
                keyset.check_keys({'a.pem': b'fixture', 'b.pem': b'fixture'})

    def test_swap_and_platform_checks(self):
        with patch.object(worker.platform, 'system', return_value='Linux'), \
                patch.object(worker.platform, 'machine', return_value='x86_64'), \
                patch.object(os, 'geteuid', return_value=1000), patch.object(shutil, 'which', return_value=True), \
                patch.object(subprocess, 'check_output', return_value='tmpfs'), \
                patch.object(os, 'access', return_value=True), patch.object(Path, 'read_text', return_value='Header\nswap\n'):
            with self.assertRaisesRegex(ValueError, 'active swap'):
                worker.preflight()
            with patch.object(worker.platform, 'machine', return_value='arm64'), self.assertRaisesRegex(ValueError, 'x86-64'):
                worker.preflight()

    def test_preflight_stops_before_transfer(self):
        self.report['sha256']['target-files.zip'] = 'f' * 64
        with patch.object(worker, 'send') as send, self.assertRaisesRegex(ValueError, 'changed'):
            worker.serve(self.folder, self.report, io.BytesIO(self.review_path.read_bytes() + b'\n'))
        send.assert_not_called()

    def test_invalid_frames(self):
        for i, data in enumerate((b'', b'0\n', b'8\nshort', b'9999999\n', b'1\nxx')):
            with self.subTest(i=i), self.assertRaises(ValueError):
                worker.receive_keys(io.BytesIO(data), self.folder, [f'{i}.pem'])

    def test_nested_scan_mismatch_stops_before_keys(self):
        stream = io.BytesIO(self.review_path.read_bytes() + b'\n')
        with patch.object(worker, 'scan', return_value={'media.apex': ['Changed.apk'], 'shim.apex': []}), \
                patch.object(worker, 'send') as send, patch.object(shutil, 'disk_usage') as usage:
            usage.return_value.free = 50 << 30
            with self.assertRaisesRegex(ValueError, 'Nested APK inventory changed'):
                worker.serve(self.folder, self.report, stream)
            send.assert_not_called()

    def test_staging_cleanup_on_failure(self):
        places = []
        def directory(prefix, dir):
            result = tempfile.TemporaryDirectory(dir=self.folder, prefix=prefix)
            places.append(Path(result.name))
            return result

        def fail(folder, work, keys, review, commands):
            self.assertEqual(sorted(p.name for p in keys.iterdir()), signing.key_files(review))
            raise RuntimeError('mock tool failure')

        frames = b'1\nx' * len(signing.key_files(self.review['review']))
        stream = io.BytesIO(self.review_path.read_bytes() + b'\n' + frames)
        with patch.object(worker, 'TemporaryDirectory', directory), patch.object(worker, 'send'), \
                patch.object(worker, 'scan', return_value=self.nested), \
                patch.object(worker, 'sign', fail), patch.object(worker.signal, 'alarm'), \
                patch.object(shutil, 'disk_usage') as usage, self.assertRaisesRegex(RuntimeError, 'mock tool'):
            usage.return_value.free = 50 << 30
            worker.serve(self.folder, self.report, stream)
        self.assertEqual(len(places), 2)
        self.assertTrue(all(not p.exists() for p in places))

    def test_transport(self):
        # Local process exercises the same bidirectional pipes as SSH.
        program = '''import hashlib, json, sys
line = sys.stdin.buffer.readline()
print(json.dumps({'ready': hashlib.sha256(line).hexdigest()}), flush=True)
assert sys.stdin.buffer.read() == b'4\\nfake'
print(json.dumps({'size': 3, 'sha256': hashlib.sha256(b'ota').hexdigest()}), flush=True)
sys.stdout.buffer.write(b'ota')
'''
        dest = self.folder / 'result'
        builder.transfer([sys.executable, '-c', program], self.review, {'a.pem': b'fake'}, dest)
        self.assertEqual(dest.read_bytes(), b'ota')
        with self.assertRaisesRegex(ValueError, 'confirm'):
            builder.transfer([sys.executable, '-c', 'print("{}")'], self.review, {}, dest)
        with self.assertRaisesRegex(ValueError, 'Interrupted'):
            builder.transfer([sys.executable, '-c', program.replace("'size': 3", "'size': 4")],
                             self.review, {'a.pem': b'fake'}, self.folder / 'partial')

    def test_verified_output_only(self):
        def download(cmd, reviewed, files, path):
            self.assertEqual(sorted(files), signing.key_files(self.review['review']))
            path.write_bytes(fixtures.archive({'recovery.img': b'fixture',
                                              'META-INF/com/android/metadata': 'post-build-incremental=123'}))
        dest = self.folder / 'candidate'
        with patch.object(builder, 'der', lambda b: b), patch.object(builder, 'check_keys'), \
                patch.object(builder, 'transfer', download), \
                patch.object(builder, 'verify') as verify, patch.object(subprocess, 'run'):
            verify.side_effect = ValueError('invalid signer')
            with self.assertRaisesRegex(ValueError, 'invalid signer'):
                builder.sign([], self.revision, self.review_path, self.keys, dest)
            self.assertFalse(dest.exists())
            verify.side_effect = None
            builder.sign([], self.revision, self.review_path, self.keys, dest)
            self.assertEqual({p.name for p in dest.iterdir()}, {'ota.zip', 'ota.x509.pem', 'recovery.img', 'SHA256SUMS'})
            with self.assertRaisesRegex(ValueError, 'new output'):
                builder.sign([], self.revision, self.review_path, self.keys, dest)

    def test_worker_pipeline(self):
        review = self.review['review']
        commands = signing.plan(self.report, self.review)
        tmp = self.folder / 'work'
        tmp.mkdir()
        worker.unpack_tools(self.folder / 'otatools.zip', tmp / 'tools', review)
        images = {p + '.img': p.encode() for p in ('boot', 'recovery', 'dtbo', 'vbmeta', 'vbmeta_system',
                                                  'system', 'system_ext', 'product', 'vendor', 'odm')}
        certs = fixtures.archive({'cert': b'only test data'})
        seen = []
        def execute(args, cwd, temp):
            self.assertNotIn('@KEYS@', str(args))
            name = Path(args[0]).name
            seen.append(name)
            if name == 'sign_target_files_apks':
                self.assertIn(f'dev/platform={self.keys}/platform', args)
                payload = {'IMAGES/' + k: v for k, v in images.items()}
                payload['SYSTEM/build.prop'] = f'lineage.updater.uri={signing.FEED_URL}\n'
                payload['SYSTEM_EXT/priv-app/Updater/Updater.apk'] = 'fixture'
                for p in ('SYSTEM', 'RECOVERY/RAMDISK/system'):
                    payload[p + '/etc/security/otacerts.zip'] = certs
                args[-1].write_bytes(fixtures.archive(payload))
            elif name == 'ota_from_target_files':
                self.assertEqual(args[-2], tmp / 'signed-target-files.zip')
                args[-1].write_bytes(fixtures.archive(images))
            else:
                self.assertEqual(name, 'avbtool')
        with patch.object(worker, 'run', execute), patch.object(worker, 'der', lambda b: b):
            result = worker.sign(self.folder, tmp, self.keys, review, commands)
        self.assertEqual(seen, ['sign_target_files_apks'] + ['avbtool'] * 4 + ['ota_from_target_files'])
        with ZipFile(result) as z:
            self.assertEqual(z.read('recovery.img'), b'recovery')

    def test_ssh_and_snapshot(self):
        with self.assertRaises(ValueError):
            builder.ssh('-bad', 'true')
        self.assertIn('-oStrictHostKeyChecking=yes', builder.ssh('vm', 'true'))
        self.assertIn('-oForwardAgent=no', builder.ssh('vm', 'true'))
        repo = self.folder / 'repo'
        subprocess.run(['git', 'init', '-q', repo], check=True)
        git = lambda *args: subprocess.check_output(['git', '-C', repo, *args], text=True).strip()
        for n in range(2):
            (repo / 'hello').write_text(str(n))
            git('add', 'hello')
            git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit',
                '--no-gpg-sign', '-qm', 'snapshot')
        (repo / 'untracked').write_text('local')
        target = self.folder / 'new-kit'
        with patch.object(builder, 'ROOT', repo), patch.object(builder, 'ssh', lambda h, cmd: ['bash', '-c', cmd]):
            builder.deploy('fixture', str(target), git('rev-parse', 'HEAD'))
        self.assertFalse((target / 'untracked').exists())
        self.assertEqual((target / 'hello').read_text(), '1')
        self.assertEqual(subprocess.check_output(['git', '-C', target, 'rev-list', '--count', 'HEAD']).strip(), b'1')
