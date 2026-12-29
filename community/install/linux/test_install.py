"""Installer tests with disposable HOME and shell stubs. No live host or voice setup."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.work = Path(tmp)
        self.home = self.work / 'Fixture $home 100% space'
        self.home.mkdir(mode=0o700)
        self.release = self.work / 'Release files'
        self.app = self.release / 'app'
        self.helper = self.app / 'community/voice/setup.sh'
        self.helper.parent.mkdir(parents=True)
        self.helper.write_text('echo "test voice: $1"\n')
        self.google = self.app / 'community/integrations/google.py'
        self.google.parent.mkdir(parents=True)
        self.google.write_text('import sys\nprint("mock-google:", *sys.argv[1:])\n')
        self.install = self.release / 'install.sh'
        shutil.copy2(Path(__file__).with_name('install.sh'), self.install)
        self.native = self.app / 'larpcode-community'
        self.manifest = self.release / 'SHA256SUMS.txt'
        self.root = self.home / '.local/opt/larpcode-community'
        self.menu = self.home / '.local/share/applications/larpcode-community.desktop'
        self.connect = self.menu.with_name('larpcode-community-connect.desktop')
        self.tray = self.menu.with_name('larpcode-community-tray.desktop')
        self.cmd = self.home / '.local/bin/larpcode-community'
        self.nightfall = self.cmd.with_name('nightfall-relay')
        self.env = dict(HOME=str(self.home), PATH='/usr/bin:/bin', LANG='C.UTF-8')
        (self.app / 'sable-relay.png').write_bytes(b'fixture')
        self.publish('v1')

    def publish(self, version, relative=False):
        self.native.write_text('#!/bin/sh\nprintf "%s\\n" "' + version + '" "$@"\n')
        folder = self.app if relative else self.release
        self.manifest.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()
                                         + '  ' + str(p.relative_to(folder)) + '\n'
                                         for p in self.app.rglob('*') if p.is_file()))

    def run_cli(self, *argv, ok=True):
        p = subprocess.run(argv, cwd=self.work, text=True, capture_output=True, env=self.env,
                           stdin=subprocess.DEVNULL, timeout=8)
        self.assertEqual(p.returncode == 0, ok, p.stderr + p.stdout)
        return p.stdout.strip()

    @unittest.skipUnless(os.access('/usr/bin/konsole', os.X_OK), 'requires Konsole')
    def test_kde_identity(self):
        self.env['XDG_CURRENT_DESKTOP'] = 'KDE'
        self.run_cli('bash', self.install)
        for entry, suffix in [(self.menu, ''), (self.connect, ' Connect')]:
            text = entry.read_text()
            self.assertIn('Terminal=false', text)
            self.assertIn('--desktopfile ' + entry.stem + ' ', text)
            self.assertIn('"LocalTabTitleFormat=Nightfall Cortex' + suffix + '"', text)
            self.assertIn(' -p "Icon=', text)
            if shutil.which('desktop-file-validate'):
                self.run_cli('desktop-file-validate', entry)

    def test_install_update_rollback_and_remove(self):
        stock = self.home / '.config/opencode/settings.json'
        stock.parent.mkdir(parents=True)
        stock.write_text('untouched')
        self.run_cli('bash', self.install)
        self.assertIn('Name=Nightfall Cortex\n', self.menu.read_text())
        self.assertIn('Icon=' + str(self.root / 'current/sable-relay.png'), self.menu.read_text())
        self.assertIn('Terminal=true', self.menu.read_text())
        self.assertIn('Exec="', self.menu.read_text())
        if shutil.which('desktop-file-validate'):
            self.assertEqual(self.run_cli('desktop-file-validate', self.menu), '')
        self.assertEqual(self.run_cli(self.cmd, 'two words', '$(false)'), 'v1\ntwo words\n$(false)')
        self.assertEqual(self.run_cli(self.cmd, '--setup-voice', 'two words'), 'test voice: two words')
        self.assertEqual(self.run_cli(self.nightfall), 'v1')
        self.menu.unlink()
        self.run_cli('bash', self.install)
        self.assertTrue(self.menu.is_file())
        self.assertEqual(len(list(self.root.glob('release-*'))), 1)
        self.run_cli(self.cmd, '--rollback', ok=False)
        for version in ('v2','v3'):
            self.publish(version, relative=True)
            self.run_cli('bash', self.install)
            self.assertEqual(self.run_cli(self.cmd), version)
            self.assertEqual(len(list(self.root.glob('release-*'))), 2)
        shutil.rmtree(self.release)
        self.run_cli(self.nightfall, '--rollback')
        self.assertEqual(self.run_cli(self.cmd), 'v2')
        self.run_cli(self.cmd, '--uninstall')
        self.assertEqual(self.nightfall.is_symlink(), False)
        for path in (self.root, self.menu, self.cmd, self.connect):
            self.assertFalse(path.exists() or path.is_symlink())
        self.assertEqual(stock.read_text(),'untouched')

    def menu_input(self, *lines):
        # Both stdin and stdout must be a terminal. The only executable and
        # Python helper in this temporary installation are fixture stubs.
        master, slave = os.openpty()
        try:
            with subprocess.Popen([self.cmd, '--connect'], stdin=slave, stdout=slave, stderr=slave,
                                  cwd=self.work, env=self.env) as proc:
                os.write(master, ('\n'.join(lines) + '\n\n').encode())
                try:
                    self.assertEqual(proc.wait(timeout=5), 0)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            return os.read(master, 4096).decode().replace('\r','')
        finally:
            os.close(master)
            os.close(slave)

    def test_connect_menu(self):
        self.run_cli('bash', self.install)
        self.assertIn('Name=Nightfall Cortex Connect', self.connect.read_text())
        self.assertIn('" --connect', self.connect.read_text())
        if shutil.which('desktop-file-validate'):
            self.run_cli('desktop-file-validate', self.connect)
        self.run_cli(self.cmd, '--connect', ok=False)
        for option, command in [('2', 'setup gmail'), ('3', 'setup calendar'), ('4', 'setup drive'),
                                ('5', 'setup gmail calendar drive'), ('6', 'status')]:
            output = self.menu_input(option)
            self.assertIn('mock-google: ' + command + '\n', output)
            self.assertNotIn('pair\n--remote', output)
        for choice in ('1', '1; false', '$HOME', ''):
            output = self.menu_input(choice, 'n')
            self.assertNotIn('pair\n--remote', output)
            self.assertNotIn('mock-google:', output)
        self.assertIn('v1\npair\n--remote\n', self.menu_input('1', 'y'))
        self.connect.unlink()
        self.run_cli('bash', self.install)
        self.assertTrue(self.connect.is_file())
        self.assertFalse((self.home / '.config').exists())

    def test_connect_collision(self):
        self.connect.parent.mkdir(parents=True)
        self.connect.write_text('unrelated')
        self.run_cli('bash', self.install, ok=False)
        self.assertEqual(self.connect.read_text(), 'unrelated')
        self.assertFalse(self.cmd.exists())

    def test_tray_rollback_and_remove(self):
        self.run_cli('bash', self.install)
        self.assertFalse(self.tray.is_symlink())
        self.run_cli(self.cmd, '--tray', ok=False)
        folder = self.app / 'community/install/linux/tray'
        folder.mkdir(parents=True)
        (folder / 'tray.py').write_text('print("test tray")\n')
        self.publish('v2')
        self.run_cli('bash', self.install, ok=False)
        self.assertEqual(self.run_cli(self.cmd), 'v1')
        for name in ('control.py', 'konsole.py'):
            (folder / name).touch()
        self.publish('v2')
        self.run_cli('bash', self.install)
        self.assertEqual(self.run_cli(self.cmd), 'v2')
        deps = all(shutil.which(x, path=self.env['PATH']) for x in ('systemd-run', 'gio'))
        if deps:
            deps = subprocess.run(['python3', '-IB', '-c', 'import PyQt6.QtWidgets, psutil'],
                                  env=self.env, capture_output=True).returncode == 0
        if deps:
            self.assertIn('Name=Nightfall Cortex Tray\n', self.tray.read_text())
            self.assertIn('Terminal=false', self.tray.read_text())
            self.assertIn('Icon=' + str(self.root / 'current/sable-relay.png'), self.tray.read_text())
            self.assertIn('" --tray', self.tray.read_text())
            if shutil.which('desktop-file-validate'):
                self.run_cli('desktop-file-validate', self.tray)
            self.assertEqual(self.run_cli(self.cmd, '--tray'), 'test tray')
        self.run_cli(self.cmd, '--rollback')
        self.assertEqual(self.run_cli(self.cmd), 'v1')
        self.assertFalse(self.tray.is_symlink())
        self.run_cli('bash', self.install)
        self.run_cli(self.cmd, '--uninstall')
        self.assertFalse(self.tray.is_symlink())

    def test_tray_collision(self):
        self.tray.parent.mkdir(parents=True)
        self.tray.write_text('unrelated')
        self.run_cli('bash', self.install, ok=False)
        self.assertEqual(self.tray.read_text(), 'unrelated')
        self.assertFalse(self.cmd.exists())

    def test_bad_upgrade_keeps_active_copy(self):
        self.run_cli('bash', self.install)
        self.native.write_text('bad')
        self.run_cli('bash', self.install, ok=False)
        self.assertEqual(self.run_cli(self.cmd), 'v1')
        self.assertEqual(len(list(self.root.glob('release-*'))), 1)
        self.assertFalse((self.root / 'previous').is_symlink())

    def test_incomplete_malicious_and_duplicate_manifests(self):
        original = self.manifest.read_text()
        for body in ('', 'broken', original.splitlines()[0], original + original,
                     original.replace('app/', '../'), original.replace('app/', '/tmp/')):
            with self.subTest(body=body):
                self.manifest.write_text(body)
                self.run_cli('bash', self.install, ok=False)
                self.assertFalse(self.root.exists())
        self.manifest.write_text(original)
        (self.app / 'unexpected.txt').touch()
        self.run_cli('bash', self.install, ok=False)

    def test_symlinks_and_collisions(self):
        self.native.unlink()
        self.native.symlink_to(self.helper)
        self.publish_manifest_for_link()
        self.run_cli('bash', self.install, ok=False)
        self.native.unlink()
        self.publish('original')
        self.cmd.parent.mkdir(parents=True)
        self.cmd.write_text('keep')
        self.run_cli('bash', self.install, ok=False)
        self.assertEqual(self.cmd.read_text(), 'keep')
        self.cmd.unlink()
        self.cmd.symlink_to(self.helper)
        self.run_cli('bash', self.install, ok=False)
        self.assertEqual(self.cmd.resolve(), self.helper)
        self.assertFalse(self.menu.exists())

    def publish_manifest_for_link(self):
        # A matching digest must never permit a link instead of a packaged file.
        digest = hashlib.sha256(self.helper.read_bytes()).hexdigest()
        self.manifest.write_text(''.join(f'{digest}  app/{name}\n' for name in
                                         ('community/voice/setup.sh','larpcode-community')))

    def test_local_changes_preserved(self):
        self.run_cli('bash', self.install)
        (self.root / 'current/unmanaged').write_text('retain')
        self.run_cli('bash', self.install, '--uninstall', ok=False)
        self.assertEqual((self.root / 'current/unmanaged').read_text(), 'retain')
        self.assertEqual(self.run_cli(self.cmd), 'v1')
        (self.root / 'current/unmanaged').unlink()
        (self.root / 'current/larpcode-community').write_text('local edit')
        self.run_cli('bash', self.install, ok=False)
        self.assertEqual((self.root / 'current/larpcode-community').read_text(), 'local edit')


if __name__ == '__main__':
    unittest.main()
