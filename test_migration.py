"""Disposable HOME only, with no robot connection or credential access."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / 'Migrer-vers-RPM.py'


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.env = dict(os.environ, HOME=str(self.home))
        self.env.pop('XDG_DATA_HOME', None)
        self.env.pop('SUDO_USER', None)
        self.files = {
            self.home / '.local/share/applications/aspirateur-robot-kde.desktop': b'old desktop',
            self.home / '.local/share/tress-roomba/roomba.py': b'old insecure app',
            self.home / '.local/share/icons/hicolor/scalable/apps/aspirateur-robot-kde.svg': b'old icon',
        }
        for path, data in self.files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.config = self.home / '.config/aspirateur-robot-kde/cert.sha256'
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(b'fake pin')

    def run_migration(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=self.env,
                              capture_output=True, text=True, timeout=5)

    def test_default_is_read_only(self):
        result = self.run_migration()
        self.assertEqual(result.returncode, 1, result.stderr)
        for path, content in self.files.items():
            self.assertEqual(path.read_bytes(), content)
        self.assertEqual(self.config.read_bytes(), b'fake pin')

    def test_explicit_migration_keeps_reversible_private_backup(self):
        result = self.run_migration('--mettre-de-cote')
        self.assertEqual(result.returncode, 0, result.stderr)
        backups = list((self.home / '.local/share').glob('aspirateur-robot-kde-ancienne-installation-*'))
        self.assertEqual(len(backups), 1)
        backup = backups[0]
        self.assertEqual(backup.stat().st_mode & 0o777, 0o700)
        for path, content in self.files.items():
            self.assertFalse(path.exists())
            self.assertEqual((backup / path.relative_to(self.home)).read_bytes(), content)
        self.assertEqual(self.config.read_bytes(), b'fake pin')
        self.assertEqual(self.run_migration().returncode, 0)

    def test_symlink_refusal_moves_nothing(self):
        link = next(iter(self.files))
        link.unlink()
        link.symlink_to(self.config)
        result = self.run_migration('--mettre-de-cote')
        self.assertEqual(result.returncode, 2)
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.config.read_bytes(), b'fake pin')
        self.assertTrue(all(path.exists() for path in self.files))

    def test_installer_refuses_system_package_before_installing(self):
        commands = self.home / 'fake-bin'
        commands.mkdir()
        rpm = commands / 'rpm'
        rpm.write_text('#!/bin/sh\nexit 0\n')
        rpm.chmod(0o755)
        result = subprocess.run(['bash', str(ROOT/'Installer.sh')],
                                env=dict(self.env, PATH=str(commands)+':'+self.env['PATH']),
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 1)
        self.assertIn('installation système', result.stderr)
        for path, content in self.files.items():
            self.assertEqual(path.read_bytes(), content)


if __name__ == '__main__':
    unittest.main()
