#!/usr/bin/env python3
"""Configure selected, initially disconnected Google Workspace servers offline."""

import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import warnings

PORT = 19876
CALLBACK = f"http://127.0.0.1:{PORT}/mcp/oauth/callback"
SCOPES = {
    "gmail": ("gmail.readonly",),
    "calendar": ("calendar.calendarlist.readonly", "calendar.events.readonly"),
    "drive": ("drive.readonly",),
}
TOOLS = {
    "gmail": ("search_threads", "get_thread", "get_message", "list_labels"),
    "calendar": ("list_calendars", "list_events", "get_event", "search_events"),
    "drive": ("search_files", "list_recent_files", "get_file_metadata", "download_file_content"),
}
CONFIG = "opencode.json"
LIMIT = 2 ** 20


class Problem(Exception):
    """Only messages from this class may be displayed to the user."""


def folder():
    if any(os.environ.get(k) for k in ("OPENCODE_CONFIG", "OPENCODE_CONFIG_CONTENT",
                                       "OPENCODE_CONFIG_DIR", "OPENCODE_TEST_HOME")):
        raise Problem("Custom OpenCode paths are active. Use a clean terminal for Nightfall Relay.")
    base = os.environ.get("XDG_CONFIG_HOME")
    if not base and os.name == "nt":
        data = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or Path.home() / "AppData/Roaming"
        base = Path(data) / "LarpCodeCommunityData/xdg/config"
    root = Path(base or Path.home() / ".config") / "larpcode-community"
    check_path(root)
    return root


def check_path(path):
    if not path.is_absolute() or ".." in path.parts or path.drive.startswith("\\\\"):
        raise Problem("Use an absolute local path without parent references.")
    for part in reversed((path, *path.parents)):
        try:
            attrs = part.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(attrs.st_mode) or getattr(attrs, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise Problem("Use a local path without links or junctions.")


def safe_file(path, private=False):
    check_path(path)
    try:
        attrs = path.stat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(attrs.st_mode) or attrs.st_nlink != 1 or attrs.st_size > LIMIT:
        raise Problem("Expected one small, regular file without links.")
    if os.name != "nt" and (attrs.st_uid != os.getuid() or attrs.st_mode & (0o077 if private else 0o022)):
        raise Problem("Unsafe file owner or permissions. Check your settings and OAuth files.")
    return path.read_bytes()


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise Problem("Duplicate JSON keys. Resolve the conflict first.")
    return obj


def parse(raw):
    if raw is None:
        raise Problem("File missing. Check the path and try again.")
    obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise Problem("Expected a JSON object.")
    return obj


def valid(client, secret):
    return (isinstance(client, str) and re.fullmatch(r"[a-zA-Z0-9-]{1,160}\.apps\.googleusercontent\.com", client)
            and isinstance(secret, str) and re.fullmatch(r"[a-zA-Z0-9._~-]{8,512}", secret))


def prompt():
    print("Google setup guide  https://developers.google.com/workspace/guides/configure-mcp-servers")
    print("Use a Google Web application client with this authorized redirect URI")
    print(CALLBACK)
    print("Enter the path to your downloaded JSON file in this terminal. Keep its contents private.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        name = getpass.getpass("Full file path (hidden) > ").strip().strip('"')
    if not name:
        raise Problem("Setup cancelled.")
    web = parse(safe_file(Path(name).expanduser())).get("web")
    if not isinstance(web, dict) or not valid(web.get("client_id"), web.get("client_secret")):
        raise Problem("Download a Google OAuth Web application client JSON file.")
    redirects = web.get("redirect_uris")
    if not isinstance(redirects, list) or CALLBACK not in redirects:
        raise Problem(f"Register {CALLBACK} in Google Cloud and download the updated JSON file.")
    return web["client_id"], web["client_secret"]


def key(app):
    return "google_read_" + app


def rules(app):
    prefix = key(app) + "_"
    return [{"action": prefix + tool, "resource": "*", "effect": "deny" if tool == "*" else "ask"}
            for tool in ("*", *TOOLS[app])]


def filename(app, client, secret):
    digest = hashlib.sha256((client + "\n" + secret).encode()).hexdigest()[:24]
    return f".{key(app)}-{digest}.key"


def entry(app, client, secret):
    return {
        "type": "remote", "url": f"https://{app}mcp.googleapis.com/mcp/v1",
        "disabled": True, "codemode": False,
        "oauth": {
            "client_id": client, "client_secret": "{file:" + filename(app, client, secret) + "}",
            "scope": " ".join("https://www.googleapis.com/auth/" + s for s in SCOPES[app]),
            "callback_port": PORT, "redirect_uri": CALLBACK,
        },
    }


def read_config(root):
    check_path(root)
    if root.exists() and os.name != "nt":
        info = root.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise Problem("The Nightfall Relay config folder must be yours and writable only by you.")
    if os.path.lexists(root / "opencode.jsonc"):
        raise Problem("Found opencode.jsonc. This helper supports one plain opencode.json file.")
    raw = safe_file(root / CONFIG)
    doc = {} if raw is None else parse(raw)
    mcp = doc.get("mcp", {})
    permissions = doc.get("permissions", [])
    if (not isinstance(mcp, dict) or not isinstance(mcp.get("servers", {}), dict)
            or not isinstance(permissions, list)
            or any(not isinstance(r, dict) or not isinstance(r.get("action"), str)
                   or not isinstance(r.get("resource"), str) or r.get("effect") not in ("allow", "deny", "ask")
                   for r in permissions)):
        raise Problem("Existing MCP or permission configuration has an unexpected format.")
    return raw, doc


def matches(pattern, action):
    # The host matches * and ? in tool actions. Treat case-only collisions
    # as conflicting on both platforms for portability to Windows.
    if "{env:" in pattern or "{file:" in pattern:
        return True
    regex = re.escape(pattern).replace(r"\*", ".*").replace(r"\?", ".")
    return re.fullmatch(regex, action, re.I) is not None


def check_existing_rules(doc, app):
    blocked = Problem(f"An existing rule may block {app}. Review your tool permissions first.")
    legacy = doc.get("permission", {})
    tools = doc.get("tools", {})
    if legacy in ("allow", "ask"):
        legacy = {}
    if not isinstance(legacy, dict) or not isinstance(tools, dict):
        raise blocked
    for rule in rules(app)[1:]:
        action = rule["action"]
        if any(matches(r["action"], action) and r["effect"] == "deny" for r in doc.get("permissions", [])):
            raise blocked
        if any(matches(k, action) and v not in ("allow", "ask") for k, v in legacy.items()):
            raise blocked
        if any(matches(k, action) and v is not True for k, v in tools.items()):
            raise blocked


def inspect(root, doc, app):
    name = key(app)
    mcp = doc.get("mcp", {})
    servers = mcp.get("servers", {})
    permissions = doc.get("permissions", [])
    owned = [r for r in permissions if r["action"].startswith(name + "_")]
    files = list(root.glob("." + name + "-*.key"))
    conflict = Problem(f"Conflicting settings or key file for {name}. Review them manually.")
    for items in (mcp, servers):
        for other, server in items.items():
            if items is servers and other == name:
                continue
            normalized = re.sub(r"[^A-Za-z0-9_-]", "_", other).lower()
            if (normalized.startswith(name) or (isinstance(server, dict) and
                    str(server.get("url", "")).lower().startswith(f"https://{app}mcp.googleapis.com/"))):
                raise conflict
    if name not in servers:
        if owned or files:
            raise conflict
        return None
    server = servers[name]
    if not isinstance(server, dict) or len(files) != 1 or owned != rules(app):
        raise conflict
    start = permissions.index(owned[0])
    if permissions[start:start + len(owned)] != owned:
        raise conflict
    for rule in permissions[start + len(owned):]:
        if any(matches(rule["action"], r["action"]) for r in owned):
            raise conflict
    oauth = server.get("oauth")
    client = oauth.get("client_id") if isinstance(oauth, dict) else None
    secret = safe_file(files[0], private=True).decode("ascii")
    if (not valid(client, secret) or files[0].name != filename(app, client, secret)
            or server != entry(app, client, secret) or server["disabled"] is not True
            or server["codemode"] is not False):
        raise conflict
    return files[0], client, secret


def windows_private(path):
    # The temp file is empty while Windows establishes a per-user ACL.
    import csv
    import ctypes
    import subprocess
    system = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetSystemDirectoryW(system, len(system)):
        raise Problem("Windows system folder unavailable.")
    tools = Path(system.value)
    row = subprocess.check_output([str(tools / "whoami.exe"), "/user", "/fo", "csv", "/nh"],
                                  stderr=subprocess.DEVNULL)
    sid = next(csv.reader([row.decode("ascii", errors="ignore").strip()]))[-1]
    if not re.fullmatch(r"S-1-\d+(?:-\d+)+", sid):
        raise Problem("Unable to verify Windows account.")
    subprocess.run([str(tools / "icacls.exe"), str(path), "/inheritance:r", "/grant:r", f"*{sid}:(F)"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def write(path, data, original=None):
    handle, tmp = tempfile.mkstemp(dir=path.parent, prefix=".google-temp-")
    try:
        with os.fdopen(handle, "wb") as out:
            if os.name == "nt":
                windows_private(tmp)
            else:
                os.fchmod(out.fileno(), 0o600)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if safe_file(path) != original:
            raise Problem("Settings changed during setup. Close the app and try again.")
        if original is None:
            os.link(tmp, path)
        else:
            os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def update(root, action, apps, credentials=None):
    raw, doc = read_config(root)
    current = {app: inspect(root, doc, app) for app in apps}
    if action == "status":
        for app, result in current.items():
            print(app, "-", "configured, disabled on startup" if result else "not configured")
        print("Local files only. See /mcps for live connection and sign-in status.")
        return
    new, obsolete = {}, {}
    servers = doc.setdefault("mcp", {}).setdefault("servers", {})
    permissions = doc.setdefault("permissions", [])
    for app, found in current.items():
        if action == "setup":
            if found:
                if credentials != found[1:]:
                    raise Problem(f"Remove the existing {app} client before replacing it.")
                continue
            check_existing_rules(doc, app)
            client, secret = credentials
            new[root / filename(app, client, secret)] = secret.encode("ascii")
            servers[key(app)] = entry(app, client, secret)
            permissions.extend(rules(app))
        elif found:
            obsolete[found[0]] = found[2].encode("ascii")
            del servers[key(app)]
            for rule in rules(app):
                permissions.remove(rule)
    if not new and not obsolete:
        print("Already configured." if action == "setup" else "Nothing to remove.")
        return
    data = (json.dumps(doc, indent=2, allow_nan=False) + "\n").encode()
    if len(data) > LIMIT:
        raise Problem("The resulting configuration would be too large.")
    written = []
    try:
        for path, content in new.items():
            write(path, content)
            written.append(path)
        if os.path.lexists(root / "opencode.jsonc"):
            raise Problem("A second configuration appeared. Review it first.")
        write(root / CONFIG, data, raw)
    except BaseException:
        for path in written:
            if safe_file(path, private=True) == new[path]:
                path.unlink()
        raise
    for path, content in obsolete.items():
        if safe_file(path, private=True) != content:
            raise Problem("Configuration removed. A changed key file needs manual review.")
        path.unlink()
    if action == "setup":
        print("Saved, disconnected. Open /mcps and select", ", ".join(map(key, apps)))
        print("Press Space to connect, then Enter to sign in. Finish one sign-in at a time.")
    else:
        print("Removed local configuration. Revoke access separately in your Google Account.")


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("status", "setup", "remove"), default="status")
    parser.add_argument("apps", nargs="*", help="gmail, calendar or drive, separated by spaces")
    opts = parser.parse_args(args)
    if not opts.apps and opts.action != "status":
        parser.error("Choose at least one of gmail, calendar or drive.")
    if len(set(opts.apps)) != len(opts.apps) or set(opts.apps) - SCOPES.keys():
        parser.error("Use each of gmail, calendar and drive at most once.")
    apps = opts.apps or tuple(SCOPES)
    try:
        root = folder()
        if opts.action == "status" or (opts.action == "remove" and not root.exists()):
            update(root, opts.action, apps)
            return 0
        credentials = prompt() if opts.action == "setup" else None
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        read_config(root)
        lock = root / ".google-setup.lock"
        try:
            lock.mkdir(mode=0o700)
        except FileExistsError:
            raise Problem("Another setup may be running. Check the Nightfall Relay .google-setup.lock folder.")
        try:
            update(root, opts.action, apps, credentials)
        finally:
            lock.rmdir()
        return 0
    except Problem as exc:
        print(str(exc), file=sys.stderr)
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print("Cancelled. Use a private interactive terminal.", file=sys.stderr)
    except (ValueError, RecursionError):
        print("Invalid file. Use plain UTF-8 JSON without comments or trailing commas.", file=sys.stderr)
    except Exception:
        print("Failed to verify or update local files. Check file access and run status.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
