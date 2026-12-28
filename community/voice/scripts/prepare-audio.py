#!/usr/bin/env python3
"""Stage pinned public assets and build the CPU-only Linux audio helpers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen

SOURCE = Path(__file__).resolve().parents[1] / 'src'
ASSETS = json.loads((SOURCE / 'wake/audio-assets.json').read_text())
NOTICE = ('wake/docs/apache-2.0', 'wake/docs/cc-by-nc-sa-4.0', 'wake/docs/onnx-license',
          'vad/LICENSE.silero', 'stt/LICENSE.whisper.cpp', 'stt/LICENSE.whisper-model',
          'kokoro/LICENSE.model')
WORKERS = ('wake/worker', 'wake/worker-computer', 'vad/detect')


def asset_path(root, name):
    path = root / name
    if path.resolve() != path or not path.is_relative_to(root):
        raise ValueError(f'Unexpected asset path or symlink: {name}')
    return path


def verify(root):
    for name, spec in ASSETS.items():
        file = asset_path(root, name)
        if not file.is_file() or file.stat().st_size != spec['bytes']:
            raise ValueError(f'Missing or invalid asset: {name}')
        with file.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != spec['sha256']:
                raise ValueError(f'Incorrect SHA-256: {name}')


def stage(root, runtime):
    for name, spec in ASSETS.items():
        output = asset_path(root, name)
        output.parent.mkdir(parents=True, exist_ok=True)
        print(f'Preparing {name}', flush=True)
        if runtime:
            source = asset_path(runtime, name)
            if not source.is_file() or source.stat().st_size != spec['bytes']:
                raise ValueError(f'Missing or invalid asset: {name}')
            stream = source.open('rb')
        else:
            stream = urlopen(spec['url'], timeout=90)
        with stream, output.open('xb') as dst:
            digest = hashlib.sha256()
            remaining = spec['bytes']
            while block := stream.read(min(1024 * 1024, remaining + 1)):
                remaining -= len(block)
                if remaining < 0:
                    raise ValueError(f'Oversize asset: {name}')
                dst.write(block)
                digest.update(block)
            if remaining or digest.hexdigest() != spec['sha256']:
                raise ValueError(f'Incorrect size or SHA-256: {name}')
    for name in NOTICE:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / name, root / name)


def compile_workers(root, args):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp)
        env = dict(os.environ, TMPDIR=tmp)
        if not shutil.which('make') and shutil.which('ninja'):
            env.setdefault('CMAKE_GENERATOR', 'Ninja')

        def run(*command):
            subprocess.run(command, cwd=work, env=env, check=True)

        with tarfile.open(root / 'stt/v1.9.6.tar.gz') as archive:
            archive.extractall(work, filter='data')
        build = work / 'build'
        run(args.cmake, '-S', SOURCE / 'stt', '-B', build,
            '-DWHISPER_SOURCE=' + str(work / 'whisper.cpp-1.9.6'),
            '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_EXPORT_COMPILE_COMMANDS=OFF')
        run(args.cmake, '--build', build, '--target', 'transcribe', '--parallel', str(args.jobs))
        shutil.copyfile(build / 'transcribe', root / 'stt/transcribe')
        for worker in WORKERS:
            run(os.environ.get('CXX', 'c++'), '-std=c++20', '-O2', '-Wall', '-Wextra',
                '-I', root / 'wake/include', SOURCE / (worker + '.cpp'),
                '-o', root / worker, '-l:libonnxruntime.so.1')
    for name in ('kokoro/speak', 'kokoro/speak.py'):
        shutil.copyfile(SOURCE / name, root / name)
    for name in (*WORKERS, 'stt/transcribe', 'kokoro/speak'):
        (root / name).chmod(0o700)
    # Check dynamic loading only after the build tree no longer exists.
    for name in (*WORKERS, 'stt/transcribe'):
        result = subprocess.run([root / name], input=b'', stdout=subprocess.PIPE,
                                timeout=30, check=True)
        if name in WORKERS and result.stdout.strip() != b'READY':
            raise ValueError(f'Unexpected startup response: {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', type=Path, required=True, help='empty staging directory')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--from-runtime', type=Path, help='copy allowlisted assets only, offline')
    group.add_argument('--check', action='store_true', help='verify existing target assets offline')
    parser.add_argument('--assets-only', action='store_true', help='skip compilation and executables')
    parser.add_argument('--cmake', default='cmake', help='CMake executable')
    parser.add_argument('--jobs', type=int, default=3)
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        parser.error('Python 3.12 or later is required')
    if args.jobs < 1:
        parser.error('jobs must be positive')
    os.umask(0o077)
    args.target = args.target.expanduser()
    if args.target.is_symlink():
        parser.error('target cannot be a symlink')
    target = args.target.resolve()
    if args.check:
        verify(target)
        print(f'Verified {len(ASSETS)} assets')
        return
    target.mkdir(exist_ok=True, parents=True)
    if any(target.iterdir()):
        parser.error('target must be empty')
    if not args.assets_only:
        # Avoid transferring the models on a system without a compiler or CMake.
        cmake = shutil.which(args.cmake)
        if not cmake:
            parser.error('CMake not found. Install it or pass --cmake with a valid executable.')
        args.cmake = str(Path(cmake).absolute())
        if not shutil.which(os.environ.get('CXX', 'c++')):
            parser.error('C++ compiler unavailable. Set CXX to the compiler executable.')
    runtime = args.from_runtime.expanduser().resolve(strict=True) if args.from_runtime else None
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        root = Path(tmp)
        stage(root, runtime)
        if not args.assets_only:
            compile_workers(root, args)
        for folder in ('wake', 'vad', 'stt', 'kokoro'):
            (root / folder).rename(target / folder)
    print('Audio preparation complete')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f'Audio preparation failed: {error}')
