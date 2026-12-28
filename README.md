# LarpCode Echo

A terminal AI assistant for Windows and Linux. Start a chat with a free cloud model, continue it on your GPU, and check the result from your Android phone. The desktop app includes the terminal, tabs, model picker and voice controls. Install the Android companion separately.

**[Windows x64](https://github.com/clivendon/LarpCode/releases/download/echo-v1.1.1.3/LarpCode-Echo-Windows-x64.zip)** · **[Linux x64](https://github.com/clivendon/LarpCode/releases/download/echo-v1.1.1.3/LarpCode-Echo-Linux-x64.tar.gz)** · **[Android APK](https://github.com/clivendon/LarpCode/releases/download/echo-android-v0.2.0/LarpCode-Echo.apk)** · [Pocket guide (PDF)](https://github.com/clivendon/LarpCode/releases/download/echo-v1.1.1.3/LarpCode-Echo-Guide.pdf) · [Release notes and checksums](https://github.com/clivendon/LarpCode/releases/tag/echo-v1.1.1.3)

## Install the preview

| Computer | What to do |
| --- | --- |
| Windows 10 or 11, x64 | Extract the entire ZIP, double-click **Install.cmd**, then open **LarpCode Echo** in Start. You can also launch the executable in the extracted app folder. |
| Linux x64 with glibc | Extract the archive. In the folder containing the installer, run `bash install.sh`. Open **LarpCode Echo** from the application menu or run `~/.local/bin/larpcode-community`. Requires Bash and Python 3.8+. |

Choose the download for your computer above. GitHub’s automatically generated source archives are for developers. No separate LarpCode installation or administrator access is required. The desktop previews are unsigned. The Android APK is signed. Native Windows microphone and Start menu testing is pending. Follow your device’s software policy.

Already installed the Community preview? Run the new installer to update your existing profile. The launcher and storage paths still use `larpcode-community` for compatibility.

## Your first chat

1. Open **LarpCode Echo**. The first screen selects a free cloud model from the built-in catalog when available. Choose **Continue** to start. Cloud requests go online and availability depends on the provider.
2. Try **“Explain what’s in this project. Ask before making changes.”** Use **Plan** for investigation or **Build** to make changes. Review tool permissions in the terminal.
3. Want your own GPU? Start [Ollama](https://ollama.com/download), type `/local` and choose an installed model or **Download a local model**. Start with a small model that supports tools. The download asks first and can take several GB.
4. Wait for the turn and any outstanding approvals to finish. Type `/cloud` to switch back, or `/quick` to use the first local favorite from `/models`. Continue in the same chat. Use `/sessions` to return to an earlier one.

**Privacy matters when switching.** Switching to cloud can send earlier messages and tool results to that provider on the next request. The Echo cloud switch asks before moving a saved local chat online. For sensitive work, start a separate local chat and check the selected provider before sending. The local picker checks loopback Ollama and excludes known cloud tags. An unavailable local selection stays selected. Tools, plugins and connected services can still use the network.

## Keep working without leaving the chat

| Goal | Where to start |
| --- | --- |
| Reopen setup | `/setup` brings back the model, voice, phone and connections menu. |
| Dictate on Windows | Send a first message, then press **F9**, speak and review the draft before pressing Enter. [Windows controls](community/voice/addons/windows/README.md) |
| Talk hands-free on Linux | Run `~/.local/bin/larpcode-community --setup-voice`, then **F9 → Train my voice**. Open an idle chat and type `/linkvoice`. [Linux setup and requirements](community/voice/docs/install.md) |
| Improve recognition | Use **F9 → Practice my voice** on Linux or **Practice dictation** on Windows. [Training and corrections](community/voice/docs/training.md) |
| Watch progress | Open the sidebar to see tokens per second. The Linux worker can give short spoken updates for long tasks and read a summary on completion. [Voice controls](community/voice/docs/controls.md) |
| Use an Android phone | Install the [Android app](community/android/README.md), open the pairing QR on your PC and scan it inside Echo. [Pair, reconnect or revoke access](community/PHONE.md) |
| Check Gmail, Calendar or Drive | [Create your Google client](community/integrations/README.md), then use **Connect** options **2–5**. Open `/mcps` to authorize the services you chose. The preview requests read-only access. |
| Use a second GPU | [Manual device selection](community/ENGINES.md) or [optional gaming-aware routing on Linux](community/voice/docs/gpu-setup.md). The cards run independent models. |
| Carry a summary to a new chat | Optional [project checkpoints](community/projects/README.md) on Linux. Normal model switches keep your existing chat without a checkpoint. |
| Check local model behavior | The [local benchmark](community/BENCH.md) tests tool arguments, use of a tool result and a small code-review example. |

The phone app uses your PC’s server. Keep the PC awake and online. Use a private HTTPS route or opt into the internet tunnel. A paired device can run tasks with your PC account’s access. Protect the phone and keep the link off streams and screenshots. Remote access, microphone capture and Google connections start off.

## Updates and data

Install an updated Echo release over the previous one after finishing your work. The installers keep Echo chats and preferences separate from stock LarpCode. They do not migrate existing profiles, accounts or recordings. A project’s own configuration can still apply when you open it. See [Linux upgrade and rollback](community/install/linux/README.md) or [Windows setup](community/install/windows/README.md).

Model weights, personal profiles, API credentials and private model collections are excluded. Voice downloads are separate and have their own [licenses](community/voice/docs/audio-assets.md), including noncommercial wake models. Read [voice privacy](community/voice/SECURITY.md) before enabling hands-free actions.

## Development

This is an independent fork of [Tazmyan/LarpCode v1.1.1](https://github.com/Tazmyan/LarpCode/tree/v1.1.1), built on OpenCode. The [build guide](community/BUILD.md) covers source builds and packaging. Upstream packaging scripts target upstream distributions. Use the Echo instructions above for this fork. See [license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
