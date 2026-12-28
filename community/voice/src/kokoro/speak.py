"""Offline Kokoro. Stdin text -> mono 22,050 Hz signed little-endian PCM."""
import argparse
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import textwrap
import unicodedata

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "model"
VOICES = sorted(p.stem for p in (MODEL / "voices").glob("*.bin"))
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--voice", choices=VOICES, default=os.getenv("KOKORO_VOICE", "af_heart"))
parser.add_argument("--speed", type=float, default=os.getenv("KOKORO_SPEED", "1.0"))
parser.add_argument("--server", action="store_true", help="One UTF-8 line per request. Each response is <uint32 byte count><PCM>.")
args = parser.parse_args()
if args.voice not in VOICES or not 0.7 <= args.speed <= 1.4:
    parser.error("Use an installed voice and a speed between 0.7 and 1.4.")
os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                  NUMEXPR_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="-1", XDG_CACHE_HOME=str(ROOT / "cache"))
import numpy as np
import onnxruntime as ort
import soxr

ACCENT = "en-gb" if args.voice.startswith("b") else "en-us"
VOCAB = json.loads((MODEL / "tokenizer.json").read_text())["model"]["vocab"]
STYLES = np.fromfile(MODEL / "voices" / (args.voice + ".bin"), dtype="<f4").reshape(-1, 1, 256)
SPEED = np.array([args.speed], dtype=np.float32)
opts = ort.SessionOptions()
opts.intra_op_num_threads = 3
opts.inter_op_num_threads = 1
opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
opts.add_session_config_entry("session.inter_op.allow_spinning", "0")
opts.log_severity_level = 3
# Use the full model on CPU. The smaller original stays available as a fallback.
try:
    SESSION = ort.InferenceSession(str(MODEL/"model.onnx"), opts, providers=["CPUExecutionProvider"])
except Exception:
    SESSION = ort.InferenceSession(str(MODEL/"model_quantized.onnx"), opts, providers=["CPUExecutionProvider"])

def normal(text):
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("–", "—")
    text = re.sub(r"<[^>]{0,1024}>", " ", text)
    text = re.sub(r"[<>\[\]{}\x00-\x1f\x7f-\x9f]", " ", text)
    # Camel case can change the stress or split "MiMo" into "my mo".
    text = re.sub(r"(?i)\blarpcode\b", "Larp Code", text)
    text = re.sub(r"(?i)\bmimo\b", "Mimo", text)
    # Separate the two s sounds in a spoken command, keeping the digits together.
    text = re.sub(r"(?i)\b(say) (?=send (?:zero|one|two|three|four|five|six|seven|eight|nine)\b)", r"\1, ", text)
    text = re.sub(r"(?<=\d)\.(\d+)", lambda m: " point " + " ".join(m[1]), text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    # Let eSpeak supply one stress pattern per initialism. Inserting a space
    # between all the letters stressed every syllable equally.
    text = re.sub(r"(?i)\b(GPU|CPU|RTX|FPS|DLSS|USB|HDMI|SSD|VRAM|AI)\b",lambda m:m[0].upper(),text)
    # eSpeak treats these particular initialisms as words. In an initialism
    # "A" is the letter, never the unstressed article.
    text = re.sub(r"\b(CLI|XeSS|XESS|DLAA|TAA|FXAA|OBS|IPS|LED)\b",
                  lambda m: " ".join({"A":"eh","I":"eye"}.get(c,c) for c in m[0].upper()), text)
    text = re.sub(r"(?i)(\d)\s*°\s*c\b", r"\1 degrees Celsius", text)
    text = re.sub(r"(?i)(\d)\s*°\s*f\b", r"\1 degrees Fahrenheit", text)
    text = re.sub(r"(?i)(\d)\s*hz\b",r"\1 hertz",text)
    text = re.sub(r"(\d)\s*%", r"\1 percent", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

def kokoro_phones(ipa):
    """Convert eSpeak's joined English sounds to Kokoro's single phoneme IDs."""
    # --ipa=3 puts ZWJ between the parts of one sound. Never combine
    # letters on opposite sides of a syllable or word boundary.
    joined = {"aɪ":"I", "aʊ":"W", "eɪ":"A", "ɔɪ":"Y", "oʊ":"O", "əʊ":"Q",
              "dʒ":"ʤ", "tʃ":"ʧ", "iə":"ɪə", "eə":"ɛː", "aɪɚ":"Iɚ"}
    def combine(match):
        sound = match[0].replace("\u200d", "")
        return joined.get(sound, sound)
    ipa = re.sub(r"[^\s\u200d](?:\u200d[^\s\u200d])+", combine, ipa)
    ipa = ipa.replace("ʔn̩", "tn").replace("ʔn","tn")
    ipa = re.sub(r"(\S)\u0329", r"ᵊ\1", ipa)
    if ACCENT == "en-us":
        # eSpeak often emits ɚ plus a linking ɹ before a vowel, even inside
        # "memory". Expanding ɚ to əɹ must not introduce a second ɹ.
        ipa = ipa.replace("ɚɹ", "ɚ")
    ipa = ipa.translate(str.maketrans({"ɚ":"əɹ", "ɐ":"ə", "r":"ɹ", "x":"k", "ç":"k",
                                        "ɬ":"l", "ʔ":"t", "ʲ":"j", "e":"A", "o":"ɔ"}))
    if ACCENT == "en-us":
        ipa = re.sub("ɜːɹ?", "ɜɹ", ipa).replace("ɪə", "iə").replace("ː", "")
        # Keep the US vowels and syllable stress used by the English model.
        for source, target in (("tˈɛmpɹɪʧəɹ", "tˈɛmpəɹəʧəɹ"),
                               ("pɹˈɑsɛsəɹ", "pɹˈɑsˌɛsəɹ"),
                               ("vˈɪdɪO", "vˈɪdiO"),
                               ("zˈiəɹO", "zˈɪɹO")):
            ipa = ipa.replace(source, target)
    return ipa

def phonemes(text):
    # Explicit punctuation gives the network rhythm and phrasing. eSpeak
    # handles pronunciation only. No SSML, audio output or shell evaluation.
    components = re.split(r'([;:,.!?—…“”"()]+)', text)
    parts = []
    for i, part in enumerate(components):
        if i % 2:
            parts.append(part)
        elif part.strip():
            # This eSpeak build consumes the last byte of a line as a terminator.
            ipa = subprocess.run(["espeak-ng", "-q", "--ipa=3", "-v", ACCENT, "--stdin"],
                                 input=(part.strip()+"\n").encode("utf-8"), stdout=subprocess.PIPE, check=True, timeout=2,
                                 cwd=ROOT).stdout.decode("utf8", "ignore").strip()
            ipa = re.sub(r"\([a-z]{2}(?:-[a-z]+)?\)", "", ipa)
            ipa = kokoro_phones(ipa)
            if parts and part[0].isspace(): parts.append(" ")
            parts.append(" ".join(ipa.split()))
    return "".join(c for c in "".join(parts) if c in VOCAB and c != "$").strip()

def batches(text):
    for paragraph in textwrap.wrap(text, width=320):
        p = phonemes(paragraph)
        if not p: continue
        for line in textwrap.wrap(p, width=505):
            if not line.endswith((".", "!", "?", "…")): line += "."
            yield [VOCAB[c] for c in line]

def trim_padding(audio):
    # Only shorten model silence at the outer edges. Preserve soft onsets,
    # consonant tails and all of the internal pauses and breaths.
    active = np.flatnonzero(np.abs(audio) >= 0.00075)
    if not active.size:
        return audio
    left = max(0, int(active[0]) - round(.09 * 22050))
    right = min(len(audio), int(active[-1]) + round(.15 * 22050) + 1)
    return audio[left:right]

def synth(text):
    text = normal(text)
    if not any(c.isalnum() for c in text): return
    for idx, tokens in enumerate(batches(text)):
        inputs = {"input_ids":np.array([[0, *tokens, 0]], dtype=np.int64),
                  "style":STYLES[len(tokens)], "speed":SPEED}
        raw = SESSION.run(None, inputs)[0].reshape(-1)
        audio = soxr.resample(raw, 24000, 22050, quality="HQ")
        if not audio.size or not np.isfinite(audio).all(): raise ValueError("Invalid waveform")
        audio = trim_padding(audio)
        if idx: yield bytes(4410)
        level = min(1.35, 0.82 / max(float(np.max(np.abs(audio))), 0.01))
        yield np.rint(audio * (32767.0 * level)).astype("<i2").tobytes()

def main():
    src, dst = sys.stdin.buffer, sys.stdout.buffer
    if args.server:
        for request in src:
            try:
                reply = b"".join(synth(request.decode("utf-8", "replace")))
            except Exception as err:
                print("Kokoro failed:", type(err).__name__, file=sys.stderr)
                reply = b""
            dst.write(struct.pack("<I",len(reply)))
            dst.write(reply)
            dst.flush()
    else:
        for chunk in synth(src.read().decode("utf-8", "replace")):
            dst.write(chunk)
            dst.flush()

if __name__ == "__main__":
    main()
