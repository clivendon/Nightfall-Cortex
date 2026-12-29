"""Opt-in compiled Linux handoff test with disposable local providers and no external network.

LARPCODE_TEST_BINARY=/path/to/larpcode-community python3 -IB community/test_handoff.py -v
"""
from base64 import b64encode
from contextlib import ExitStack
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit

BINARY = os.getenv("LARPCODE_TEST_BINARY")
CLI = "/lab/larpcode-community"
CONFIG = Path("/lab/home/.config/larpcode-community")
PROFILES = [{"name": "Main", "port": 11434}, {"name": "Side", "port": 11435}]
MODELS = [{"providerID": "ollama", "id": "main:latest"}, {"providerID": "ollama-side", "id": "side:latest"}]
WORK = "/lab/work"


class Ollama(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        s = self.server
        if s.tag is None:
            s.unexpected.append("cloud request")
            self.send_error(403)
            return
        mime = "application/json"
        if self.path == "/api/tags":
            details = dict(format="gguf", family="fixture", parameter_size="1B", quantization_level="Q4_0")
            item = dict(name=s.tag, model=s.tag, modified_at="2026-01-01T00:00:00Z", size=4096,
                        digest="a" * 64, details=details)
            data = json.dumps({"models": [item] if s.available else []}).encode()
        elif self.path == "/api/show":
            data = json.dumps(dict(capabilities=["completion", "tools"],
                                   model_info={"fixture.context_length": 32768})).encode()
        elif self.path == "/v1/chat/completions":
            request = json.loads(body)
            s.calls.append(request)
            if not s.available or request.get("model") != s.tag or request.get("stream") is not True:
                s.unexpected.append("wrong local model or request type")
                self.send_error(400)
                return
            mime = "text/event-stream"
            event = dict(id="fixture-" + s.tag, object="chat.completion.chunk", created=1, model=s.tag,
                         choices=[dict(index=0, delta=dict(role="assistant", content=s.answer), finish_reason="stop")])
            data = ("data: " + json.dumps(event) + "\n\ndata: [DONE]\n\n").encode()
        else:
            s.unexpected.append("unexpected local path")
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_CONNECT = respond


def serve(stack, port, tag=None):
    server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), Ollama))
    server.tag = tag
    server.answer = "response-" + secrets.token_hex(6)
    server.available = True
    server.calls = []
    server.unexpected = []
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    stack.callback(server.shutdown)
    return server


class Handoff(unittest.TestCase):
    @unittest.skipUnless(BINARY, "Set LARPCODE_TEST_BINARY to a compiled Nightfall Relay CLI")
    def test_switch_and_outage(self):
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
                "--ro-bind", str(Path(__file__).resolve()), "/lab/check.py", "--chdir", WORK,
                "--clearenv", "--setenv", "HOME", "/lab/home", "--setenv", "XDG_RUNTIME_DIR", "/lab/run",
                "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8",
                "--setenv", "TERM", "xterm-256color", "--setenv", "USER", "test",
                "--setenv", "OPENCODE_DISABLE_MODELS_FETCH", "true",
                "--setenv", "OPENCODE_DISABLE_FILEWATCHER", "true",
                "--", "/usr/bin/python3", "-IB", "/lab/check.py", "--fixture", os.readlink("/proc/self/ns/net"),
            ]
            result = subprocess.run(argv, timeout=50, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr.strip()[-1500:])

    def fixture(self, parent_net):
        self.assertEqual(Path(__file__).resolve(), Path("/lab/check.py"))
        self.assertEqual(Path.home(), Path("/lab/home"))
        self.assertEqual(Path.cwd(), Path(WORK))
        self.assertNotEqual(os.readlink("/proc/self/ns/net"), parent_net)
        with ExitStack() as stack:
            main, side = (serve(stack, p["port"], model["id"]) for p, model in zip(PROFILES, MODELS))
            trap = serve(stack, 11436)
            CONFIG.mkdir(parents=True)
            (CONFIG / "local-engines.json").write_text(json.dumps(PROFILES))
            provider = {"package": "@opencode/ai/providers/openai-compatible", "name": "Synthetic cloud",
                        "settings": {"provider": "fixture-cloud", "baseURL": "http://127.0.0.1:11436/v1",
                                     "apiKey": "sample"},
                        "models": {"trap": {"name": "Trap", "capabilities": {"tools": True}}}}
            (CONFIG / "opencode.json").write_text(json.dumps({"providers": {"fixture-cloud": provider}}))
            self.cli("api", "session.active")
            origin = urlsplit(self.cli("service", "status"))
            self.assertEqual((origin.hostname, origin.scheme), ("127.0.0.1", "http"))
            self.port = origin.port
            password = json.loads((CONFIG / "service-community.json").read_text())["password"]
            self.headers = {"Authorization": "Basic " + b64encode(("opencode:" + password).encode()).decode(),
                            "Content-Type": "application/json"}
            self.exercise(main, side)
            self.assertFalse(trap.unexpected, "Unexpected request to the simulated cloud")
            self.assertFalse(main.unexpected or side.unexpected, "Unexpected local request")

    def cli(self, *args):
        proc = subprocess.run([CLI, *args], capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, "CLI failed inside isolated fixture")
        return proc.stdout.strip()

    def api(self, path, body=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=9)
        try:
            conn.request("GET" if body is None else "POST", "/api/" + path,
                         None if body is None else json.dumps(body), self.headers)
            r = conn.getresponse()
            raw = r.read()
            self.assertIn(r.status, (200, 201, 202, 204), f"API failed for {path}")
            return json.loads(raw)["data"] if raw else None
        finally:
            conn.close()

    def wait(self, condition, reason, timeout=9):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(.12)
        self.fail(reason)

    def models(self):
        return {(m["providerID"], m["id"]) for m in self.api("model?location%5Bdirectory%5D=%2Flab%2Fwork")}

    def exercise(self, main, side):
        expected = {(m["providerID"], m["id"]) for m in MODELS} | {("fixture-cloud", "trap")}
        self.wait(lambda: expected <= self.models(), "Missing synthetic local providers or cloud canary")
        session = self.api("session", dict(location=dict(directory=WORK), title="Handoff check",
                                           agent="build", model=MODELS[0]))
        path = "session/" + session["id"]
        token = "task-" + secrets.token_hex(10)
        for i, (backend, text) in enumerate([(main, token), (side, "Continue the previous task.")]):
            if i:
                self.api(path + "/model", {"model": MODELS[i]})
            admitted = self.api(path + "/prompt", {"text": text})
            self.assertEqual(admitted["sessionID"], session["id"])
            self.wait(lambda: backend.calls, "No completion on selected local endpoint")
            self.api("experimental/" + path + "/wait", {})
            recent = self.api(path + "/message?order=desc&limit=10")
            last = next(m for m in recent if m["type"] == "assistant")
            self.assertEqual(last["model"]["providerID"], MODELS[i]["providerID"])
            self.assertIn(backend.answer, [c.get("text") for c in last["content"]])
        self.assertEqual((len(main.calls), len(side.calls)), (1, 1))
        history = side.calls[0]["messages"]
        self.assertTrue(any(m["role"] == "user" and token in str(m["content"]) for m in history))
        self.assertTrue(any(m["role"] == "assistant" and main.answer in str(m["content"]) for m in history))
        side.available = False
        self.wait(lambda: ("ollama-side", MODELS[1]["id"]) not in self.models(), "Model removal was not detected")
        side.shutdown()
        side.server_close()
        offline = self.api(path + "/prompt", {"text": "Offline test only."})
        self.assertEqual(offline["sessionID"], session["id"])
        self.api("experimental/" + path + "/wait", {})
        recent = self.api(path + "/message?order=desc&limit=6")
        self.assertEqual(recent[0]["type"], "idle")
        self.assertTrue(recent[0].get("error"), "Expected a local model unavailable error")
        self.assertEqual(recent[1]["id"], offline["id"], "A completion was returned after the outage")
        current = self.api(path)
        self.assertEqual(current["model"]["providerID"], "ollama-side")
        self.assertEqual(current["model"]["id"], MODELS[1]["id"])
        self.assertEqual((len(main.calls), len(side.calls)), (1, 1), "Re-routed after local outage")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fixture"]:
        Handoff().fixture(sys.argv[2])
    else:
        unittest.main()
