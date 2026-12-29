# Optional Linux voice setup

The Nightfall Cortex terminal includes the F9 controls. Install its speech worker only if you want voice input and replies. Setup runs as your desktop user. It leaves the microphone off and keeps existing voice installations in place.

## Before you start

- Use Linux x86-64 with a systemd user session, PipeWire and its PulseAudio compatibility service. Connect a physical ALSA microphone and headphones.
- Install Python 3.12 or newer with venv and pip, C++20 tools, CMake, Make or Ninja, FFmpeg and eSpeak NG. Setup also checks for `parec`, `pactl`, `pw-dump`, `pw-play`, `pw-link`, `stdbuf` and `systemctl`. The worker uses standard system paths.
- Allow space for about 559 MiB of [audio assets](audio-assets.md), Python wheels, a [speaker model](training.md#prepare-the-local-model) and temporary build files. Some wake models have noncommercial terms. Setup uses the CPU ONNX Runtime from the Python wheel when available. Otherwise the linker needs `libonnxruntime.so.1` with API 22.
- Optional local chat uses an existing Ollama model on `127.0.0.1:11434`. Run `ollama list` to find the exact installed tag. Setup never installs a chat model.

## Install and train

Run this in a terminal after installing Nightfall Cortex.

```sh
~/.local/bin/larpcode-community --setup-voice
```

1. Confirm the downloads and select your microphone and headphones by number. Check the physical headphone port in the desktop mixer. A speaker jack can share the same device name. Setup leaves system audio defaults untouched.
2. Enter an installed local chat tag or press Enter to skip. Setup checks the tag and chat support with the local Ollama server. Without a model you can still train, use local commands and link an existing saved chat. Check its provider before sending any private text.
3. Wait for the synthetic speech test and device checks. Setup installs a user service without starting or enabling it. Open **Nightfall Cortex**, press **F9** and follow the [training guide](training.md). See [hands-free controls](controls.md) for linking and microphone controls.

## Verify or troubleshoot

```sh
~/.local/bin/larpcode-community --setup-voice --check
```

This checks the selected devices, installed Python dependencies, CPU speaker model and audio assets offline. It leaves the microphone off. If setup detects a previous voice installation, it stops before downloading. Keep that installation in place until you have reviewed its private data.

- **Changed devices** — Pause the microphone and update `microphone` and `headphones` in `~/.local/share/larpcode-voice/settings.json`. Choose a physical `alsa_input.` source and `alsa_output.` sink with `pactl list short sources` and `pactl list short sinks`. Run the check again.
- **Link failed** — Open the Nightfall Cortex terminal, finish the active turn and resolve pending permissions. The worker uses the installed Nightfall Cortex binary, the workspace `~/Documents/LarpCode Echo Workspace` and `$XDG_CONFIG_HOME/larpcode-community/service-community.json`. The config root defaults to `~/.config`. To add a local model later, set `local_model` and `ollama_model` to the same installed tag and keep `local_provider` set to `ollama`.
- **No sound** — Check the headphone port and use **F9 → Test speaking voice**. Monitor taps or uncertain routing can block playback. Use **Last voice response** to read the text.

## Stop or remove

To stop the microphone even with the terminal closed, run `systemctl --user stop larpcode-voice.service`. To erase your enrollment, use **F9 → Forget my voice** before removal.

Close Nightfall Cortex, stop the service, remove only the user unit installed by this setup at `$XDG_CONFIG_HOME/systemd/user/larpcode-voice.service` and run `systemctl --user daemon-reload`. Review `~/.local/share/larpcode-voice` before deleting it. It contains your private voice profile, settings and models. The workspace can contain your own projects. There is no separate terminal plugin to remove.
