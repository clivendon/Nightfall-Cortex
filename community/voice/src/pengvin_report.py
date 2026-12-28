"""Opt-in game log summaries. Keep the module name for voice router compatibility."""
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import stat
import time

SETTINGS = Path(__file__).resolve().parent / "settings.json"
EVENT = re.compile(
    r"\b(?:crash(?:ed|es|ing)?|froze|freez(?:e|es|ing)|frozen|hung|stopped working|"
    r"stopped responding|failed to (?:launch|start)|won t (?:start|open|launch)|black screen)\b"
)
SIGNALS = (
    (r"out of (?:video|gpu|device) memory|out_of_device_memory", "a graphics memory error"),
    (r"device_lost|device_removed|gpu hang|device hung|device lost", "a graphics device error"),
    (r"out of memory|out_of_host_memory|oom.kill", "a memory allocation error"),
    (r"segmentation fault|segfault|access violation|sigsegv", "a memory access error"),
    (r"fatal error|unhandled exception|panic:|assertion failed", "a fatal error"),
)
LIMIT = 128 * 1024


def _normalize(text):
    return " ".join(re.sub(r"[\W_]+", " ", text.casefold()).split())


def _config():
    try:
        cfg = json.loads(SETTINGS.read_text(encoding="utf8")).get("game_diagnostics")
        if not isinstance(cfg, dict) or cfg.get("enabled") is not True:
            return None
        aliases = cfg.get("aliases", ["my game"])
        if not isinstance(aliases, list) or not 1 <= len(aliases) <= 20:
            return None
        if not all(isinstance(x, str) and len(x) <= 80 and _normalize(x) for x in aliases):
            return None
        pattern = cfg.get("log_pattern")
        if not isinstance(pattern, str) or not pattern.startswith(("/", "~/")):
            return None
        path = Path(pattern).expanduser()
        if ".." in path.parts or any(x in str(path.parent) for x in "*?["):
            return None
        if path.suffix.lower() not in (".log", ".txt") or "**" in path.name:
            return None
        return path, [_normalize(x) for x in aliases]
    except (ValueError, RuntimeError, AttributeError, OSError):
        return None


def matches(raw):
    """Only route crash requests about the game named in local settings."""
    if not isinstance(raw, str) or len(raw) > 1000:
        return False
    text = f" {_normalize(raw)} "
    if not EVENT.search(text):
        return False
    config = _config()
    return bool(config and any(f" {name} " in text for name in config[1]))


def _tail(pattern):
    """Inspect one regular file, without following links or opening named pipes."""
    folder = pattern.parent
    if folder.resolve(strict=True) != folder:
        raise ValueError("Use a real directory")
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        newest = None
        with os.scandir(directory) as entries:
            for entry in entries:
                if fnmatchcase(entry.name, pattern.name) and entry.is_file(follow_symlinks=False):
                    info = entry.stat(follow_symlinks=False)
                    key = (info.st_mtime_ns, entry.name, info.st_dev, info.st_ino)
                    if newest is None or key > newest:
                        newest = key
        if newest is None:
            raise FileNotFoundError
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(newest[1], flags, dir_fd=directory), "rb") as log:
            info = os.fstat(log.fileno())
            if not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) != newest[2:]:
                raise ValueError("Log changed during scan")
            log.seek(max(0, info.st_size - LIMIT))
            return log.read(LIMIT).decode("utf8", "replace"), info.st_mtime
    finally:
        os.close(directory)


def report():
    """Return speech and a sanitized summary, never raw file data or paths."""
    config = _config()
    if not config:
        return "Game log checks are off.", "No game log configured."
    try:
        text, modified = _tail(config[0])
    except (OSError, RuntimeError, ValueError):
        return "I couldn't read the configured game log.", "No readable matching log."
    age = int((time.time() - modified) // 60)
    if age < 0 or age >= 60:
        return "I couldn't verify a recent game log.", "Log time outside the last hour."
    findings = [label for rule, label in SIGNALS if re.search(rule, text, re.I)]
    detail = f"Latest log updated {age} minutes ago. Last 128 KiB checked. "
    if not findings:
        return "I didn't find a clear error in the latest game log.", detail + "No known error markers."
    return (f"The latest log mentions {findings[0]}. I can't confirm the cause.",
            detail + "Markers include " + ", ".join(findings) + ". Crash and cause unconfirmed.")
