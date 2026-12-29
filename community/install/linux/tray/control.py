"""Passive, local-only status and guarded Nightfall Cortex service controls on Linux."""
import base64
import http.client
import json
import os
import re
import stat
import subprocess as sp
import time
from pathlib import Path

import psutil
from konsole import terminal_path

HOME = Path.home()
CURRENT = HOME / ".local/opt/larpcode-community/current"
BINARY = CURRENT / "larpcode-community"
CLI = HOME / ".local/bin/larpcode-community"
STATE = Path(os.getenv("XDG_STATE_HOME") or HOME / ".local/state") / "larpcode-community/service-community.json"
LOOPBACK = "127.0.0.1"
BUSY = "A task, approval or question is still open. Finish it in Nightfall first."


class Notice(Exception):
    """Safe, fixed text to display in the desktop UI."""


def require(condition):
    if not condition:
        raise ValueError("Could not verify the local service")


def read_state():
    fd = os.open(STATE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
                and not st.st_mode & 0o077 and st.st_size <= 65536)
        return json.loads(stream.read(65537))


def terminals():
    target = BINARY.resolve(strict=True)
    found = []
    for p in psutil.process_iter(["name"]):
        if not (p.info["name"] or "").startswith("larpcode-comm"):
            continue
        try:
            if (p.uids().real == p.uids().effective == os.getuid()
                    and Path(p.exe()).resolve() == target and terminal_path(p)):
                found.append(p.pid)
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            pass
    return found


class Local:
    def __init__(self, row):
        require(type(row["pid"]) is int and row["pid"] > 1)
        self.process = psutil.Process(row["pid"])
        url = re.fullmatch(r"http://127\.0\.0\.1:([1-9]\d{0,4})/?", row["url"])
        require(url and 1024 <= int(url[1]) <= 65535)
        self.port = int(url[1])
        self.identity = (row["pid"], row["url"], row["id"])
        self.verify()

    def verify(self):
        row = read_state()
        p = self.process
        require((row["pid"], row["url"], row["id"]) == self.identity and p.is_running()
                and p.uids().real == p.uids().effective == os.getuid()
                and Path(row["executable"]).resolve(strict=True) == Path(p.exe()).resolve(strict=True)
                == BINARY.resolve(strict=True))
        connections = getattr(p, "net_connections", None) or p.connections
        require(any(s.status == "LISTEN" and s.laddr == (LOOPBACK, self.port)
                    for s in connections("tcp4")))
        key = row["password"]
        require(isinstance(key, str) and 0 < len(key) < 1024)
        return key

    def get(self, path):
        # No proxies, redirects, external addresses, process arguments or logs.
        connection = http.client.HTTPConnection(LOOPBACK, self.port, timeout=2)
        try:
            connection.connect()
            encoded = base64.b64encode(("opencode:" + self.verify()).encode()).decode()
            connection.request("GET", "/api/" + path, headers={"Authorization": "Basic " + encoded,
                                                               "Accept": "application/json"})
            response = connection.getresponse()
            require(response.status == 200)
            data = response.read(2097153)
            require(len(data) <= 2097152)
            return json.loads(data)["data"]
        finally:
            connection.close()


def discover():
    try:
        row = read_state()
    except FileNotFoundError:
        return None
    try:
        return Local(row)
    except psutil.NoSuchProcess:
        return None


def guard(server, voice=lambda: None):
    def idle():
        if terminals():
            raise Notice("Close the Nightfall chat window first. Then choose Stop server again.")
        voice()
        active = server.get("session/active")
        require(isinstance(active, dict))
        if active:
            raise Notice(BUSY)

    idle()
    for path in ("permission/request", "form"):
        rows = server.get(path)
        require(isinstance(rows, list))
        if rows:
            raise Notice(BUSY)
    sessions = server.get("session?archived=false&limit=500")
    require(isinstance(sessions, list) and len(sessions) < 500)
    for session in sessions:
        sid = session["id"]
        require(re.fullmatch(r"ses_[a-zA-Z0-9_-]{5,100}", sid))
        for key in ("permission", "form", "inbox"):
            rows = server.get("session/" + sid + "/" + key)
            require(isinstance(rows, list))
            if any(key != "inbox" or row["type"] != "synthetic" for row in rows):
                raise Notice(BUSY)
    idle()
    server.verify()


def command(action):
    require(action in ("start", "stop"))
    args = [str(CLI), "service", action]
    if action == "start":
        # Keep the server outside the tray's cgroup so Quit tray cannot end it.
        args = ["systemd-run", "--user", "--quiet", "--scope", "--"] + args
    env = os.environ.copy()
    env.pop("BUN_BE_BUN", None)
    sp.run(args, cwd=HOME, env=env, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL,
           check=True, timeout=25)


def change(action, voice=lambda: None, expected=None):
    server = discover()
    if action == "stop":
        if not server:
            return
        if expected != server.identity:
            raise Notice("Nightfall restarted. Check its status and try again.")
        guard(server, voice)
    elif action == "start":
        if server:
            return
    else:
        raise ValueError("Unknown operation")
    command(action)
    for _ in range(24):
        try:
            if bool(discover()) == (action == "start"):
                return
        except (ValueError, OSError, psutil.Error):
            pass
        time.sleep(.25)
    raise Notice("The server did not finish changing state. Check Nightfall before trying again.")
