#!/usr/bin/env bash
# User-only release installer. The executable handles its own profile isolation.
set -eu
if ! command -v python3 >/dev/null 2>&1; then
    echo "Install Python 3.8 or newer with your Linux distribution, then try again." >&2
    exit 1
fi
exec python3 -IB - "$0" "$@" <<'PY'
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile

os.umask(0o077)
NAME = 'larpcode-community'
HERE = Path(sys.argv[1]).absolute()
HOME = Path(os.environ.get('HOME', ''))
LOCAL = HOME / '.local'
ROOT = LOCAL / 'opt' / NAME
CURRENT = ROOT / 'current'
PREVIOUS = ROOT / 'previous'
BIN = LOCAL / 'bin' / NAME
NIGHTFALL = BIN.with_name('nightfall-relay')
MENU = LOCAL / 'share/applications' / (NAME + '.desktop')
CONNECT = MENU.with_name(NAME + '-connect.desktop')
TRAY = MENU.with_name(NAME + '-tray.desktop')
TRAY_PATH = 'community/install/linux/tray/'
LINKS = {NIGHTFALL: CURRENT / '.launch', BIN: CURRENT / '.launch', MENU: CURRENT / '.desktop', CONNECT: CURRENT / '.connect.desktop',
         TRAY: CURRENT / '.tray.desktop'}
MARKER = ROOT / '.managed'
# Keep the first release's on-disk ownership marker for upgrades and rollbacks.
OWNER = b'LarpCode Community Linux installer v1\n'
INDEX = '.files.json'
RELEASE = re.compile(r'release-[0-9a-f]{64}')
USAGE = """Run bash install.sh in the extracted Linux release.
Start with ~/.local/bin/nightfall-relay or the Nightfall Cortex app menu entry.
Optional commands: --connect, --tray, --setup-voice, --rollback and --uninstall on the installed launcher.
This installer also accepts --rollback and --uninstall."""
LAUNCH = b"""#!/bin/sh
set -eu
app="$HOME/.local/opt/larpcode-community/current"
case ${1-} in
    --rollback|--uninstall) exec bash "$app/.installer.sh" "$@" ;;
    --connect)
        if [ ! -t 0 ] || [ ! -t 1 ]; then
            echo "Open Nightfall Cortex Connect in an interactive terminal." >&2
            exit 1
        fi
        echo "Nightfall Cortex Connect"
        echo "  1  Pair an Android phone"
        echo "  2  Gmail     3  Calendar     4  Drive"
        echo "  5  All three Google apps (read only)"
        echo "  6  Check local Google settings"
        printf "Choose 1-6 or press Enter to exit > "
        IFS= read -r choice || exit 0
        case "$choice" in
            1)
                echo "Finish active tasks first. Pairing can restart the service."
                echo "The HTTPS tunnel stays online. Anyone with the unused link can control your server."
                printf "Continue with remote pairing? [y/N] "
                IFS= read -r answer || exit 0
                case "$answer" in y|Y) ;; *) exit 0 ;; esac
                set -- "$app/larpcode-community" pair --remote ;;
            2) set -- setup gmail ;;
            3) set -- setup calendar ;;
            4) set -- setup drive ;;
            5) set -- setup gmail calendar drive ;;
            6) set -- status ;;
            *) exit 0 ;;
        esac
        if [ "$choice" != 1 ]; then
            set -- python3 -IB "$app/community/integrations/google.py" "$@"
        fi
        result=0
        "$@" || result=$?
        printf "Press Enter to close."
        IFS= read -r done || :
        exit "$result" ;;
    --tray)
        tray="$app/community/install/linux/tray/tray.py"
        if [ ! -f "$tray" ]; then
            echo "Tray controls are missing from this release." >&2
            exit 1
        fi
        if ! command -v systemd-run >/dev/null || ! command -v gio >/dev/null ||
           ! python3 -IB -c 'import psutil, PyQt6.QtWidgets' 2>/dev/null; then
            echo "The tray needs PyQt6, psutil, gio and systemd-run. See the Linux installer guide." >&2
            exit 1
        fi
        exec python3 -IB "$tray" ;;
    --setup-voice)
        shift
        if [ ! -f "$app/community/voice/setup.sh" ]; then
            echo "Voice setup is missing from this release." >&2
            exit 1
        fi
        exec bash "$app/community/voice/setup.sh" "$@" ;;
esac
exec "$app/larpcode-community" "$@"
"""


def require(check, message):
    if not check:
        raise ValueError(message)


def desktop(option=""):
    # Freedesktop parses desktop string escapes before its Exec argument syntax.
    def quoted(value):
        escaped = ''.join(('\\' if c in '\\"$'+chr(96) else '') + c for c in str(value))
        return '"' + escaped.replace('\\', '\\\\').replace('%', '%%') + '"'
    command = quoted(BIN) + option
    terminal = option != ' --tray'
    icon = str(CURRENT / 'sable-relay.png').replace('\\', '\\\\')
    title, comment = {
        '': ('', 'Open the Nightfall Cortex terminal'),
        ' --connect': (' Connect', 'Pair Android or connect Gmail, Calendar and Drive'),
        ' --tray': (' Tray', 'Control the Nightfall Cortex server from the system tray'),
    }[option]
    if terminal and 'KDE' in os.environ.get('XDG_CURRENT_DESKTOP', '').split(':') and os.access('/usr/bin/konsole', os.X_OK):
        entry = CONNECT if option else MENU
        label = 'Nightfall Cortex' + title
        command = ('/usr/bin/konsole --separate --desktopfile ' + entry.stem
                   + ' -p ' + quoted('LocalTabTitleFormat=' + label)
                   + ' -p ' + quoted('RemoteTabTitleFormat=' + label)
                   + ' -p ' + quoted('Icon=' + str(CURRENT / 'sable-relay.png'))
                   + ' -e ' + command)
        terminal = False
    return f"""[Desktop Entry]
Type=Application
Name=Nightfall Cortex{title}
Comment={comment}
Exec={command}
Terminal={'true' if terminal else 'false'}
Icon={icon}
Categories=Development;
""".encode()


def directory(path, create=False):
    if create and not path.is_symlink():
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022,
            f'Expected a user-owned directory without shared write access at {path}.')


def valid_name(name):
    return (name and name.isprintable() and '\\' not in name
            and all(part not in ('', '.', '..') for part in name.split('/')))


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f'Expected a regular file at {path}.')
    return info


def digest(path):
    regular(path)
    h = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def walk(folder, prefix=''):
    for item in folder.iterdir():
        name = prefix + item.name
        require(valid_name(name), 'Invalid package path.')
        if stat.S_ISDIR(item.lstat().st_mode):
            yield from walk(item, name + '/')
        else:
            regular(item)
            yield name


def package():
    app = HERE.parent / 'app'
    sums = HERE.parent / 'SHA256SUMS.txt'
    require(stat.S_ISDIR(app.lstat().st_mode), 'Extract the full archive before installing.')
    regular(sums)
    expected = {}
    for line in sums.read_text(encoding='utf-8').splitlines():
        match = re.fullmatch(r'([0-9A-Fa-f]{64}) [ *](?:\./)?(.+)', line)
        require(match, 'Invalid SHA256SUMS.txt line.')
        code, name = match.groups()
        require(valid_name(name) and name not in expected, 'Unsafe or duplicate manifest path.')
        expected[name] = code.lower()
    if all(k.startswith('app/') for k in expected):
        expected = {k[4:]: v for k, v in expected.items()}
    require(NAME in expected and set(walk(app)) == set(expected),
            'Missing or unexpected application files. Extract a fresh release.')
    extras = {'.launch': LAUNCH, '.desktop': desktop(), '.connect.desktop': desktop(' --connect'), '.installer.sh': HERE.read_bytes()}
    modules = {TRAY_PATH + name for name in ('tray.py', 'control.py', 'konsole.py')}
    if modules.intersection(expected):
        require(modules.issubset(expected) and 'sable-relay.png' in expected, 'Incomplete tray files.')
        extras['.tray.desktop'] = desktop(' --tray')
    require(not (set(expected) & (set(extras) | {INDEX, '.tray.desktop'})), 'Reserved file in package.')
    entries = {}
    for name, code in expected.items():
        path = app / name
        require(digest(path) == code, f'Checksum mismatch for {name}. Extract a fresh release.')
        entries[name] = [code, 0o700 if name == NAME or path.stat().st_mode & 0o111 else 0o600]
    for name, data in extras.items():
        entries[name] = [hashlib.sha256(data).hexdigest(), 0o700 if name == '.launch' else 0o600]
    index = json.dumps(entries, sort_keys=True, separators=(',', ':')).encode()
    return app, entries, extras, index


def release_name(index):
    return 'release-' + hashlib.sha256(index).hexdigest()


def verify(folder):
    directory(folder)
    path = folder / INDEX
    regular(path)
    data = path.read_bytes()
    require(folder.name == release_name(data), 'Installed release inventory was changed.')
    entries = json.loads(data)
    require(set(walk(folder)) == set(entries) | {INDEX},
            f'Extra or missing files in {folder}. Move personal files out before continuing.')
    for name, (code, mode) in entries.items():
        file = folder / name
        require(digest(file) == code and stat.S_IMODE(file.stat().st_mode) == mode,
                f'Installed file changed. Back it up before continuing: {file}')


def unpack(bundle):
    app, entries, extras, index = bundle
    folder = ROOT / release_name(index)
    if not folder.exists():
        with tempfile.TemporaryDirectory(dir=ROOT, prefix='.install-') as stage:
            tmp = Path(stage) / folder.name
            tmp.mkdir()
            for name, (_, mode) in entries.items():
                dest = tmp / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                if name in extras:
                    dest.write_bytes(extras[name])
                else:
                    # Always create a fresh regular file in private staging.
                    with (app / name).open('rb') as source, dest.open('xb') as target:
                        shutil.copyfileobj(source, target, length=1024 * 1024)
                dest.chmod(mode)
            (tmp / INDEX).write_bytes(index)
            verify(tmp)
            tmp.rename(folder)
    return folder


def pointer(path):
    if not path.is_symlink():
        require(not path.exists(), f'Unmanaged path at {path}.')
        return None
    target = os.readlink(path)
    require(RELEASE.fullmatch(target), f'Unexpected link at {path}.')
    return ROOT / target


def point(path, release):
    with tempfile.TemporaryDirectory(dir=ROOT) as staging:
        link = Path(staging) / 'link'
        link.symlink_to(release.name)
        os.replace(link, path)


def tray_available():
    # Never import an optional GUI or connect to a desktop during installation.
    return (all(shutil.which(cmd) for cmd in ('systemd-run', 'gio'))
            and all(importlib.util.find_spec(module) for module in ('PyQt6', 'psutil')))


def manage(action, bundle):
    # Lock the private folder without leaving lock files in the user's configuration.
    fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if not MARKER.exists() and not any(ROOT.iterdir()) and action == 'install':
        with MARKER.open('xb') as flag:
            flag.write(OWNER)
    regular(MARKER)
    require(MARKER.read_bytes() == OWNER, f'Not a managed installation at {ROOT}.')
    active, previous = pointer(CURRENT), pointer(PREVIOUS)
    releases = [p for p in ROOT.iterdir() if RELEASE.fullmatch(p.name)]
    for release in releases:
        verify(release)
    require(all(not x or x in releases for x in (active, previous)), 'Broken release link. Check the installation folder.')
    for link, target in LINKS.items():
        require(not os.path.lexists(link) or (link.is_symlink() and os.readlink(link) == str(target)),
                f'An unrelated file already exists at {link}. Nothing overwritten.')
    if action == '--uninstall':
        for link in (*LINKS, CURRENT, PREVIOUS):
            link.unlink(missing_ok=True)
        for release in releases:
            shutil.rmtree(release)
        MARKER.unlink()
        if not any(ROOT.iterdir()):
            ROOT.rmdir()
        print('Removed Nightfall Cortex. Settings, chats and separate voice data were kept.')
        return
    if action == '--rollback':
        require(previous and active and previous != active, 'No earlier release is available.')
        selected = previous
    else:
        selected = unpack(bundle)
    # Rolling back to a pre-alias installer must not leave a command that
    # its own uninstaller cannot remove.
    supports_alias = b"nightfall-relay" in (selected / '.installer.sh').read_bytes()
    for link, target in LINKS.items():
        if link == NIGHTFALL and not supports_alias:
            link.unlink(missing_ok=True)
            continue
        # Older releases may lack either menu. A headless install remains usable.
        if ((link in (CONNECT, TRAY) and not (selected / target.name).is_file())
                or (link == TRAY and not tray_available())):
            link.unlink(missing_ok=True)
            continue
        if not link.is_symlink():
            link.symlink_to(target)
    if selected != active:
        if active:
            point(PREVIOUS, active)
            previous = active
        point(CURRENT, selected)
    for release in releases:
        if release not in (selected, previous):
            shutil.rmtree(release)
    print('Nightfall Cortex is ready. Open it from the app menu or run:')
    print('  ~/.local/bin/' + (NIGHTFALL if supports_alias else BIN).name)
    if (selected / '.connect.desktop').is_file():
        print('Open Nightfall Cortex Connect for Android or Google apps, or run the launcher with --connect.')
    if TRAY.is_symlink():
        print('Open Nightfall Cortex Tray on a desktop with a system tray and systemd user session.')
    elif (selected / '.tray.desktop').is_file():
        print('Optional tray: install PyQt6, psutil, gio and systemd-run, then rerun the installer.')
    if supports_alias:
        print('For optional voice setup, run ~/.local/bin/nightfall-relay --setup-voice')


def main():
    if sys.argv[2:] in (['--help'], ['-h']):
        print(USAGE)
        return
    require(sys.argv[2:] in ([], ['--rollback'], ['--uninstall']), USAGE)
    action = sys.argv[2] if len(sys.argv) > 2 else 'install'
    require(sys.version_info >= (3,8), 'Please install Python 3.8 or newer.')
    require(sys.platform == 'linux' and os.uname().machine == 'x86_64', 'This release requires x86-64 Linux.')
    require(os.geteuid() != 0, 'Run as your normal desktop user without sudo.')
    require(HOME.is_absolute() and HOME != Path('/') and HOME.resolve() == HOME and str(HOME).isprintable(),
            'Use a normal absolute home directory.')
    directory(HOME)
    bundle = package() if action == 'install' else None
    if action == '--uninstall' and not os.path.lexists(ROOT):
        print('Nightfall Cortex is already uninstalled.')
        return
    for path in (LOCAL, LOCAL / 'opt', BIN.parent, LOCAL / 'share', MENU.parent):
        if action == 'install' or os.path.lexists(path):
            directory(path, create=action == 'install')
    directory(ROOT, create=action == 'install')
    manage(action, bundle)


try:
    main()
except (ValueError, OSError, TypeError, RecursionError) as error:
    sys.exit('Nightfall Cortex: ' + str(error))
PY
