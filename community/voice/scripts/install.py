#!/usr/bin/env python3
"""Install the optional Linux speech worker for the integrated Community terminal."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME') or HOME / '.config')
TARGET = HOME / '.local/share/larpcode-voice'
UNIT = CONFIG / 'systemd/user/larpcode-voice.service'
BINARY = HOME / '.local/opt/larpcode-community/current/larpcode-community'
SOURCE = ('app_usage', 'configuration', 'cpu_status', 'engine', 'forget_voice', 'handsfree',
          'larp_link', 'link_chat', 'local_clock', 'pengvin_report', 'rgb_control', 'service',
          'speaker_match', 'speech', 'standby', 'train', 'training_result', 'voice_result')
COMMANDS = ('pactl', 'parec', 'pw-dump', 'pw-play', 'pw-link', 'stdbuf', 'espeak-ng', 'systemctl')
DEVICES = {'microphone': ('sources', 'alsa_input.'), 'headphones': ('sinks', 'alsa_output.')}


def check_location(target):
    if target == ROOT or ROOT in target.parents or target.resolve() != target:
        raise ValueError('Use a private runtime outside the checkout without symbolic links.')
    if target.exists() and (not target.is_dir() or target.stat().st_uid != os.getuid()
                            or target.stat().st_mode & 0o077):
        raise ValueError('The runtime must be a private directory owned by the current user (0700).')


def stage(target, settings=None):
    check_location(target)
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in SOURCE:
        src = ROOT / 'src' / (name + '.py')
        dst = target / src.name
        if dst.is_symlink():
            raise ValueError('Unexpected runtime symlink.')
        if dst.exists() and dst.read_bytes() == src.read_bytes():
            continue
        if dst.exists():
            raise ValueError(f'{dst.name} already exists. Leave the existing runtime in place.')
        with dst.open('xb') as f:
            f.write(src.read_bytes())
    cfg = target / 'settings.json'
    if cfg.is_symlink():
        raise ValueError('Unexpected settings link.')
    if not cfg.exists():
        with cfg.open('xb') as f:
            f.write((ROOT / 'settings.example.json').read_bytes() if settings is None else
                    (json.dumps(settings, indent=2) + '\n').encode())


def devices(field):
    kind, prefix = DEVICES[field]
    raw = subprocess.check_output(['pactl', '-f', 'json', 'list', kind], timeout=5)
    options = {}
    for device in json.loads(raw):
        name = device['name']
        if name.startswith(prefix) and name.isprintable() and not name.endswith('.monitor'):
            desc = str(device.get('description') or '')
            options[name] = ''.join(c for c in desc if c.isprintable())[:90]
    if not options:
        raise ValueError(f'No physical {field} found. Connect the device and check PipeWire.')
    return options


def choose(field, options):
    print(f'\nChoose your {field}.')
    for i, (name, desc) in enumerate(options.items(), 1):
        print(f'  {i}. {desc}  [{name}]')
    while True:
        value = input('Number or exact name (q to cancel): ').strip()
        if value == 'q':
            raise SystemExit('Cancelled. No installation started.')
        if value in options:
            return value
        if value.isdecimal() and len(value) < 5 and 1 <= int(value) <= len(options):
            return list(options)[int(value)-1]
        print('Select a device shown above.')


def primary_port():
    profile = CONFIG / 'larpcode-community/local-engines.json'
    if not profile.exists():
        return 11434
    data = json.loads(profile.read_text())
    if isinstance(data, list) and data and isinstance(data[0], dict):
        port = data[0].get('port')
        if type(port) is int and 1024 <= port <= 65535:
            return port
    raise ValueError('Check local-engines.json before setting up voice.')


def model_info(endpoint, body=None):
    conn = http.client.HTTPConnection('127.0.0.1', primary_port(), timeout=4)
    try:
        conn.request('GET' if body is None else 'POST', '/api/' + endpoint,
                     None if body is None else json.dumps(body), {'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status == 200:
            info = json.loads(response.read(2**20))
            if isinstance(info, dict):
                return info
    except (http.client.HTTPException, OSError, ValueError):
        pass
    finally:
        conn.close()
    return {}


def local_model(tag):
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}', tag) or 'cloud' in tag.casefold():
        return False
    rows = model_info('tags').get('models')
    if not isinstance(rows, list):
        return False
    matches = [r for r in rows if isinstance(r, dict) and r.get('model') == tag]
    if len(matches) != 1 or matches[0].get('remote_host') or matches[0].get('remote_model'):
        return False
    info = model_info('show', {'model': tag})
    caps = info.get('capabilities')
    return (not info.get('remote_host') and not info.get('remote_model')
            and isinstance(caps, list) and 'completion' in caps)


def configure(binary):
    cfg = json.loads((ROOT / 'settings.example.json').read_text())
    for field in DEVICES:
        cfg[field] = choose(field, devices(field))
    print(f'Optional local chat uses Ollama at 127.0.0.1:{primary_port()}. Leave blank to skip.')
    while True:
        tag = input('Installed model tag (for example qwen3:4b): ').strip()
        if not tag or local_model(tag):
            break
        print('Could not verify this local chat model. Enter the exact installed tag or leave blank.')
    cfg.update(larpcode_binary=str(binary), workspace=str(HOME / 'Documents/LarpCode Community Workspace'),
               service_config=str(CONFIG / 'larpcode-community/service-community.json'),
               local_provider='ollama', local_model=tag, ollama_model=tag, ollama_port=primary_port(),
               quick_diagnostics=False)
    return cfg


def check_tools(build=False):
    required = list(COMMANDS)
    if build:
        required.extend(('cmake', 'ffmpeg', os.environ.get('CXX', 'c++')))
        if not (shutil.which('make') or shutil.which('ninja')):
            required.append('make or ninja')
    missing = [name for name in required if not shutil.which(name)]
    if missing:
        raise ValueError('Missing tools: ' + ', '.join(missing) + '. See docs/install.md.')


def preflight(target):
    check_location(target)
    cfg = json.loads((target / 'settings.json').read_text())
    check_tools()
    for field in DEVICES:
        if cfg[field] not in devices(field):
            raise ValueError('Select a physical ' + field + ' in settings.json.')
    for rel in ('wake/worker', 'wake/worker-computer', 'vad/detect', 'stt/transcribe',
                'kokoro/speak', '.venv/bin/python'):
        if not os.access(target / rel, os.X_OK):
            raise ValueError('Missing ' + rel)
    subprocess.run([target / '.venv/bin/python', '-IB', '-c',
                    'import sys;sys.path.insert(0,sys.argv[1]);import engine,handsfree,speech,train,'
                    'speaker_match,soxr,onnxruntime;assert speaker_match.available()', str(target)], check=True)
    subprocess.run([sys.executable, '-IB', ROOT / 'scripts/prepare-audio.py',
                    '--target', target, '--check'], check=True)
    print('Voice device and runtime checks passed.')


def check_conflicts():
    if not CONFIG.is_absolute() or UNIT.resolve() != UNIT:
        raise ValueError('Use an absolute, non-redirected user config directory.')
    for base in {CONFIG, HOME / '.config'}:
        for name in ('larpvoice', 'larpcode-voice'):
            for path in (base / 'systemd/user' / (name + '.service'), base / 'opencode/plugins' / name):
                if os.path.lexists(path):
                    raise ValueError('An existing voice installation was found. Leave it in place.')
    units = subprocess.check_output(['systemctl', '--user', 'list-unit-files', '--no-legend', '--no-pager',
                                     '--type=service'], timeout=8)
    if any(row.split() and row.split()[0] in (b'larpvoice.service', b'larpcode-voice.service')
           for row in units.splitlines()):
        raise ValueError('An existing user voice service was found. Leave it in place.')


def build_audio(target):
    python = target / '.venv/bin/python'
    subprocess.run([sys.executable, '-IB', '-m', 'venv', target / '.venv'], check=True)
    subprocess.run([python, '-IB', '-m', 'pip', '--isolated', '--disable-pip-version-check', 'install',
                    '--index-url', 'https://pypi.org/simple', '--only-binary=:all:', '--no-cache-dir',
                    '-r', ROOT / 'requirements.txt'], check=True)
    env = dict(os.environ)
    # Linux ONNX wheels normally ship a versioned CPU library. Expose it to
    # the local linker and record its runtime search path for F9 and systemd.
    libs = list((target / '.venv/lib').glob('python*/site-packages/onnxruntime/capi/libonnxruntime.so.1.*'))
    if len(libs) == 1:
        libdir = target / 'lib'
        libdir.mkdir()
        (libdir / 'libonnxruntime.so.1').symlink_to(libs[0])
        for key in ('LIBRARY_PATH', 'LD_RUN_PATH'):
            env[key] = str(libdir) + (os.pathsep + env[key] if env.get(key) else '')
    with tempfile.TemporaryDirectory(dir=target) as stage_dir:
        subprocess.run([sys.executable, '-IB', ROOT / 'scripts/prepare-audio.py',
                        '--target', stage_dir], env=env, check=True)
        for name in ('wake', 'vad', 'stt', 'kokoro'):
            (Path(stage_dir) / name).rename(target / name)


def activate(target):
    if target != TARGET:
        raise ValueError('Only the default runtime can be activated.')
    check_conflicts()
    preflight(target)
    # F9 is part of the binary. Never copy plugins into the stock host.
    unit = (ROOT / 'plugin/larpcode-voice.service').read_bytes()
    UNIT.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with UNIT.open('xb') as f:
        f.write(unit)
    try:
        subprocess.run(['systemctl', '--user', 'daemon-reload'], timeout=15, check=True)
    except BaseException:
        if not UNIT.is_symlink() and UNIT.read_bytes() == unit:
            UNIT.unlink()
        raise
    print('Voice is installed. The mic is off. Open LarpCode Community and press F9 to train.')


def setup(target):
    if target != TARGET or os.geteuid() == 0:
        raise ValueError('Use the default runtime as your normal desktop user.')
    if sys.version_info < (3, 12):
        raise ValueError('Use Python 3.12 or newer with venv and pip.')
    check_location(target)
    if os.path.lexists(target):
        raise ValueError(f'Voice runtime already exists: {target}. Use --setup-voice --check to inspect it.')
    binary = BINARY if BINARY.is_file() else ROOT.parent.parent / 'larpcode-community'
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError('Install the LarpCode Community terminal first.')
    check_tools(build=True)
    check_conflicts()
    print('Optional Linux voice setup. The mic stays off. No current settings will be changed.')
    print('Downloads about 559 MiB of audio assets plus Python and speaker packages. Allow extra build space.')
    print('The wake models have noncommercial terms. See docs/audio-assets.md.')
    if input('Continue? [y/N] ').strip().casefold() not in ('y', 'yes'):
        raise SystemExit('Cancelled. No installation started.')
    cfg = configure(binary)
    target.mkdir(mode=0o700, parents=True)
    owner = target.stat()
    try:
        build_audio(target)
        stage(target, cfg)
        python = target / '.venv/bin/python'
        subprocess.run([python, '-IB', ROOT / 'scripts/prepare-speaker.py', target], check=True)
        subprocess.run([python, '-IB', ROOT / 'scripts/smoke.py', target], check=True)
        Path(cfg['workspace']).mkdir(mode=0o700, parents=True, exist_ok=True)
        activate(target)
    except BaseException:
        # Remove only this invocation's fresh, unfinished runtime.
        if (not os.path.lexists(UNIT) and target.exists() and os.path.samestat(owner, target.lstat())
                and not (target / 'identity/profile.json').exists()):
            shutil.rmtree(target)
        raise


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--target', type=Path, default=TARGET)
    group = parser.add_mutually_exclusive_group(required=True)
    for flag in ('stage', 'check', 'activate', 'setup'):
        group.add_argument('--' + flag, action='store_true')
    args = parser.parse_args()
    target = args.target.expanduser().absolute()
    try:
        if args.stage:
            stage(target)
        elif args.setup:
            setup(target)
        elif args.check:
            preflight(target)
        else:
            activate(target)
    except (EOFError, KeyboardInterrupt):
        raise SystemExit('Setup cancelled. No microphone was started.') from None
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
