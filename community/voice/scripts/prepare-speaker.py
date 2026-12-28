#!/usr/bin/env python3
"""Install checksum-pinned CPU speaker matching into a private app directory."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/"
       "speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx")
SHA256 = "6928c40c3b5c695352998c261cb6f2250c4e52a991e324c0f63c2e10fe7c31f8"
# PyPI 2.0.4 wheels for x86_64 and aarch64 Linux, CPython 3.10 through 3.15.
PINS = {
    "sherpa-onnx": (
        "632fd9867cc35c6fe2541574659b0377313769f0db1804286491b4501c55a36e",
        "d0616a24687c14d0e0edeb8345f16744065b6f5aa5cd5ddbb6c09ccf19e51177",
        "54bc9210a9b0c2a9d5aae54c2e5bccd0459709ecb2aae71c76bcf9f62b8733ff",
        "7f7c2a8ba13506d3a0ac149939b5da541857c165d5df0c501db80d997df96a0f",
        "8ec2a24f41c9a7d2f0d46ceb063d2d79e001bd395b1268f748b47f3bafa1589a",
        "7b36dccf08068325026bd5424213c531620a2439b0e3486d8846e21a024d7210",
        "e6d37cbc0c68f944e22dd920b26dcabf7a83c395ed05d99165c06ab8c1fc83e8",
        "95bdde099e4dceb73d8579ee4a3840d0493522434345b80408f12cd1e2137079",
        "4b624339ed3d98a72b76625d4dfde0743b191812e581227bbafb3301e6afad2a",
        "2995513aec4686ff2f47b50550a08455120543bf7093abdf69c0dc2aa13da901",
        "3a9d8d0beb9a38f93e785928a5a94564fc368cc20be41696e0bc556b730cda53",
        "2db83d51ffa329c96d5d8bfafcb75b8a09ad6867dc106f33c43198b2a9460d0b",
    ),
    "sherpa-onnx-core": (
        "a3660eb06de68740740877fc9362ef871f2ea37f9bc4b9daf1b6309f5ede54a0",
        "085a997fd0d12f1b0dcc98c72dfeed8127be31d88399fb28122c524cb4585698",
    ),
}


def verify_model(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != SHA256:
        raise ValueError("Speaker model SHA-256 mismatch.")


def prepare(target):
    root = target.expanduser().resolve() / "identity"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise ValueError("Use a private, user-owned identity directory with permissions 0700.")
    model = root / "wespeaker.onnx"
    lib = root / "lib"
    if model.is_symlink() or lib.is_symlink():
        raise ValueError("Expected regular installation paths inside identity.")
    if model.exists():
        verify_model(model)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        work = Path(temp)
        if not model.exists():
            staged = work / model.name
            with urlopen(URL, timeout=90) as response, staged.open("xb") as out:
                for chunk in iter(lambda: response.read(1024 * 1024), b""):
                    out.write(chunk)
                    if out.tell() > 32 * 1024 * 1024:
                        raise ValueError("Unexpected speaker model size.")
            verify_model(staged)
            staged.replace(model)
        requirements = work / "requirements.txt"
        requirements.write_text("".join(
            name + "==2.0.4 " + " ".join("--hash=sha256:" + h for h in hashes) + "\n"
            for name, hashes in PINS.items()
        ))
        stage = work / "lib"
        subprocess.run([
            sys.executable, "-IB", "-m", "pip", "--isolated", "--disable-pip-version-check",
            "install", "--index-url", "https://pypi.org/simple", "--no-cache-dir", "--no-compile",
            "--only-binary=:all:", "--no-deps", "--require-hashes", "--target", str(stage),
            "-r", str(requirements),
        ], check=True)
        subprocess.run([sys.executable, "-IB", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
import sherpa_onnx as sr
cfg = sr.SpeakerEmbeddingExtractorConfig(model=sys.argv[2], provider='cpu', num_threads=2)
if not cfg.validate() or sr.SpeakerEmbeddingExtractor(cfg).dim != 256:
    raise SystemExit('Unable to initialize the speaker model')
""", str(stage), str(model)], check=True)
        if lib.exists():
            lib.rename(work / "previous")
        try:
            stage.rename(lib)
        except OSError:
            if (work / "previous").exists():
                (work / "previous").rename(lib)
            raise
    print("CPU speaker matching installed. No microphone was opened.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="Installation directory containing engine.py")
    os.umask(0o077)
    try:
        prepare(parser.parse_args().target)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Speaker setup failed. {error}") from None
