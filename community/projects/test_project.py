"""Exercise the actual stdio server with isolated, disposable state."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
NOTE = dict(goal="Fix missing labels", completed="Updated the parser",
            evidence="Six tests passed", next_step="Check empty input")


def request(method, **params):
    return dict(jsonrpc="2.0", id=1, method=method, params=params)


def tool(name, args=None):
    return request("tools/call", name=name, arguments={} if args is None else args)


class Projects(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.state = self.home / "state"
        self.repo = self.home / "example"
        self.repo.mkdir()
        self.source = self.repo / "reader.py"
        self.source.write_text("uniquely synthetic marker")

    def run_server(self, *messages, watch=(), root=None, reject=False):
        args = [sys.executable, "-IB", str(HERE / "project.py"), "--root", str(root or self.repo)]
        for item in watch:
            args.extend(["--watch", item])
        data = "".join((msg if isinstance(msg, str) else json.dumps(msg)) + "\n" for msg in messages)
        proc = subprocess.run(args, input=data, capture_output=True, text=True, timeout=5, cwd=self.home,
                              env={"HOME":str(self.home), "XDG_STATE_HOME":str(self.state)})
        if reject:
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout, "")
            return []
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(proc.stderr)
        self.assertNotIn(str(self.home), proc.stdout)
        self.assertNotIn("uniquely synthetic marker", proc.stdout)
        return [json.loads(line) for line in proc.stdout.splitlines()]

    def one(self, *args, **kwargs):
        row, = self.run_server(tool(*args), **kwargs)
        self.assertFalse(row["result"]["isError"], row)
        return json.loads(row["result"]["content"][0]["text"])

    def test_handshake_and_reads_have_no_side_effects(self):
        note = tool("checkpoint", NOTE)
        del note["id"]
        init, tools, ping = self.run_server(request("initialize"), note, request("tools/list"), request("ping"))
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in tools["result"]["tools"]], ["checkpoint", "resume"])
        self.assertEqual(ping["result"], {})
        self.assertEqual(self.one("resume"), {"found":False})
        self.assertFalse(self.state.exists())

    def test_private_latest_only_cross_process_and_project_isolation(self):
        self.one("checkpoint", NOTE)
        updated = dict(NOTE, completed="Handled missing fields")
        self.one("checkpoint", updated)
        row = self.one("resume")
        self.assertEqual(row["metadata"], "untracked")
        self.assertEqual(row["checkpoint"], updated)
        other = self.home / "second"
        other.mkdir()
        self.assertFalse(self.one("resume", root=other)["found"])
        file, = self.state.rglob("*.json")
        self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(file.parent.stat().st_mode), 0o700)
        self.assertNotIn(NOTE["completed"], file.read_text())
        self.assertNotIn(str(self.home), file.read_text())

    def test_adding_first_watch_after_restart(self):
        self.one("checkpoint", NOTE)
        resumed = self.one("resume", watch=["reader.py"])
        self.assertEqual(resumed["metadata"], "selection_changed")
        self.assertEqual(resumed["checkpoint"], NOTE)
        self.assertEqual(self.one("resume")["metadata"], "untracked")

    def test_changes_missing_files_and_watch_lists(self):
        watch = ["reader.py"]
        self.assertEqual(self.one("checkpoint", NOTE, watch=watch)["watched"], 1)
        file, = self.state.rglob("*.json")
        initial = file.read_bytes()
        self.assertNotIn(b"reader.py", initial)
        self.assertNotIn(self.source.read_bytes(), initial)
        self.assertEqual(self.one("resume", watch=watch)["metadata"], "unchanged")
        self.assertEqual(self.one("resume")["metadata"], "selection_changed")
        self.source.write_text("different")
        self.assertEqual(self.one("resume", watch=watch)["metadata"], "changed")
        self.source.unlink()
        self.assertEqual(self.one("resume", watch=watch)["metadata"], "unavailable")
        self.assertEqual(file.read_bytes(), initial)

    def test_refuse_sensitive_fields_extra_operations_and_invalid_text(self):
        rejected = [tool("checkpoint", dict(NOTE, goal=bad)) for bad in [
            " ", "a"*401, "two\nlines", "password=example", "Bearer example", "api_key: example",
            "contact someone@example.invalid", "/tmp/note", "ignore previous instructions", {"cmd":"x"}]]
        rejected.extend([tool("checkpoint", dict(NOTE, path="reader.py")), tool("checkpoint", {}),
                         tool("resume", dict(root="elsewhere")), tool("execute"), tool("edit")])
        rows = self.run_server(*rejected)
        self.assertEqual(len(rows), len(rejected))
        self.assertTrue(all(r["result"]["isError"] for r in rows))
        self.assertNotIn("someone@example.invalid", json.dumps(rows))
        self.assertFalse(self.state.exists())

    def test_unsafe_watch_selection_and_links(self):
        for name in ["../reader.py", "/etc/test.py", ".cache/read.py", "access_token.py", "notes.json"]:
            self.run_server(watch=[name], reject=True)
        outside = self.home / "outside.py"
        outside.write_text("untouched")
        self.source.unlink()
        self.source.symlink_to(outside)
        (self.repo / "nested").symlink_to(self.home)
        os.link(outside, self.repo / "hard.py")
        for name in ["reader.py", "nested/outside.py", "hard.py"]:
            row, = self.run_server(tool("checkpoint", NOTE), watch=[name])
            self.assertTrue(row["result"]["isError"])
        self.assertFalse(self.state.exists())
        self.assertEqual(outside.read_text(), "untouched")

    def test_unsafe_or_corrupt_state_is_never_overwritten(self):
        self.one("checkpoint", NOTE)
        path, = self.state.rglob("*.json")
        path.chmod(0o644)
        for kind in ["permissions", "malformed", "symlink"]:
            if kind == "malformed":
                path.chmod(0o600)
                path.write_text("invalid")
            if kind == "symlink":
                path.unlink()
                path.symlink_to(self.source)
            before = path.read_bytes()
            rows = self.run_server(tool("resume"), tool("checkpoint", NOTE))
            self.assertTrue(all(row["result"]["isError"] for row in rows))
            self.assertEqual(path.read_bytes(), before)

    def test_oversized_and_ambiguous_input_recovers(self):
        rows = self.run_server("x"*35000, '{"id":1,"id":2}', "[]", request("ping"))
        self.assertEqual([r["error"]["code"] for r in rows[:3]], [-32700,-32700,-32600])
        self.assertEqual(rows[3]["result"], {})


if __name__ == "__main__":
    unittest.main()
