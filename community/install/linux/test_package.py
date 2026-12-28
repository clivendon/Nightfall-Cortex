"""Cross-platform archive checks using tiny inert executable fixtures."""
import hashlib
import importlib.util
from pathlib import Path
import tarfile
import tempfile
import unittest
import zipfile


spec = importlib.util.spec_from_file_location('release', Path(__file__).resolve().parents[2] / 'package.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class Archives(unittest.TestCase):
    def test_platform_payloads(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            linux, windows, out = work / 'linux', work / 'windows', work / 'release'
            linux.write_bytes(b'linux fixture')
            windows.write_bytes(b'windows fixture')
            release.package(linux, windows, out)
            with zipfile.ZipFile(out / release.WINDOWS) as archive:
                win = {name: archive.read(name) for name in archive.namelist()}
            with tarfile.open(out / release.LINUX) as archive:
                unix = {item.name: archive.extractfile(item).read() for item in archive}
        for files in (win, unix):
            sums = {line[66:]: line[:64] for line in files['SHA256SUMS.txt'].decode().splitlines()}
            self.assertEqual(sums, {name: hashlib.sha256(data).hexdigest()
                                     for name, data in files.items() if name.startswith('app/')})
        self.assertIn('app/sable-relay.ico', win)
        self.assertIn('app/sable-tray.ps1', win)
        self.assertIn(b'\r\n', win['app/sable-tray.ps1'])
        self.assertIn(b'sable-tray.ps1', win['setup.ps1'])
        self.assertFalse(any(name.startswith(('app/community/projects/', 'app/community/install/linux/'))
                             for name in win))
        self.assertNotIn('app/sable-tray.ps1', unix)
        self.assertIn('app/sable-relay.png', unix)
        self.assertIn('app/community/projects/project.py', unix)
        prefix = 'app/community/install/linux/tray/'
        self.assertEqual({name[len(prefix):] for name in unix if name.startswith(prefix)},
                         {'control.py', 'konsole.py', 'tray.py'})


if __name__ == '__main__':
    unittest.main()
