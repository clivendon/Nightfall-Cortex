# Voice in Nightfall Cortex

These instructions cover the **experimental Nightfall Cortex 1.1.28** desktop release.

Nightfall is the assistant. On Linux, use the wake phrase shown under **F9**. Renaming the assistant does not change your wake phrase or reset your voice profile.

The [desktop release](https://github.com/clivendon/Nightfall-Cortex/releases/tag/nightfall-v1.1.29) includes voice controls in the terminal. Windows uses installed speech components. Linux offers a separate opt-in speech worker. Neither needs a dedicated GPU for microphone processing.

| | Windows 10 and 11 (64-bit) | Linux with PipeWire |
| --- | --- | --- |
| Talk | Press **F9** to open the voice menu | Say **Hey Computer** or use **F9** for controls |
| Review | Edit the draft, then press Enter to send | Listen to the readback and confirm |
| Personalize | Dictation practice and name corrections | Speaker enrollment, guided practice and word corrections |
| Permissions | Review on screen | On-screen prompts and supported one-time voice decisions |

## First session on Windows

1. Open **Nightfall Cortex** from Start.
2. Type **/voice** and test your default headphones and microphone. The tests stay out of your chat.
3. Send a typed message to the model you want. Once it answers, press **F9**, choose **Ask now**, wait for **Listening**, and speak. Check the saved agent and provider, then press **Enter** to send or **Esc** to discard.

The Windows plugin uses installed Windows speech components. Real Windows microphone and speaker testing is still pending. See [setup, practice and removal](addons/windows/README.md).

## Choose a Linux setup

| What you have | Start here |
| --- | --- |
| A computer for speech and an existing Nightfall Cortex chat | [Install Voice](docs/install.md). Speech runs on CPU. |
| One NVIDIA GPU | [Run a single local assistant](docs/gpu-setup.md#one-gpu). Use it for chat and code. |
| Two NVIDIA GPUs | [Set up Auto](docs/gpu-setup.md#two-gpus). Keep the assistant on one card and use the other for coding when available. |

See the [release checklist](docs/release-plan.md) for hardware testing.

## First session on Linux

1. [Prepare the runtime](docs/install.md) on a PipeWire desktop. Activation leaves the mic off.
2. In Nightfall Cortex press **F9 → Train my voice**. Press **Enter**, wait for **Listening**, then read the line. **S** saves progress after the first three lines and starts the mic.
3. Say **“Hey Computer”**, wait for the chime and ask **“What time is it?”** This checks the local speech path without a language model.
4. Finish the 30 lines and open **F9 → My training results**. The last ten prompts compare your original and trained profiles on speech excluded from training.
5. For tasks, open a saved, idle Nightfall Cortex chat and type `/linkvoice`. Say **“My game just closed. Can you check what happened?”** Listen to the destination and text before confirming. The assistant speaks a short overview when the linked chat finishes, including when you typed the request. The complete answer stays in the terminal.
6. For hands-free replies, choose **F9 → Follow-up time → 15 seconds** or say the wake phrase again. Check the action and four digits above the prompt. Say the digits separately to approve once or say **“Reject number”** followed by the digits to deny. A code lasts five minutes. If you start a denial and pause, the code can only be used to reject. **“Cancel”** discards a draft or leaves a tool request undecided.

**To stop listening, use F9 → Pause microphone.** Closing the terminal alone can leave the worker running.

After enrollment, use **F9 → Practice my voice** for a shorter round. Compare your current profile with six new examples on six separate recordings before choosing whether to save.

## Related features

- [Generation speed](addons/speed/README.md) shows live and completed tokens per second beside your context usage.
- [Automatic local routing](addons/auto/README.md) assigns coding work and routine requests to two independently configured NVIDIA GPUs. The portable add-on keeps its model calls local.

The speed display is built in. Automatic GPU routing is optional.

## Guide

| Goal | Where to look |
| --- | --- |
| Install or remove the extension | [Linux setup](docs/install.md) |
| Use the mic, dictation and approvals | [Controls and examples](docs/controls.md) |
| Improve voice matching or erase a profile | [Training and results](docs/training.md) |
| Configure a game log or OpenRGB devices | [Optional integrations](docs/optional-integrations.md) |
| Build workers or check model terms | [Audio sources and licenses](docs/audio-assets.md) |
| Understand what leaves the machine | [Privacy and security](SECURITY.md) |
| Run tests and prepare a source release | [Development](docs/development.md) |

## Feedback

[Report a reproducible problem](https://github.com/clivendon/Nightfall-Relay/issues) with your operating system, Nightfall Cortex version and steps using dummy text. Keep recordings, transcripts, profiles, credentials and full logs private. See [security guidance](SECURITY.md) for sensitive reports.

## What runs locally on Linux

The wake detector, voice activity detector, speaker check, English speech recognition and voice synthesis run on CPU. Clock and supported CPU readings work offline. After enrollment you can also ask which app is using the most RAM, CPU or NVIDIA video memory.

By default you hear a readback and confirm before an open-ended request goes to a linked chat. The optional `quick_diagnostics` setting can skip that step for some requests in the dedicated local Voice chat. A linked Nightfall Cortex chat uses its own model, tools and permissions. **Confirming a message to a cloud chat can send its text online.** When unlinked, an optional loopback Ollama server handles conversation directly.

Preserve upstream notices. Both wake options use pretrained components under CC BY-NC-SA 4.0. Review the [asset-specific terms](docs/audio-assets.md#model-provenance-and-licenses) before distributing or using models.
