<p align="center"><img src="community/brand/sable-relay.png" width="108" alt=""></p>

<h1 align="center">Sable Relay</h1>

<p align="center"><strong>A free AI assistant for your PC and Android phone.</strong><br>Start a task on your computer, check on it from your phone, and tell Sable what to do next.</p>

## Start here

**Choose your computer first.** Click Windows or Linux below. Your browser will download the installer archive. You can skip the green Code button, GitHub sign-in and the source files above.

<p align="center">
<a href="https://github.com/clivendon/Sable-Relay/releases/download/sable-v1.1.6/Sable-Relay-Windows-x64.zip"><img src="community/brand/download-windows.svg" alt="Download for Windows" width="255"></a>
<a href="https://github.com/clivendon/Sable-Relay/releases/download/sable-v1.1.6/Sable-Relay-Linux-x64.tar.gz"><img src="community/brand/download-linux.svg" alt="Download for Linux" width="255"></a>
<a href="https://github.com/clivendon/Sable-Relay/releases/download/sable-android-v0.2.14/Sable-Relay.apk"><img src="community/brand/download-android.svg" alt="Get the experimental Android app" width="255"></a>
</p>

### Windows 10 or 11

1. Open **Downloads**. Right-click **Sable-Relay-Windows-x64.zip** and choose **Extract All → Extract**.
2. Open the new folder. Double-click **Install.cmd**. Windows may show the file as **Install**. Press **Y** then **Enter** for a desktop shortcut, or just **Enter** to skip it.
3. When setup says **Installed**, open the Start menu and choose **Sable Relay**. The separate **Sable Relay Connect** shortcut is for pairing and account setup.

[Windows help](community/install/windows/README.md) · [Send your first message](#send-your-first-message)

### Linux

1. Extract **Sable-Relay-Linux-x64.tar.gz**. Open the folder containing **install.sh**.
2. Right-click an empty space in that folder, choose **Open Terminal Here** and run `bash install.sh`.
3. Open **Sable Relay** from the application menu. You can also run `~/.local/bin/larpcode-community`.

[Linux help](community/install/linux/README.md) · Requires 64-bit x86 Linux with glibc, Bash and Python 3.8 or later.

## Send your first message

You can type immediately after choosing a model. The microphone, phone setup and developer tools are optional.

1. Use the **arrow keys** to highlight **Choose a free cloud model** and press **Enter**. Pick a model labeled **OpenCode · free** if available. Already at a chat prompt? Type `/cloud` and press **Enter**.
2. Type **Give me three ideas for a ten-minute dinner** and press **Enter**. Once you see a reply, setup is complete. You can stop here.
3. To reopen a chat, type `/sessions`. To revisit setup, type `/setup`.

Sable Relay requires no subscription. Cloud providers set their own prices, limits and sign-in requirements. If the list is empty or you hit a free usage limit (error 429), wait for the limit to reset or follow the local setup below. Once the turn ends, use `/local` in the same chat and ask Sable to continue from the last completed step.

## Run a model on your PC

This step is optional. Install and start [Ollama](https://ollama.com/download). In Sable, choose **Set up local models** or type `/local` in chat. Select **Download a local model** and choose **Qwen 3 · 4B** for a first download of about 2.5 GB. After the download, select the model and try a message.

[Choose a model](community/MODELS.md) · [Set up two GPUs](community/MODELS.md#set-up-two-devices)

To switch models, wait for the current task to finish and resolve any pending requests. Type `/local` or `/cloud` in the same chat.

> **Check the destination before sending.** A cloud provider can receive earlier messages, attachments and tool results. Keep private work in a separate local chat. Tools and integrations can still use the internet.

## Get a second opinion with Sable Swarm

Type **/swarm** on your computer. Choose **Local only**, **Local + cloud** or **Cloud only**. Enter a question or paste a short piece of code. Try “How would you make a download resume after losing Wi-Fi? Suggest a test.”

- Local choices appear when a model is loaded in a configured Ollama engine. Send a local chat message first to load it. One local model gives one review. Two engines can review in parallel.
- Cloud only sends the task you enter to one OpenCode Zen reviewer after you confirm. Mixed mode sends that task to one cloud reviewer. Your chat history, files and local replies stay out of cloud requests.
- When two or more reviewers finish, Sable asks a local model to combine the answers. Reviews can suggest tests. They cannot run commands or change files.
- **Esc** hides the panel. Type **/swarm** to return. Press **S** in the panel to stop or **C** to copy the replies. The last review stays in memory until you start another or close the terminal.
- **Total tok/s** estimates how fast active reviewers generate text. After the run it shows reported output tokens divided by elapsed time, including the combined answer. “Partial” means a count was missing.

### Fix a bug with two agents on Linux

1. Type **/swarm** and choose **Code + fix bugs**. Pick local, mixed or cloud. One loaded model can handle both roles. Two loaded models split the work.
2. Enter the project folder, a source file, its existing test file and the behavior you expect. For example, use `src/calc.ts` and `test/calc.test.ts`. With cloud enabled, the cloud provider receives the task and both complete files after you confirm. Check them for secrets first.
3. One agent edits the implementation while another writes a regression test. A third agent, when available, checks the diagnosis. Sable runs the tests against both versions in separate temporary folders without network access.
4. Read the diff and results. Press **A** and confirm to apply both files. Sable requires a failure on the original and a passing result after the change. It checks for intervening edits before writing. **Esc** hides the results without applying them.

This first coding mode supports two self-contained files up to 24 KiB each on Linux with Bubblewrap and user systemd. Use Python unittest or Bun tests with JS, MJS or TS. Dependencies outside those files are unavailable. Review mode remains available on both Windows and Linux. The Android activity panel can monitor a paired PC’s background queue when its metrics extension supplies Swarm data.

## Add your Android phone

**Experimental Android 0.2.14** · Open [Sable-Relay.apk](https://github.com/clivendon/Sable-Relay/releases/download/sable-android-v0.2.14/Sable-Relay.apk) on Android 8 or later. Tap **Install** or **Update**. Keep the original app installed during an update.

On the PC, finish any active tasks and open **Sable Relay Connect**. Choose **1** to pair a phone. Review the remote access prompt. On the phone, open **Sable Relay → Scan pairing QR** and scan the code on the PC. Check the computer name and tap **Pair**. Open **Chats** to find your first message.

Keep the PC awake and connected. A paired phone can run tasks with your account’s permissions. Keep the QR private. Closing the PC window can leave the server running.

If you have Android 0.2.7 or later, tap **••• → Check for updates**. Confirm the version before installing an experimental build.

**••• → Stats** is a preview in Android 0.2.14. The live GPU total and history require a private desktop bridge currently installed only on the maintainer’s PC. You can still chat and approve tasks if history is unavailable.

[Android guide and private network setup](community/android/README.md) · [Disconnect a phone](community/PHONE.md#disconnect-or-revoke-access)

## Control Sable beside the clock

Open **Sable Relay Tray** from Start on Windows or the application menu on Linux. Right-click the Sable icon beside the clock. If it is hidden, click the small arrow there.

- **Open Sable Relay** brings up chat. **Start server** lets a paired phone connect without a chat window.
- **Stop server** disconnects your phone. Finish active work and close the chat window first. Saved chats stay on your PC.
- **Quit tray** removes the icon while leaving the server as it is.

See [Windows tray help](community/install/windows/README.md#control-the-server-from-the-taskbar) or [Linux requirements](community/install/linux/README.md#control-the-server-from-the-tray).

## Useful controls

| Task | How to start |
| --- | --- |
| Reopen setup | Type `/setup` for model, phone, voice and connection options. |
| Dictate on Windows | Wait for your first reply. Press **F9**, select **Ask now** and wait for **Listening**. Speak, then edit the draft. **Enter** sends it. **Esc** discards it. [Windows controls](community/voice/addons/windows/README.md) |
| Use hands-free voice on Linux | Run `~/.local/bin/larpcode-community --setup-voice` in a terminal. Open **F9 → Train my voice**, press **S** to save and start the microphone, then type `/linkvoice` in an idle chat. [Linux requirements](community/voice/docs/install.md) |
| Improve recognition | Choose **F9 → Practice my voice**. Check **My training results** to compare scores. [Training guide](community/voice/docs/training.md) |
| Track performance | Open the sidebar to see tokens per second. [Test a local model](community/BENCH.md) |
| Connect Gmail, Calendar or Drive | Create a [Google client](community/integrations/README.md). Open **Sable Relay Connect**, choose an option from **2–5**, then authorize the selected services in `/mcps`. Access is read-only. |
| Continue a project in a new chat | Save a [project summary](community/projects/README.md) on Linux. Switching models in the same chat needs no summary. |

## Downloads and updates

[Quick start PDF](https://github.com/clivendon/Sable-Relay/releases/download/sable-v1.1.5/Sable-Relay-Guide.pdf) · [Desktop release notes and checksums](https://github.com/clivendon/Sable-Relay/releases/tag/sable-v1.1.6) · [Android release notes and checksums](https://github.com/clivendon/Sable-Relay/releases/tag/sable-android-v0.2.14)

The desktop downloads are unsigned previews for 64-bit PCs. The Android APK is signed. Native Windows installation and microphone testing are still pending.

Before updating, finish active tasks, close the chat window, stop the server and quit the tray if you use it. Earlier Echo and Community installations keep their chats and settings. Some commands and folders still use `larpcode-community` so upgrades find the same profile. A separate upstream installation keeps its own data. See the [Linux rollback guide](community/install/linux/README.md) or [Windows installer guide](community/install/windows/README.md).

This repository excludes personal profiles, recordings, credentials and model weights. Voice setup downloads additional assets with [separate licenses](community/voice/docs/audio-assets.md), including models limited to noncommercial use. Review [voice privacy](community/voice/SECURITY.md) before enabling hands-free actions.

## Development

Sable Relay is an independent fork of [Tazmyan/LarpCode v1.1.1](https://github.com/Tazmyan/LarpCode/tree/v1.1.1), built on OpenCode. Follow the [build guide](community/BUILD.md) to compile and package the fork. See the [license](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
