# SPDX-License-Identifier: Apache-2.0
"""Exercise the real Git commands on small, disposable source projects."""
import subprocess
import sys
import tempfile
import unittest
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import manifest
import patches


def diff(old, new):
    return f'--- a/value\n+++ b/value\n@@ -1,3 +1,3 @@\n start\n-{old}\n+{new}\n end\n'


class PatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.series = self.root / 'patches'
        self.pins = {}
        for key in ('a', 'b'):
            repo = self.root / key
            repo.mkdir()
            patches.git(repo, 'init', '-q')
            (repo / 'value').write_text('start\nclean\nend\n')
            patches.git(repo, 'add', 'value')
            patches.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                        'commit', '--no-gpg-sign', '-qm', 'fixture')
            self.pins[key] = patches.git(repo, 'rev-parse', 'HEAD')
            directory = self.series / key
            directory.mkdir(parents=True)
            (directory / 'series').write_text('# explicit order\n0002-first.patch\n0001-last.patch\n')
            (directory / '0002-first.patch').write_text(diff('clean', 'middle'))
            (directory / '0001-last.patch').write_text(diff('middle', 'normal'))
        extra = self.series / 'diagnostics/a'
        extra.mkdir(parents=True)
        (extra / 'series').write_text('0001-test.patch\n')
        (extra / '0001-test.patch').write_text(diff('normal', 'diagnostic'))

    def manage(self, action, diagnostic=False):
        groups = patches.load_series(self.series, self.pins)
        patches.manage(self.root, self.pins, groups, action, diagnostic)

    def values(self):
        return [(self.root / key / 'value').read_text().splitlines()[1] for key in self.pins]

    def test_round_trip(self):
        self.manage('check')
        self.assertEqual(self.values(), ['clean', 'clean'])
        self.manage('apply')
        self.manage('apply')
        self.assertEqual(self.values(), ['normal', 'normal'])
        self.manage('apply', True)
        self.assertEqual(self.values(), ['diagnostic', 'normal'])
        with self.assertRaises(ValueError):
            self.manage('apply')
        self.manage('revert', True)
        self.assertEqual(self.values(), ['normal', 'normal'])
        self.manage('revert')
        self.manage('revert')
        for key in self.pins:
            self.assertEqual(patches.git(self.root / key, 'status', '--porcelain'), '')

    def test_no_writes_on_preflight_failure(self):
        self.pins['b'] = 'a' * 40
        with self.assertRaisesRegex(ValueError, 'Wrong HEAD'):
            self.manage('apply')
        self.assertEqual(self.values(), ['clean', 'clean'])

    def test_no_writes_on_dirty_tree(self):
        other = self.root / 'b/other'
        other.write_text('keep me')
        with self.assertRaisesRegex(ValueError, 'Unexpected edits'):
            self.manage('apply')
        patches.git(self.root / 'b', 'add', 'other')
        with self.assertRaisesRegex(ValueError, 'Staged'):
            self.manage('apply')
        self.assertEqual(other.read_text(), 'keep me')
        self.assertEqual(self.values(), ['clean', 'clean'])

    def test_partial_series_is_preserved(self):
        patches.change(self.root / 'b', self.series / 'b/0002-first.patch', False)
        with self.assertRaisesRegex(ValueError, 'incomplete series'):
            self.manage('apply')
        self.assertEqual(self.values(), ['clean', 'middle'])

    def test_failed_apply_rolls_back_only_new_changes(self):
        original = patches.change
        def fail(repo, file, reverse):
            if repo.name == 'b' and not reverse:
                raise subprocess.CalledProcessError(1, 'git apply')
            original(repo, file, reverse)
        with patch.object(patches, 'change', fail), self.assertRaises(subprocess.CalledProcessError):
            self.manage('apply')
        self.assertEqual(self.values(), ['clean', 'clean'])

    def test_bad_series(self):
        for entry in ('../other.patch', '0001-missing.patch', '0002-first.patch\n0002-first.patch',
                      '0002-first.patch', ''):
            (self.series / 'a/series').write_text(entry)
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                self.manage('check')


class ManifestTests(unittest.TestCase):
    def test_upstream_preserves_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'review.xml'
            subprocess.run([sys.executable, manifest.__file__, '--upstream', '--output', str(output)],
                           check=True, capture_output=True)
            manifest.validate(resolved=output)
            projects = manifest.projects(ET.parse(output).getroot())
            for path in manifest.projects(ET.parse(manifest.DEVICE).getroot()):
                self.assertEqual(projects[path].get('remote'), 'realme-atoll')

    def test_document_links(self):
        for folder in ('', 'docs', 'patches', 'patches/diagnostics'):
            for page in (manifest.ROOT / folder).glob('*.md'):
                for url in re.findall(r'\]\(([^)]+)\)', page.read_text()):
                    if ':' not in url:
                        self.assertTrue((page.parent / url.split('#')[0]).exists(), (page, url))

    def test_pins(self):
        pins = manifest.validate()
        self.assertEqual(len(pins), 1247)
        self.assertEqual(set(patches.load_series(manifest.ROOT / 'patches', pins)),
                         {'device/realme/RMX2061', 'device/realme/sm7125-common',
                           'kernel/realme/sm7125', 'hardware/dolby', 'prebuilts/extract-tools',
                           'system/core', 'vendor/lineage'})

    def test_unpinned_or_mismatched(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'device.xml'
            for rev in ('main', '1' * 40):
                f.write_text(manifest.DEVICE.read_text().replace(
                    manifest.validate()['device/realme/RMX2061'], rev))
                with self.assertRaises(ValueError):
                    manifest.validate(device=f)
