"""Offline checks for Nightfall's download links and installed Android clients."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
REPO = 'clivendon/Nightfall-Cortex'


class ReleaseLinks(unittest.TestCase):
    def test_desktop_and_android_downloads(self):
        readme = (ROOT / 'README.md').read_text()
        prefix = 'https://github.com/' + 'clivendon/Nightfall-Cortex' + '/releases/download/'
        links = re.findall(re.escape(prefix) + r'([^/"]+)/([^"]+)"', readme)
        assets = {name: tag for tag, name in links}
        windows = assets['Nightfall-Cortex-Windows-x64.zip']
        self.assertEqual(windows, assets['Nightfall-Cortex-Linux-x64.tar.gz'])
        self.assertRegex(windows, r'^nightfall-v\d+\.\d+\.\d+$')
        self.assertRegex(assets['Nightfall-Cortex.apk'], r'^sable-android-v\d+\.\d+\.\d+$')

    def test_installed_client_contract(self):
        android = ROOT / 'community/android'
        java = (android / 'src/app/larpcode/echo/Updates.java').read_text()
        self.assertIn('REPO="'+REPO+'"', java)
        self.assertIn('TAG="sable-android-v"', java)
        self.assertIn('"Sable-Relay.apk"', java)
        self.assertIn('package="app.larpcode.echo"', (android / 'AndroidManifest.xml').read_text())


if __name__ == '__main__':
    unittest.main()
