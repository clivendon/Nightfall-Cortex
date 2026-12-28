# Local audio workers

The repository contains worker source, license notices and a [manifest](../src/wake/audio-assets.json) with exact byte counts, SHA-256 digests and upstream URLs. The four workers run on CPU. They use pipes for audio and never open a microphone or a playback device. No user profile, recording, compiled executable or model is part of the source release.

## Build the workers

Use Linux with Python 3.12 or later, CMake 3.18 or later, Make or Ninja, a C++20 compiler, and the system ONNX Runtime CPU shared library `libonnxruntime.so.1` supporting API 22. The headers come from version 1.22.2. Ensure eSpeak NG is on `PATH`. The Python package for ONNX Runtime is a separate dependency of speech synthesis.

Run the following from the repository root. Choose a new private staging location outside the checkout. The audio step comes first because it refuses to modify a populated directory. The 23 downloads total about 559 MiB. Allow additional space for compilation and Python dependencies.

```sh
stage=$(mktemp -d)
python3 -IB scripts/prepare-audio.py --target "$stage"
python3 -IB scripts/prepare-audio.py --target "$stage" --check
python3 -m venv "$stage/.venv"
"$stage/.venv/bin/python" -m pip install numpy onnxruntime soxr
```

The last two commands are only needed if the main installer does not provide the speech environment. Create a virtual environment in its final location. The `kokoro/speak` launcher prefers `.venv/bin/python` in the runtime root, then uses `python3` from `PATH`. Its interpreter uses isolated mode, so dependencies must be installed in that interpreter's environment. Tested with NumPy 2.4.6, ONNX Runtime 1.32.0 and Python SoXR 1.2.0.

Set `CXX` to choose a compiler. Pass `--cmake` followed by the CMake executable to override the system command. The default build runs three jobs. Use `--jobs 1` for a smaller build load. Compilation uses local CPU features, so build on the intended machine. The script checks native worker startup after removing the temporary build tree. It does not start a service.

## Offline staging

Given a compatible runtime or an asset cache containing every file in the manifest, use a separate empty destination. Set `AUDIO_SOURCE` to that local directory explicitly.

```sh
stage=$(mktemp -d)
python3 -IB scripts/prepare-audio.py --target "$stage" --from-runtime "$AUDIO_SOURCE"
python3 -IB scripts/prepare-audio.py --target "$stage" --check
```

The offline path copies only manifest entries, rejects symlinks inside the source and verifies every size and digest. It never imports existing executables, settings or personal data. Missing files fail immediately without a network fallback. Add `--assets-only` to either preparation command to make a cache without compiling. Use that cache with `--from-runtime` and a fresh destination later. The read-only `--check` verifies the 23 public assets, excluding locally built executables. The compiler, native libraries and Python dependencies must already be available for a fully offline installation.

A silent smoke test uses only generated speech in memory. Run after installing the speech dependencies. FFmpeg is required for the conversion in this example.

```sh
printf '%s\n' 'What time is it?' | "$stage/kokoro/speak" |
  ffmpeg -nostdin -v error -f s16le -ar 22050 -ac 1 -i pipe:0 -f s16le -ar 16000 pipe:1 |
  "$stage/stt/transcribe"
```

## Model provenance and licenses

- Both wake detectors rely on [openWakeWord v0.5.1](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) mel and embedding models. Hey Jarvis also uses its classifier. The project publishes its pretrained models under [CC BY-NC-SA 4.0](../src/wake/docs/cc-by-nc-sa-4.0). **Treat both wake paths as noncommercial.** The [Hey Computer classifier from SpeechKit](https://huggingface.co/Soulcreek2/speechkit-wakeword-models/tree/99f1ff81be221c2db0ccdeeb307e622e302b45d9) and openWakeWord source use [Apache 2.0](../src/wake/docs/apache-2.0). Credit to Soulcreek2, David Scripka, openWakeWord contributors and the original Google speech embedding work.
- [Microsoft ONNX Runtime](https://github.com/microsoft/onnxruntime/tree/v1.22.2/include/onnxruntime/core/session) headers carry the [MIT license](../src/wake/docs/onnx-license). [Silero VAD](https://github.com/snakers4/silero-vad/tree/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01) supplies the [MIT-licensed](../src/vad/LICENSE.silero) 16 kHz opset 15 model.
- [whisper.cpp v1.9.6](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6) and the [English base model](https://huggingface.co/ggerganov/whisper.cpp/tree/5359861c739e955e79d9a303bcbc70fb988958b1) have separate MIT notices for [the engine](../src/stt/LICENSE.whisper.cpp) and [OpenAI's model](../src/stt/LICENSE.whisper-model).
- [ONNX Community's conversion](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/tree/1939ad2a8e416c0acfeecc08a694d14ef25f2231) of [Kokoro 82M](https://huggingface.co/hexgrad/Kokoro-82M) supplies the [Apache 2.0](../src/kokoro/LICENSE.model) full and quantized models, tokenizer and nine English voices. Heart is the default. The quantized version is used only if initialization of the full model fails.
