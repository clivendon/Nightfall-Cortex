"""Opt-in solid colors for explicitly configured OpenRGB controllers."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import threading

SETTINGS = Path(__file__).resolve().parent / "settings.json"
COLORS = {
    "blue": "0000FF", "red": "FF0000", "green": "00FF00", "white": "FFFFFF",
    "yellow": "FFFF00", "purple": "8000FF", "orange": "FF7000", "cyan": "00FFFF",
    "pink": "FF69B4", "teal": "008080", "magenta": "FF00FF", "amber": "FFBF00",
    "light blue": "68CFFF", "warm white": "FFCE90", "off": "000000",
}
_LOCK = threading.Lock()


def _devices():
    try:
        cfg = json.loads(SETTINGS.read_text(encoding="utf8")).get("rgb")
        if not isinstance(cfg, dict) or cfg.get("enabled") is not True:
            return []
        names = cfg.get("devices")
        if not isinstance(names, list) or not 1 <= len(names) <= 16:
            return []
        for name in names:
            # Avoid option syntax, numeric indices and ambiguous controller names.
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 .()_+/-]{1,119}", name):
                return []
            if name != name.strip() or name.casefold() == "all":
                return []
        if len({n.casefold() for n in names}) == len(names):
            return names
    except (OSError, ValueError, RecursionError, AttributeError):
        pass
    return []


def _color(q):
    if not isinstance(q, str) or len(q) > 180:
        return None
    s = " ".join(q.casefold().replace(",", " ").split()).rstrip(".?!")
    s = re.sub(r"\b(?:r|are)\.?\s*(?:g|gee)\.?\s*(?:b|bee)\b\.?", "rgb", s)
    match = re.fullmatch(
        r"(?:hey computer )?(?:(?:could|can|would) you )?(?:please )?"
        r"(?:set|change|make|turn) (?:my |the )?(?:pc )?rgb(?: lights?| lighting)? "
        r"(?:to )?(?:solid )?([a-z ]+?)(?: please)?", s)
    return match[1] if match and match[1] in COLORS else None


def _run(cli, *args):
    result = subprocess.run(
        [cli, "--noautoconnect", *args], check=True, timeout=15,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf8", errors="replace",
    )
    # Some CLI argument failures still return zero.
    if re.search(r"(?im)^\s*(?:(?:internal )?error:|wrong number of colors)|\[(?:error|fatal) *\]",
                 result.stdout):
        raise ValueError("OpenRGB error")
    return result.stdout


def answer(q):
    """Handle a direct RGB request. Return None if disabled or unrelated."""
    color = _color(q)
    if not color:
        return None
    devices = _devices()
    if not devices:
        return None
    if not _LOCK.acquire(blocking=False):
        return "I'm still changing the lights."
    try:
        cli = shutil.which("openrgb")
        if not cli:
            return "I couldn't find OpenRGB."
        output = _run(cli, "--list-devices")
        names = re.findall(r"(?m)^[ \t]*\d+:[ \t]+([^\r\n]+)", output)
        args = []
        for device in devices:
            # OpenRGB matches by substring. Require exactly one full match.
            hits = [n.strip() for n in names if device.casefold() in n.casefold()]
            if hits != [device]:
                return "I couldn't identify the configured lights. I left them alone."
            args.extend(["--device", device, "--mode", "Static", "--color", COLORS[color]])
        _run(cli, *args)
        return f"I sent the {color} setting to OpenRGB."
    except (OSError, ValueError, subprocess.SubprocessError):
        return "OpenRGB didn't confirm that change."
    finally:
        _LOCK.release()
