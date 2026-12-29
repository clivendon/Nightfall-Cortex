"""Linux release check. Run LARPCODE_TEST_BINARY=/path/to/larpcode-community python3 -IB community/test_phone.py -v.

Requires Bubblewrap and a trusted build with embedded web assets. All HTTP requests
use the isolated loopback interface. No phone, account, model or tunnel is needed.
"""
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit

BINARY = os.getenv("LARPCODE_TEST_BINARY")
CLI = "/lab/larpcode-community"


class PhoneRelease(unittest.TestCase):
    def isolated(self, check):
        if not BINARY:
            self.skipTest("Set LARPCODE_TEST_BINARY to the full Linux release binary")
        bwrap = shutil.which("bwrap")
        self.assertIsNotNone(bwrap, "Bubblewrap is required. No unsandboxed fallback.")
        with tempfile.TemporaryDirectory() as lab:
            for name in ("home", "work", "run"):
                (Path(lab) / name).mkdir(mode=0o700)
            argv = [
                bwrap, "--unshare-all", "--unshare-net", "--die-with-parent", "--new-session",
                "--cap-drop", "ALL", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                "--bind", lab, "/lab", "--ro-bind", str(Path(BINARY).resolve(strict=True)), CLI,
                "--ro-bind", str(Path(__file__).resolve()), "/lab/check.py", "--chdir", "/lab/work",
                "--clearenv", "--setenv", "HOME", "/lab/home", "--setenv", "XDG_RUNTIME_DIR", "/lab/run",
                "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8",
                "--setenv", "TERM", "xterm-256color", "--setenv", "USER", "test",
                "--setenv", "OPENCODE_DISABLE_MODELS_FETCH", "true",
                "--setenv", "OPENCODE_DISABLE_FILEWATCHER", "true",
                "--", "/usr/bin/python3", "-IB", "/lab/check.py", "--fixture", check,
                os.readlink("/proc/self/ns/net"),
            ]
            result = subprocess.run(argv, timeout=45, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr.strip()[-1500:])

    def test_browser(self):
        self.isolated("browser")

    def test_assets(self):
        self.isolated("assets")

    def cli(self, *args):
        # Never echo one-time links, cookies or the generated service credential.
        result = subprocess.run([CLI, *args], timeout=12, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, f"Nightfall Relay {args[0]} failed in the disposable profile")
        return result.stdout.strip()

    def fixture(self, check, parent_net):
        self.assertEqual(Path(__file__).resolve(), Path("/lab/check.py"))
        self.assertEqual(Path.home(), Path("/lab/home"))
        self.assertEqual(Path.cwd(), Path("/lab/work"))
        self.assertNotEqual(os.readlink("/proc/self/ns/net"), parent_net)
        output = self.cli("pair")
        origin = urlsplit(self.cli("service", "status"))
        self.assertEqual((origin.scheme, origin.hostname), ("http", "127.0.0.1"))
        self.assertIsNotNone(origin.port)
        self.port = origin.port
        if check == "assets":
            self.assets()
            return
        self.assertEqual(check, "browser")
        match = re.search(rf"http://(?:127\.0\.0\.1|localhost):{self.port}(/auth/connect/[A-Za-z0-9_-]+)", output)
        self.assertIsNotNone(match, "Missing local one-time link in pair output")
        self.browser(match[1])

    def request(self, path, status=200, *, method="GET", headers=None, data=None):
        self.assertTrue(path.startswith("/") and not path.startswith("//"))
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        try:
            conn.request(method, path, None if data is None else json.dumps(data), headers or {})
            response = conn.getresponse()
            label = "/auth/connect" if path.startswith("/auth/") else path
            self.assertEqual(response.status, status, f"Unexpected status for {method} {label}")
            return response.headers, response.read()
        finally:
            conn.close()

    def browser(self, link):
        self.request("/api/info", 401)
        self.request("/api/pair", 401, method="POST")
        draft = {"location": {"directory": "/lab/work"}, "title": "Created on desktop"}
        session = json.loads(self.cli("api", "POST", "/api/session", "--data", json.dumps(draft)))["data"]
        path = "/api/session/" + session["id"]
        self.request(path, 401)
        navigation = {"Accept": "text/html", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "none"}
        headers, _ = self.request(link, 302, headers=navigation)
        self.assertEqual(headers.get("Location"), "/")
        cookie = headers.get("Set-Cookie", "")
        self.assertTrue("httponly" in cookie.lower() and cookie.startswith("opencode_session"))
        self.request(link, 401, headers=navigation)
        phone = {"Cookie": cookie.split(";", 1)[0], "Content-Type": "application/json",
                 "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors",
                 "Origin": f"http://127.0.0.1:{self.port}"}
        _, info = self.request("/api/info", headers=phone)
        self.assertGreater(json.loads(info)["pid"], 0)
        _, body = self.request(path, headers=phone)
        chat = json.loads(body)["data"]
        self.assertEqual((chat["id"], chat["title"]), (session["id"], draft["title"]))
        rename = {"title": "Updated from phone"}
        self.request(path, 204, method="PATCH", headers=phone, data=rename)
        updated = json.loads(self.cli("api", "GET", path))["data"]
        self.assertEqual((updated["id"], updated["title"]), (session["id"], rename["title"]))

    def assets(self):
        headers, html = self.request("/")
        self.assertEqual(headers.get_content_type(), "text/html")
        self.assertTrue(b'href="/site.webmanifest"' in html, "Missing web app manifest link")
        self.assertTrue(b'id="root"' in html, "Missing application mount point")
        headers, body = self.request("/site.webmanifest")
        self.assertIn(headers.get_content_type(), {"application/manifest+json", "application/json"})
        manifest = json.loads(body)
        self.assertEqual(manifest["name"], "Nightfall Relay")
        self.assertEqual(manifest["short_name"], "Nightfall Relay")
        self.assertEqual(manifest["display"], "standalone")
        for key in ("id", "scope", "start_url"):
            self.assertEqual(manifest[key], "/")
        sizes = set()
        for icon in manifest["icons"]:
            headers, png = self.request(icon["src"])
            self.assertEqual(headers.get_content_type(), "image/png")
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", png[16:24])
            self.assertEqual(icon["sizes"], f"{width}x{height}")
            if width == height and "any" in icon.get("purpose", "any").split():
                sizes.add(width)
        self.assertTrue({192, 512} <= sizes)
        headers, worker = self.request("/sw.js")
        self.assertIn("javascript", headers.get_content_type())
        self.assertTrue(b"index.html" in worker, "Missing service worker shell")
        self.assertTrue(b"api|auth" in worker, "Pairing and API routes must bypass the offline shell")
        entry = re.search(rb'<script[^>]+type="module"[^>]+src="(/_assets/[^"]+\.js)"', html)
        self.assertIsNotNone(entry, "Missing production entry point")
        headers, script = self.request(entry[1].decode())
        self.assertIn("javascript", headers.get_content_type())
        self.assertTrue(b"/sw.js" in script, "Missing service worker registration in the entry bundle")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fixture"]:
        try:
            PhoneRelease().fixture(*sys.argv[2:])
        except AssertionError as error:
            sys.exit(str(error))
    else:
        unittest.main()
