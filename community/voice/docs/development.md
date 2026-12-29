# Development and source releases

## Where changes belong

| Component | Responsibility |
| --- | --- |
| `plugin/tui.tsx` | Footer, F9 controls, chat selection and the training dialog |
| `src/service.py` | User service, per-user socket and short-lived status |
| `src/engine.py`, `src/speech.py` | Capture, wake detection, transcription, local answers and checked headphone playback |
| `src/app_usage.py` | On-demand process and device readings, rankings and follow-ups |
| `src/train.py`, `src/speaker_match.py` | In-memory recordings, enrollment, practice, held-out scoring and profile updates |
| `src/voice_result.py` | Short spoken overviews and process-check descriptions bound to tool calls |
| `src/handsfree.py`, `src/larp_link.py` | Dictation, permission readback, confirmation and authenticated loopback communication |
| `src/wake`, `src/vad`, `src/stt`, `src/kokoro` | Audio workers and notices |
| `scripts` | Asset provisioning, staging, installation, smoke tests and source checks |

The terminal starts training as a subprocess. It exchanges line-delimited events and explicit record, save or cancel commands. The regular mic worker uses a separate Unix socket. Keep actions tied to the linked chat and the current permission. Never interpret a model reply as a spoken confirmation.

Windows testing uses Node 22.13 or newer to exercise the terminal and speech interface with simulated devices. The [Windows instructions](../addons/windows/README.md) include the hardware checks. Use the Nightfall Cortex packaging steps for distribution.

## Test without a microphone

Install the dependencies from `requirements.txt` in a development virtual environment. Run from `community/voice`.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s addons/auto -v
```

The tests use temporary profiles, fake service responses and mocked hardware calls. They cover retraining, save and resume, confirmation handling, clock answers, game logs and RGB selection. They do not require a GPU, paid model, live session or microphone.

For a runtime test, follow [installation](install.md) through the check step. For a temporary target, use an empty private directory and supply `--target "$TARGET"` to the audio, stage and check commands. Skip activation. Run the following in the staged environment.

```sh
"$TARGET/.venv/bin/python" -IB scripts/smoke.py "$TARGET" --full
```

This renders and transcribes a clock request, runs all 30 training lines with synthesized speech and tries a confirmation spoken by another synthetic voice. It cannot establish real-world accuracy. For a manual check, use a test account, verify mic start and pause, save and resume training, inspect scores, change a linked chat during a pending draft and confirm the stale draft stays unsent.

## Packaging

Follow the [Nightfall Cortex build guide](../../BUILD.md). Never publish a runtime directory, trained voice data, credentials or personal configuration.
