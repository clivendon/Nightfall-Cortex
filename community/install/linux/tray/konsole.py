"""Restore an existing, unambiguous single-session KDE Konsole window.

No discovery by window title. Never start a service, inject keys, switch tabs or
stop a process. True means the matched window is visible and not minimized.
The compositor decides whether it may take keyboard focus.
"""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from xml.etree import ElementTree

import psutil

_BUS = ('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus')
_WIDGET = 'org.qtproject.Qt.QWidget'
_WINDOW = 'org.kde.konsole.Window'
_SESSION = 'org.kde.konsole.Session'


def _bus(*args):
    result = subprocess.run(
        ['/usr/bin/busctl', '--user', '--no-pager', '--auto-start=no',
         '--allow-interactive-authorization=no', '--timeout=1s', '--json=short', *args],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=1.5, check=True)
    if not result.stdout.strip():
        return None
    value = json.loads(result.stdout)['data']
    if args[0] == 'get-property':
        if type(value) is not bool:
            raise ValueError()
        return value
    if value == [] and len(args) == 5 and args[3] == _WIDGET:
        return None  # busctl can encode a void return as an empty data array
    if not isinstance(value, list) or len(value) != 1:
        raise ValueError()
    return value[0]


def _owner(pid):
    owner = _bus('call', *_BUS, 'GetNameOwner', 's', 'org.kde.konsole-'+str(pid))
    if (not re.fullmatch(r':\d+\.\d+', owner)
            or _bus('call', *_BUS, 'GetConnectionUnixProcessID', 's', owner) != pid
            or _bus('call', *_BUS, 'GetConnectionUnixUser', 's', owner) != os.getuid()):
        raise ValueError()
    return owner


def _window(owner):
    xml = _bus('call', owner, '/Windows', 'org.freedesktop.DBus.Introspectable', 'Introspect')
    children = ElementTree.fromstring(xml).findall('node')
    if len(children) != 1:
        raise ValueError()
    number = children[0].attrib['name']
    if not re.fullmatch(r'[1-9][0-9]*', number):
        raise ValueError()
    return '/Windows/'+number, '/konsole/MainWindow_'+number


def _ours(process):
    uid = process.uids()
    return uid.real == uid.effective == os.getuid() and process.is_running()


def terminal_path(process):
    """Find even a new PTY opened after psutil cached the terminal map."""
    tty = process.terminal()
    if tty:
        return tty
    folder = Path('/proc') / str(process.pid)
    # Linux /proc/<pid>/stat field 7 is the controlling device. The command
    # in parentheses may itself contain spaces and right parentheses.
    tail = (folder / 'stat').read_bytes().rpartition(b') ')[2].split()
    if len(tail) < 5:
        raise ValueError('Missing process status')
    device = int(tail[4])
    if device:
        fd = folder / 'fd/0'
        target = os.readlink(fd)
        info = fd.stat()
        if (re.fullmatch(r'/dev/pts/[0-9]+', target) and stat.S_ISCHR(info.st_mode)
                and info.st_rdev == device and process.is_running()):
            return target
    return None


def _match(child, executable, terminal, owner, window):
    # psutil's is_running also checks PID reuse. Recheck immediately before
    # calling a widget and send calls to the unique D-Bus name only.
    if (not _ours(child) or not _ours(terminal) or child.exe() != executable
            or terminal.exe() != '/usr/bin/konsole' or terminal not in child.parents()[:3]):
        return False
    tty = terminal_path(child)
    if not tty or not re.fullmatch(r'/dev/pts/[0-9]+', tty):
        return False
    if any(os.readlink('/proc/%d/fd/%d' % (child.pid, n)) != tty for n in (0, 1)):
        return False
    if _bus('call', owner, window, _WINDOW, 'sessionCount') != 1:
        return False
    session = _bus('call', owner, window, _WINDOW, 'currentSession')
    if type(session) is not int or session < 1:
        return False
    foreground = _bus('call', owner, '/Sessions/'+str(session), _SESSION, 'foregroundProcessId')
    return foreground == child.pid and child.is_running()


def restore(pid: int, executable: str) -> bool:
    """Show the existing TUI child of Konsole if verifiably safe. Never launch."""
    try:
        if type(pid) is not int or pid <= 1 or not os.path.isabs(executable):
            return False
        executable = str(Path(executable).resolve(strict=True))
        child = psutil.Process(pid)
        if not _ours(child) or child.exe() != executable:
            return False
        terminal = next((p for p in child.parents()[:3] if p.exe() == '/usr/bin/konsole'), None)
        if terminal is None or not _ours(terminal):
            return False
        owner = _owner(terminal.pid)
        window, widget = _window(owner)
        def valid():
            return _match(child, executable, terminal, owner, window)
        def flag(name):
            return _bus('get-property', owner, widget, _WIDGET, name)
        if not valid():
            return False
        action = None
        if flag('minimized'):
            action = 'showFullScreen' if flag('fullScreen') else 'showMaximized' if flag('maximized') else 'showNormal'
        elif not flag('visible'):
            action = 'show'
        if action is not None:
            if not valid():
                return False
            _bus('call', owner, widget, _WIDGET, action)
        if not valid():
            return False
        _bus('call', owner, widget, _WIDGET, 'raise')
        return flag('visible') and not flag('minimized')
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RuntimeError,
            psutil.Error, subprocess.SubprocessError, ElementTree.ParseError):
        return False
