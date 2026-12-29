"""LARPCODE_TEST_BINARY=/path/to/echo python3 -IB community/android/test/test_api.py -v

Real Echo protocol in a disposable Linux network namespace. No model or tunnel.
"""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve()


class AndroidApi(unittest.TestCase):
    def test_native_api(self):
        binary = os.getenv("LARPCODE_TEST_BINARY")
        if not binary:
            self.skipTest("Set LARPCODE_TEST_BINARY to the full Linux release binary")
        with tempfile.TemporaryDirectory() as lab:
            for name in ("home", "run", "work"):
                (Path(lab) / name).mkdir(mode=0o700)
            command = [
                "bwrap", "--unshare-all", "--unshare-net", "--die-with-parent", "--new-session",
                "--cap-drop", "ALL", "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                "--bind", lab, "/lab", "--ro-bind", str(Path(binary).resolve(strict=True)), "/lab/larpcode-community",
                "--ro-bind", str(HERE.parents[2] / "test_phone.py"), "/lab/check.py",
                "--ro-bind", str(HERE), "/lab/test_api.py", "--chdir", "/lab/work",
                "--clearenv", "--setenv", "HOME", "/lab/home", "--setenv", "XDG_RUNTIME_DIR", "/lab/run",
                "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8",
                "--setenv", "TERM", "xterm-256color", "--setenv", "USER", "test",
                "--setenv", "OPENCODE_DISABLE_MODELS_FETCH", "true", "--setenv", "OPENCODE_DISABLE_FILEWATCHER", "true",
                "--", "/usr/bin/python3", "-IB", "/lab/test_api.py", "--fixture", os.readlink("/proc/self/ns/net"),
            ]
            result = subprocess.run(command, timeout=45, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr[-1200:])


if __name__ == "__main__" and sys.argv[1:2] == ["--fixture"]:
    assert HERE == Path("/lab/test_api.py")
    sys.path.insert(0, "/lab")
    from check import PhoneRelease

    class Native(PhoneRelease):
        def browser(self, link):
            headers = {"Accept": "application/json", "Content-Type": "application/json"}
            self.assertEqual(len(link.rsplit("/", 1)[1]), 22)
            _, body = self.request(link, headers=headers)
            token = json.loads(body)["token"]
            self.assertTrue(len(token.split(".")[-1]) == 43)
            self.request(link, 401, headers=headers)
            headers["Authorization"] = "Basic " + base64.b64encode(("opencode:" + token).encode()).decode()

            def api(path, data=None):
                _, raw = self.request(path, method="POST" if data is not None else "GET", data=data, headers=headers)
                return json.loads(raw)

            chat = api("/api/session", {"location": {"directory": "/lab/work"}, "title": "Test",
                                        "permissions": [{"action": "test", "resource": "*", "effect": "ask"}]})["data"]
            base = "/api/session/" + chat["id"]
            self.assertEqual(api("/api/session?parentID=null&archived=false&order=desc&limit=50")["data"][0]["id"], chat["id"])
            self.assertNotIn(chat["id"], api("/api/session/active")["data"])
            self.assertFalse(api(base + "/interrupt", {})["interrupted"])
            headers["X-OpenCode-Capabilities"] = "experimental-media-uri"
            self.assertEqual(api(base + "/message?order=desc&limit=40")["data"], [])
            history = [
                {"id": "msg_mockone", "type": "user", "time": {"created": 3000}, "text": "Example"},
                {"id": "msg_mocktwo", "type": "assistant", "time": {"created": 3050, "completed": 3100},
                 "agent": "build", "model": {"providerID": "test", "id": "offline"},
                 "tokens": {"input": 20, "output": 4, "reasoning": 1, "cache": {"read": 3, "write": 2}},
                 "content": [{"type": "text", "text": "Example reply"},
                             {"type": "tool", "id": "fake", "name": "read", "time": {"created": 3070},
                              "state": {"status": "running", "input": {"path": "synthetic"}, "metadata": {}}}]},
            ]
            api("/api/experimental/session/" + chat["id"] + "/import", {"messages": history})
            page = api(base + "/message?order=desc&limit=40")["data"]
            self.assertEqual([m["type"] for m in page], ["assistant", "user"])
            from urllib.parse import quote
            newest = api(base + "/message?order=desc&limit=1")
            token = quote(newest["cursor"]["next"], safe="")
            older = api(base + "/message?cursor=" + token + "&limit=1")
            self.assertEqual([m["id"] for m in newest["data"] + older["data"]], [m["id"] for m in page])
            if older["cursor"].get("next"):
                end = quote(older["cursor"]["next"], safe="")
                self.assertEqual(api(base + "/message?cursor=" + end + "&limit=1")["data"], [])
            self.assertEqual(page[0]["content"][0]["text"], "Example reply")
            self.assertEqual(page[1]["text"], "Example")
            self.assertEqual(page[0]["content"][1]["state"]["status"], "running")
            self.assertEqual(page[0]["tokens"]["input"], 20)
            # Imported history carries usage but does not bill the session for a new generation.
            self.assertEqual(page[0]["tokens"]["cache"]["read"], 3)
            self.assertEqual(api(base)["data"]["tokens"]["cache"]["read"], 0)
            saved = {"model": {"providerID": "ollama", "id": "synthetic:1b"},
                     "agent": "build", "location": {"directory": "/lab/work"}}
            template = api("/api/session", saved)["data"]
            route = "/api/session/" + template["id"]
            for model in ({"providerID":"ollama-side","id":"synthetic:2b"}, saved["model"]):
                self.request(route + "/model", 204, method="POST", data={"model":model}, headers=headers)
                self.assertEqual(api(route)["data"]["model"]["id"], model["id"])
                self.assertEqual(api(route)["data"]["model"]["providerID"], model["providerID"])
            current = api(route)["data"]
            created = api("/api/session", {key: current[key] for key in saved})["data"]
            self.assertNotEqual(created["id"], template["id"])
            self.assertEqual({key: created[key] for key in saved}, {key: current[key] for key in saved})
            self.assertNotIn("permissions", created)
            # A single server-side state change must be visible to both chat lists.
            for archived in (True, False):
                self.request(base, 204, headers=headers, method="PATCH", data={"archived": archived})
                for flag in ("true", "false"):
                    rows = api("/api/session?parentID=null&archived=" + flag + "&order=desc&limit=50")["data"]
                    self.assertEqual(chat["id"] in {row["id"] for row in rows}, archived == (flag == "true"))
                self.assertEqual(api(base + "/message?order=desc&limit=2")["data"][1]["text"], "Example")
                self.assertEqual(bool(api(base)["data"]["time"].get("archived")), archived)
            # Park this synthetic input. Never start a model.
            draft = {"id": "msg_2194cba2-148f-4658-b68e-8e118289820d", "text": "Hello", "metadata": {"echoOrigin": "android"}, "resume": False}
            self.assertEqual(api(base + "/prompt", draft)["data"]["payload"]["text"], "Hello")
            self.assertEqual(api(base + "/inbox")["data"][0]["id"], draft["id"])
            self.assertEqual(api(base + "/inbox")["data"][0]["payload"]["metadata"], draft["metadata"])
            # A nested worker's permission belongs only to that session. No real model or files.
            children = [api("/api/session", {"parentID": chat["id"], "title": "Child " + str(i)})["data"]
                        for i in range(4)]
            first = api("/api/session?parentID=" + chat["id"] + "&archived=false&order=desc&limit=3")
            self.assertEqual(len(first["data"]), 3)
            cursor = quote(first["cursor"]["next"], safe="")
            last = api("/api/session?cursor=" + cursor + "&limit=3")
            self.assertEqual(len(last["data"]), 1)
            self.assertEqual({x["id"] for x in first["data"] + last["data"]}, {x["id"] for x in children})
            child = last["data"][0]
            self.assertEqual(child["parentID"], chat["id"])
            self.assertEqual(child["projectID"], chat["projectID"])
            self.assertEqual(child["location"]["directory"], chat["location"]["directory"])
            child_path = "/api/session/" + child["id"] + "/permission"
            child_pending = api(child_path, {"action": "test", "resources": ["dummy"]})["data"]
            self.assertEqual(child_pending["effect"], "ask")
            self.assertEqual(api(base + "/permission")["data"], [])
            child_request = api(child_path)["data"][0]
            self.assertEqual(child_request["sessionID"], child["id"])
            exact = child_path + "/" + child_request["id"]
            self.assertEqual(api(exact)["data"], child_request)
            self.request(exact + "/reply", 204, method="POST", headers=headers, data={"decision": "once"})
            self.assertEqual(api(child_path)["data"], [])
            perm = base + "/permission"
            for reply in ("once", "reject", "always"):
                # The permission API only evaluates a rule. It does not execute resources.
                request = {"action": "test", "resources": ["synthetic"], "metadata": {"note": "Example"}}
                if reply == "always":
                    request["save"] = ["synthetic*"]
                submitted = api(perm, request)["data"]
                self.assertEqual(submitted["effect"], "ask")
                row = api(perm)["data"][0]
                self.assertEqual(row["id"], submitted["id"])
                self.assertEqual(row["sessionID"], chat["id"])
                path = perm + "/" + row["id"]
                self.assertEqual(json.dumps(api(path)["data"]), json.dumps(row))
                self.request(path + "/reply", 204, method="POST", headers=headers, data={"decision": reply})
                self.request(path, 404, headers=headers)
                self.request(path + "/reply", 404, method="POST", headers=headers, data={"decision": reply})
            self.assertNotIn(chat["id"], api("/api/session/active")["data"])
            self.assertEqual(api(perm, {"action":"test","resources":["synthetic2"]})["data"]["effect"], "allow")
            self.assertEqual(api(perm, {"action":"test","resources":["different"]})["data"]["effect"], "ask")

    Native().fixture("browser", sys.argv[2])
elif __name__ == "__main__":
    unittest.main()
