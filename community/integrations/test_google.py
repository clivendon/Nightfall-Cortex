"""Fixture-only checks. No network, authentication, or real profile access."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("google_helper", Path(__file__).with_name("google.py"))
google = importlib.util.module_from_spec(spec)
spec.loader.exec_module(google)


class TestGoogle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        config = self.base / "test profiles"
        env = patch.dict(os.environ, {"HOME": str(self.base), "USERPROFILE": str(self.base),
                                      "XDG_CONFIG_HOME": str(config)}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.folder = config / "larpcode-community"
        self.target = self.folder / google.CONFIG
        self.input = self.base / "private filename.json"
        self.web = dict(client_id="123-fixture.apps.googleusercontent.com",
                        client_secret="fixture-" + "a" * 24, redirect_uris=[google.CALLBACK])
        self.input.write_text(json.dumps({"web": self.web}))
        self.input.chmod(0o600)

    def call(self, *argv, success=True):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf), \
                patch.object(google.getpass, "getpass", return_value=f'"{self.input}"'):
            status = google.main(list(argv))
        self.assertEqual(status, 0 if success else 1, buf.getvalue())
        for text in (str(self.input), self.web["client_id"], self.web["client_secret"]):
            self.assertNotIn(text, buf.getvalue())
        return buf.getvalue()

    def seed(self, data):
        self.folder.mkdir(exist_ok=True, parents=True)
        self.target.write_text(json.dumps(data))

    def test_no_state_on_status_or_absent_remove(self):
        self.assertIn("not configured", self.call())
        self.call("remove", "drive")
        self.assertFalse(self.folder.parent.exists())

    def test_read_only_explicit_setup(self):
        self.call("setup", "gmail", "drive", "calendar")
        doc = json.loads(self.target.read_text())
        self.assertNotIn(self.web["client_secret"], self.target.read_text())
        for app in google.SCOPES:
            entry = doc["mcp"]["servers"][google.key(app)]
            self.assertIs(entry["disabled"], True)
            self.assertIs(entry["codemode"], False)
            self.assertEqual(entry["url"], "https://" + app + "mcp.googleapis.com/mcp/v1")
            oauth = entry["oauth"]
            self.assertEqual(oauth["redirect_uri"], "http://127.0.0.1:19876/mcp/oauth/callback")
            self.assertEqual(oauth["callback_port"], 19876)
            for scope in oauth["scope"].split():
                self.assertTrue(scope.endswith(".readonly"))
            self.assertEqual(oauth["client_id"], self.web["client_id"])
            key = self.folder / oauth["client_secret"][len("{file:"):-1]
            self.assertEqual(key.read_text(), self.web["client_secret"])
            if os.name != "nt":
                self.assertEqual(key.stat().st_mode & 0o777, 0o600)
                self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
            group = [r for r in doc["permissions"] if r["action"].startswith(google.key(app) + "_")]
            self.assertEqual(group[0], dict(action=google.key(app) + "_*", effect="deny", resource="*"))
            self.assertEqual(len(group), 5)
            for rule in group[1:]:
                self.assertRegex(rule["action"], r"_(?:list|get|search|download)_")
                self.assertEqual(rule["effect"], "ask")
        self.assertIn("disabled on startup", self.call("status", "drive"))

    def test_preserve_and_remove_one(self):
        initial = {"mcp": {"servers": {"other": {"type": "local", "command": ["test"]}}},
                   "permissions": [{"action": "shell", "effect": "deny", "resource": "*"}]}
        self.seed(initial)
        self.call("setup", "gmail")
        before = self.target.read_bytes()
        self.call("setup", "gmail")
        self.assertEqual(self.target.read_bytes(), before)
        self.call("setup", "calendar")
        self.call("remove", "gmail")
        self.assertIn("not configured", self.call("status", "gmail"))
        self.assertIn("disabled on startup", self.call("status", "calendar"))
        self.call("remove", "calendar")
        self.assertEqual(json.loads(self.target.read_text()), initial)
        self.assertEqual(list(self.folder.iterdir()), [self.target])

    def test_wrong_client_or_redirect(self):
        for obj in [{"installed": self.web}, {"web": {**self.web, "redirect_uris": []}},
                    {"web": {**self.web, "client_secret": "{env:VAR}"}},
                    {"web": {**self.web, "client_id": "example.invalid"}}]:
            self.input.write_text(json.dumps(obj))
            self.call("setup", "gmail", success=False)
            self.assertFalse(self.folder.exists())

    def test_bad_settings(self):
        self.folder.mkdir(parents=True)
        for bad in ("{", '{"mcp":{},"mcp":{}}', '{"permissions":"*"}', '{"mcp":{"servers":1}}',
                    '{"mcp":{"servers":{"google_read_drive":{}}}}',
                    '{"mcp":{"servers":{"google.read.drive":{}}}}',
                    '{"permission":{"google_read_*":"deny"}}',
                    '{"permission":"deny"}', '{"tools":{"google_*":false}}',
                    '{"mcp":{"google_read_drive":{"enabled":false}}}',
                    '{"mcp":{"personal":{"url":"https://drivemcp.googleapis.com/mcp/v1"}}}',
                    '{"permissions":[{"action":"*","resource":"*","effect":"deny"}]}'):
            self.target.write_text(bad)
            self.call("setup", "gmail", "drive", success=False)
            self.assertEqual(self.target.read_text(), bad)
            self.assertEqual(list(self.folder.iterdir()), [self.target])
        self.target.write_text("{}")
        self.target.with_suffix(".jsonc").write_text("{}")
        self.call("setup", "gmail", success=False)
        self.assertEqual(self.target.read_text(), "{}")

    def test_no_overwrite_or_remove_edited_entries(self):
        self.call("setup", "gmail")
        doc = json.loads(self.target.read_text())
        doc["mcp"]["servers"][google.key("gmail")]["disabled"] = False
        self.seed(doc)
        for action in ("setup", "remove", "status"):
            self.call(action, "gmail", success=False)
        self.assertEqual(json.loads(self.target.read_text()), doc)

    def test_later_permission_override(self):
        self.call("setup", "gmail")
        doc = json.loads(self.target.read_text())
        doc["permissions"].append(dict(action="*", resource="*", effect="allow"))
        self.seed(doc)
        self.call("status", "gmail", success=False)
        self.call("setup", "gmail", success=False)
        self.assertEqual(json.loads(self.target.read_text()), doc)

    def test_lock_and_client_replacement(self):
        self.call("setup", "gmail")
        original = self.target.read_bytes()
        self.input.write_text(json.dumps({"web": {**self.web, "client_secret": "fixture-" + "b" * 24}}))
        self.call("setup", "gmail", success=False)
        lock = self.folder / ".google-setup.lock"
        lock.mkdir()
        self.call("remove", "gmail", success=False)
        self.assertTrue(lock.exists())
        self.assertEqual(self.target.read_bytes(), original)

    def test_preserve_edited_key(self):
        self.call("setup", "gmail")
        key = next(self.folder.glob("*.key"))
        key.write_text("changed-by-user")
        self.call("remove", "gmail", success=False)
        self.assertEqual(key.read_text(), "changed-by-user")

    def test_no_root_override(self):
        for env in ({"OPENCODE_CONFIG_DIR": str(self.base)}, {"XDG_CONFIG_HOME": "here"}):
            with patch.dict(os.environ, env):
                self.call("setup", "gmail", success=False)
        self.assertFalse(self.folder.exists())

    @unittest.skipIf(os.name == "nt", "POSIX checks")
    def test_links_and_shared_paths(self):
        self.folder.mkdir(parents=True)
        self.target.symlink_to(self.input)
        self.call("setup", "gmail", success=False)
        self.target.unlink()
        os.link(self.input, self.target)
        self.call("setup", "gmail", success=False)
        self.target.unlink()
        self.folder.chmod(0o777)
        self.call("setup", "gmail", success=False)
        self.assertFalse(self.target.exists())

    def test_concurrent_change(self):
        self.seed({})
        write = google.write

        def race(path, *args):
            if path == self.target:
                self.target.write_text('{"latest":true}')
            write(path, *args)

        with patch.object(google, "write", side_effect=race):
            self.call("setup", "gmail", "calendar", success=False)
        self.assertEqual(list(self.folder.iterdir()), [self.target])
        self.assertEqual(self.target.read_text(), '{"latest":true}')


if __name__ == "__main__":
    unittest.main()
