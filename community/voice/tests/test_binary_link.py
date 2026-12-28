"""Linux integration: LARPCODE_TEST_BINARY=/path/to/cli python3 -IB tests/test_binary_link.py.

Requires Bubblewrap, psutil, and a trusted build of this fork. Never uses live profiles.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BINARY = os.getenv("LARPCODE_TEST_BINARY")
NAMES = ("sample:latest", "extra:latest")


class Metadata(BaseHTTPRequestHandler):
    """The only inference endpoint in the namespace serves discovery metadata only."""
    def log_message(self, *args):
        pass

    def respond(self):
        if self.command == "POST":
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path == "/api/tags":
            details = dict(format="gguf", family="sample", parameter_size="1B", quantization_level="Q4_0")
            reply = dict(models=[dict(model=n, name=n, size=4096, modified_at="2026-01-01T00:00:00Z",
                                      digest=str(i)*64, details=details) for i,n in enumerate(NAMES)])
        elif self.path == "/api/show":
            reply = dict(capabilities=["completion","tools"], model_info={"sample.context_length":8192})
        else:
            self.server.unexpected = True
            self.send_error(404)
            return
        body = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = respond


class BinaryLink(unittest.TestCase):
    @unittest.skipUnless(BINARY, "Set LARPCODE_TEST_BINARY to a compiled Linux CLI to run this integration")
    def test_isolated_link_and_switch(self):
        bwrap = shutil.which("bwrap")
        self.assertIsNotNone(bwrap, "The integration requires Bubblewrap. No unsandboxed fallback.")
        src = Path(__file__).resolve().parents[1] / "src"
        with tempfile.TemporaryDirectory() as lab:
            root = Path(lab)
            for folder in ("run", "home", "work", "src"):
                (root / folder).mkdir(mode=0o700)
            for name in ("configuration", "standby", "link_chat", "larp_link"):
                shutil.copy(src / (name + ".py"), root / "src")
            shutil.copy(__file__, root / "check.py")
            shutil.copy(BINARY, root / "larpcode-community")
            argv = [
                bwrap, "--unshare-net", "--unshare-pid", "--die-with-parent",
                "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                "--ro-bind", "/etc", "/etc", "--dev", "/dev", "--proc", "/proc",
                "--tmpfs", "/tmp", "--bind", lab, "/lab", "--chdir", "/lab", "--clearenv",
                "--setenv", "HOME", "/lab/home", "--setenv", "XDG_RUNTIME_DIR", "/lab/run",
                "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8",
                "--setenv", "TERM", "xterm-256color", "--setenv", "USER", "test",
                "--", "/usr/bin/python3", "-IB", "/lab/check.py", "--fixture", os.readlink("/proc/self/ns/net"),
            ]
            subprocess.run(argv, check=True, timeout=45)

    def fixture(self):
        # Reject direct invocations before binding any socket or starting a process.
        self.assertEqual(Path(__file__).resolve(), Path("/lab/check.py"))
        self.assertEqual(Path.home(), Path("/lab/home"))
        self.assertNotEqual(os.readlink("/proc/self/ns/net"), sys.argv[2])
        with ThreadingHTTPServer(("127.0.0.1",11434), Metadata) as server:
            server.unexpected = False
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                self.exercise()
                self.assertFalse(server.unexpected)
            finally:
                server.shutdown()

    def exercise(self):
        cli = "/lab/larpcode-community"
        settings = dict(workspace="/lab/work", larpcode_binary=cli, local_provider="ollama",
                        local_model=NAMES[0], service_config="~/.config/larpcode-community/service-community.json")
        Path("/lab/src/settings.json").write_text(json.dumps(settings))
        sys.path.insert(0,"/lab/src")
        import larp_link as link
        os.chdir(settings["workspace"])
        subprocess.run([cli,"api","session.active"],check=True,capture_output=True,timeout=8)
        api = link.API(3)
        directory = "?location%5Bdirectory%5D=%2Flab%2Fwork"
        for _ in range(30):
            models = api.req("model"+directory)
            registered = {m["id"] for m in models if m["providerID"]=="ollama" and m["capabilities"]["tools"]}
            if set(NAMES) <= registered:
                break
            time.sleep(.15)
        else:
            self.fail("The synthetic local models did not register.")
        target = link.home_chat()
        self.assertEqual(target.mode,3)
        self.assertFalse(target.busy())
        self.assertEqual(target.pending(),[])
        for provider,name,mode in (("ollama", NAMES[1], 3), ("synthetic-external", "external:latest", 0)):
            ref = dict(providerID=provider,id=name)
            api.req(target.path+"/model",dict(model=ref))
            with self.assertRaises(link.Problem):
                target.verify()
            proc = subprocess.run([sys.executable,"-IB","/lab/src/link_chat.py",target.sid],
                                  timeout=8,capture_output=True,check=True)
            self.assertEqual(proc.stdout.strip(), b"local" if mode==3 else b"external provider")
            previous = target
            target = link.Target()
            self.assertEqual(target.sid,previous.sid)
            self.assertEqual(target.mode,mode)
            # The CLI resolves an omitted model variant to its own default.
            self.assertEqual({key:target.record["model"][key] for key in ref},ref)
            self.assertNotEqual(target.record["link"],previous.record["link"])
        # F9 must recover a dedicated local destination without editing or
        # adopting the old session, even if that chat now uses a cloud model.
        home = link.home_chat()
        self.assertEqual(home.mode,3)
        self.assertEqual(home.record["model"]["id"],NAMES[0])
        self.assertEqual(link.Target().record,home.record)
        self.assertNotEqual(home.sid,target.sid)
        self.assertEqual(target.verify()["model"]["providerID"],"synthetic-external")
        again = link.home_chat()
        self.assertEqual(again.sid,home.sid)
        self.assertNotEqual(again.record["link"],home.record["link"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fixture"]:
        BinaryLink().fixture()
    else:
        unittest.main()
