"""Regression tests for release automation, including Salt dependency versions."""
import os
import tempfile
import subprocess
import unittest
from unittest.mock import patch
from pathlib import Path

import bump_version as mod


class VersionTests(unittest.TestCase):
    def test_remote_tags_without_history(self):
        response = 'a'*40 + '\trefs/tags/v0.5.32\n' + 'b'*40 + '\trefs/tags/v2.0.3\n'
        with patch.object(mod.subprocess, 'check_output', return_value=response) as call:
            self.assertEqual(mod.remote_tags(), ['v0.5.32', 'v2.0.3'])
            call.assert_called_once_with(
                ['git', 'ls-remote', '--tags', '--refs', 'origin'],
                text=True, timeout=60,
            )
        with patch.object(mod.subprocess, 'check_output',
                          side_effect=subprocess.TimeoutExpired('git', 60)):
            with self.assertRaises(subprocess.TimeoutExpired):
                mod.remote_tags()

    def test_release_versions(self):
        for kind, old, tag, expected in [
            ('tools', '0.5.31', 'v0.5.32', '0.5.33'),
            ('pdk', '0.4.53', 'v0.4.54', '0.4.55'),
        ]:
            with self.subTest(repo=kind), tempfile.TemporaryDirectory() as tmp:
                original = Path.cwd()
                try:
                    os.chdir(tmp)
                    package, grain, init = mod.CONFIG[kind]
                    project = Path(package) / 'pyproject.toml'
                    project.parent.mkdir(parents=True)
                    project.write_text(f'[project]\nname = "test"\nversion = "{old}"\n')
                    xml = f'<salt-grain>\r\n <name>test</name>\r\n <version>{old}</version>\r\n <api-version>0.27</api-version>\r\n <depends><name>xsection</name><version>1.7</version></depends>\r\n</salt-grain>\r\n'
                    Path(grain).write_bytes(xml.encode())
                    if init:
                        Path(init).parent.mkdir(parents=True)
                        Path(init).write_bytes(f'__version__ = "{old}"\r\n'.encode())
                    _, fields = mod.read_versions(kind)
                    self.assertEqual(mod.next_version(fields, [tag, 'v2.0.0', 'v2.0.3'], [old], 'patch', tag), expected)
                    self.assertEqual(mod.next_version(fields, [tag], ['1.2.9'], 'minor', tag), '1.3.0')
                    self.assertEqual(mod.next_version(fields, [tag], ['1.2.9'], 'major', tag), '2.0.0')
                    self.assertEqual(
                        mod.next_version(fields, [tag, 'v' + expected], [old], 'patch', tag),
                        mod.render(mod.bump(mod.required(expected), 'patch')),
                    )
                    with self.assertRaisesRegex(ValueError, 'already tagged'):
                        mod.next_version(fields, [tag, 'v1.0.0'], [old], 'major', tag)
                    # CRLF is intentional in existing Salt XML; reproduce the CI check.
                    subprocess.run(['git', 'init', '-q'], check=True)
                    subprocess.run(['git', 'add', '.'], check=True)
                    with self.assertRaises(ValueError):
                        mod.check(kind, tag)
                    mod.update(fields, expected)
                    subprocess.run(['git', '-c', 'core.whitespace=cr-at-eol',
                                    'diff', '--check'], check=True)
                    self.assertEqual(mod.check(kind, 'v' + expected), expected)
                    self.assertEqual(Path(grain).read_bytes(), xml.replace(old, expected).encode())
                    if init:
                        self.assertIn(b'\r\n', Path(init).read_bytes())
                    Path(grain).write_text(f'<salt-grain><version>{expected}</version><version>{expected}</version></salt-grain>')
                    with self.assertRaises(ValueError):
                        mod.read_versions(kind)
                finally:
                    os.chdir(original)


if __name__ == '__main__':
    unittest.main()
