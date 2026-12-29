#!/usr/bin/env python3
"""Package the two compiled Nightfall Cortex terminals. No build, install or publish step."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent.parent
LINUX = 'Nightfall-Cortex-Linux-x64.tar.gz'
WINDOWS = 'Nightfall-Cortex-Windows-x64.zip'
SUMS = 'SHA256SUMS'

# Deliberately no directory walks. Credentials, trained profiles, recordings,
# local configuration, development caches and downloaded weights stay outside.
PROJECTS = ('project.py', 'README.md', 'test_project.py')
INTEGRATIONS = ('google.py', 'README.md', 'test_google.py')
VOICE = """
README.md SECURITY.md requirements.txt settings.example.json setup.sh
addons/speed/README.md addons/windows/README.md
addons/auto/README.md addons/auto/dispatch.py addons/auto/game_guard.py addons/auto/intent.py
addons/auto/server.ts addons/auto/tui.tsx addons/auto/settings.example.json
plugin/larpcode-voice.service plugin/tui.tsx
scripts/install.py scripts/prepare-audio.py
scripts/prepare-speaker.py scripts/smoke.py
docs/audio-assets.md docs/controls.md docs/development.md docs/gpu-setup.md
docs/install.md docs/optional-integrations.md docs/release-plan.md docs/training.md
src/app_usage.py src/configuration.py src/cpu_status.py src/engine.py src/forget_voice.py
src/handsfree.py src/larp_link.py src/link_chat.py src/local_clock.py src/pengvin_report.py
src/rgb_control.py src/service.py src/speaker_match.py src/speech.py src/standby.py
src/train.py src/training_result.py src/voice_result.py
src/kokoro/LICENSE.model src/kokoro/speak src/kokoro/speak.py
src/stt/CMakeLists.txt src/stt/LICENSE.whisper-model src/stt/LICENSE.whisper.cpp
src/stt/transcribe.cpp src/vad/LICENSE.silero src/vad/detect.cpp
src/wake/audio-assets.json src/wake/docs/apache-2.0 src/wake/docs/cc-by-nc-sa-4.0
src/wake/docs/onnx-license src/wake/worker-computer.cpp src/wake/worker.cpp
""".split()
PRIVATE = re.compile(rb'/(?:home|Users)/[\w.-]+/|[a-zA-Z]:\\Users\\[^\\]+\\|'
                     rb'-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pors]_|github_pat_|sk-)[\w-]{20,}|'
                     rb'GPU-[a-fA-F0-9-]{30,}|pci-\d{4}_\d{2}_|ses_[a-zA-Z0-9]{15,}|AKIA[A-Z0-9]{16}|'
                     rb'(?i:[\x22\x27](?:password|api[_-]?key|access[_-]?token|secret)[\x22\x27]\s*:\s*'
                     rb'[\x22\x27][^\x22\x27]{5,}[\x22\x27])')

INTRO = """Nightfall Cortex - Start here
Close an older copy before updating. Keep the entire extracted folder together.
"""

GUIDES = {
    'windows': """
1. Double-click Install.cmd in the extracted folder.
2. Press Y then Enter for a desktop shortcut, or Enter to skip it.
3. Open Start and choose Nightfall Cortex. The Connect shortcut is for phone setup.
Optional: open Nightfall Cortex Tray from Start and right-click the icon by the clock.
The tray and installer need permission to run unsigned PowerShell scripts.
If Windows blocks setup, follow your device policy. If permitted, you can
open the app folder and run larpcode-community.exe directly.
""",
    'linux': """
1. Open a terminal in the extracted folder and run bash install.sh.
2. Open Nightfall Cortex in your application menu or run ~/.local/bin/nightfall-relay.
For voice setup, see app/community/voice/docs/install.md.
Optional: open Nightfall Cortex Tray in the application menu for server controls.
For requirements, see app/community/install/linux/README.md.
""",
}
FIRST = """
Use the arrow keys to select Choose a free cloud model. Press Enter.
Pick a model marked OpenCode (free) if available. Type a message
and press Enter. A reply means you are ready to go.
If the chat is already open, type /cloud to see your choices.
Cloud providers can receive your chat and may set limits or fees.
If you hit a free limit (429), wait for a reset or use /local after
the turn ends. Select an installed Ollama model in the same chat.

Quit tray only hides the icon. Stop server disconnects phones and may interrupt
work. Finish tasks and close the app and tray before installing an update.

Optional setup
Run models on this PC with Ollama. See app/community/MODELS.md.
To connect your phone, open Nightfall Cortex Connect and choose 1.
See app/community/android/README.md for pairing and privacy.
For Gmail, Calendar or Drive, see app/community/integrations/README.md.
"""


def source(name, windows=False):
    path = ROOT / name
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 2**20:
        raise ValueError(f'Expected a small regular source file: {name}')
    data = path.read_bytes()
    if b'\0' in data or PRIVATE.search(data):
        raise ValueError(f'Review unexpected binary or private content in {name}')
    data = data.replace(b'\r\n', b'\n')
    return data.replace(b'\n', b'\r\n') if windows else data


def icon(windows):
    name = 'sable-relay.ico' if windows else 'sable-relay.png'
    path = ROOT / 'community' / 'brand' / name
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 2**20:
        raise ValueError(f'Expected a small regular app icon: {name}')
    data = path.read_bytes()
    if not data.startswith(b'\0\0\1\0' if windows else b'\x89PNG\r\n\x1a\n') or PRIVATE.search(data):
        raise ValueError(f'Check app icon format and contents: {name}')
    return 'app/' + name, data, 0o644


def members(platform, executable):
    windows = platform == 'windows'
    readme = INTRO + GUIDES[platform] + FIRST + '\nRemoving the app keeps user profiles and chats.\n'
    yield 'README.txt', readme.replace('\n', '\r\n' if windows else '\n').encode('ascii'), 0o644
    for script in (('Install.cmd', 'setup.ps1') if windows else ('install.sh',)):
        yield script, source(f'community/install/{platform}/{script}', windows), 0o644 if windows else 0o755
    for name in ('LICENSE','THIRD_PARTY_NOTICES.md','community/PHONE.md','community/android/README.md','community/MODELS.md','community/ENGINES.md','community/BENCH.md','community/bench_local.py'):
        yield 'app/' + name, source(name, windows), 0o644
    yield icon(windows)
    if windows:
        yield 'app/sable-tray.ps1', source('community/install/windows/sable-tray.ps1', windows=True), 0o644
    else:
        for name in ('tray.py', 'control.py', 'konsole.py'):
            path = 'community/install/linux/tray/' + name
            yield 'app/' + path, source(path), 0o644
    guide = f'community/install/{platform}/README.md'
    yield 'app/' + guide, source(guide, windows), 0o644
    for name in INTEGRATIONS:
        path = 'community/integrations/' + name
        yield 'app/' + path, source(path, windows), 0o755 if name == 'google.py' else 0o644
    if not windows:
        # The optional checkpoint helper relies on Linux directory descriptors.
        for name in PROJECTS:
            path = 'community/projects/' + name
            yield 'app/' + path, source(path), 0o755 if name == 'project.py' else 0o644
        for name in VOICE:
            path = 'community/voice/' + name
            executable_script = name in ('setup.sh', 'src/kokoro/speak') or name.startswith('scripts/')
            yield 'app/' + path, source(path), 0o755 if executable_script else 0o644
    yield 'app/larpcode-community' + ('.exe' if windows else ''), executable, 0o755


class HashedReader:
    """Hash exactly the bytes written, including normalized line endings."""
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()

    def read(self, size):
        data = self.stream.read(size)
        self.digest.update(data)
        return data


def fill(archive, platform, executable):
    windows = platform == 'windows'
    hashes = []

    def add(name, data, mode):
        with (data.open('rb') if isinstance(data, Path) else io.BytesIO(data)) as stream:
            reader = HashedReader(stream)
            if windows:
                info = zipfile.ZipInfo(name)  # fixed date, no host metadata
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | mode) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with archive.open(info, 'w') as out:
                    for block in iter(lambda: reader.read(2**20), b''):
                        out.write(block)
            else:
                info = tarfile.TarInfo(name)
                info.mode = mode
                info.size = os.fstat(stream.fileno()).st_size if isinstance(data, Path) else len(data)
                archive.addfile(info, reader)
            if name.startswith('app/'):
                hashes.append(f'{reader.digest.hexdigest()}  {name}')

    for entry in members(platform, executable):
        add(*entry)
    end = '\r\n' if windows else '\n'
    add('SHA256SUMS.txt', (end.join(hashes) + end).encode('ascii'), 0o644)


def package(linux, windows, out):
    for binary in (linux, windows):
        if not stat.S_ISREG(binary.lstat().st_mode) or not binary.stat().st_size:
            raise ValueError(f'Expected a nonempty regular executable: {binary}')
    if linux.samefile(windows):
        raise ValueError('Provide separate Linux and Windows builds.')
    out.mkdir(parents=True, exist_ok=True)
    names = (LINUX, WINDOWS, SUMS)
    for name in names:
        if os.path.lexists(out / name):
            raise ValueError(f'Choose a fresh output folder. Already exists: {out / name}')
    with tempfile.TemporaryDirectory(dir=out, prefix='.package-') as tmp:
        stage = Path(tmp)
        with (stage / LINUX).open('wb') as raw:
            with gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0, compresslevel=6) as gz:
                with tarfile.open(fileobj=gz, mode='w', format=tarfile.USTAR_FORMAT) as archive:
                    fill(archive, 'linux', linux)
        with zipfile.ZipFile(stage / WINDOWS, 'w') as archive:
            fill(archive, 'windows', windows)
        with (stage / SUMS).open('wb') as sums:
            for name in names[:2]:
                with (stage / name).open('rb') as src:
                    reader = HashedReader(src)
                    while reader.read(2**20):
                        pass
                    sums.write(f'{reader.digest.hexdigest()}  {name}\n'.encode('ascii'))
        for name in names:
            os.link(stage / name, out / name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('linux', 'windows', 'out'):
        parser.add_argument('--' + arg, type=Path, required=True)
    args = parser.parse_args()
    try:
        package(args.linux, args.windows, args.out)
    except (ValueError, OSError, tarfile.TarError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print('Created both archives and SHA256SUMS in', args.out)
