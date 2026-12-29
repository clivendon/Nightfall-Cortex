# Using Nightfall Cortex

[Install and send your first message](../README.md#start-here) · [Android setup](android/README.md)

## Get a second opinion with Nightfall Swarm

Type **/swarm** on your computer. Choose **Local only**, **Local + cloud** or **Cloud only**. Enter a question or paste a short piece of code. Try “How would you make a download resume after losing Wi-Fi? Suggest a test.”

- Local choices appear when a model is loaded in a configured Ollama engine. Send a local chat message first to load it. One local model gives one review. Two engines can review in parallel.
- Cloud only sends the task you enter to one OpenCode Zen reviewer after you confirm. Mixed mode sends that task to one cloud reviewer. Your chat history, files and local replies stay out of cloud requests.
- When two or more reviewers finish, Nightfall asks a local model to combine the answers. Reviews can suggest tests. They cannot run commands or change files.
- **Esc** hides the panel. Type **/swarm** to return. Press **S** in the panel to stop or **C** to copy the replies. The last review stays in memory until you start another or close the terminal.
- **Total tok/s** estimates how fast active reviewers generate text. After the run it shows reported output tokens divided by elapsed time, including the combined answer. “Partial” means a count was missing.

### Fix a bug with two agents on Linux

1. Type **/swarm** and choose **Code + fix bugs**. Pick local, mixed or cloud. One loaded model can handle both roles. Two loaded models split the work.
2. Enter the project folder, a source file, its existing test file and the behavior you expect. For example, use `src/calc.ts` and `test/calc.test.ts`. With cloud enabled, the cloud provider receives the task and both complete files after you confirm. Check them for secrets first.
3. One agent edits the implementation while another writes a regression test. A third agent, when available, checks the diagnosis. Nightfall runs the tests against both versions in separate temporary folders without network access.
4. Read the diff and results. Press **A** and confirm to apply both files. Nightfall requires a failure on the original and a passing result after the change. It checks for intervening edits before writing. **Esc** hides the results without applying them.

This first coding mode supports two self-contained files up to 24 KiB each on Linux with Bubblewrap and user systemd. Use Python unittest or Bun tests with JS, MJS or TS. Dependencies outside those files are unavailable. Review mode remains available on both Windows and Linux. The Android activity panel can monitor a paired PC’s background queue when its metrics extension supplies Swarm data.

## Control Nightfall beside the clock

Open **Nightfall Cortex Tray** from Start on Windows or the application menu on Linux. Right-click the Nightfall icon beside the clock. If it is hidden, click the small arrow there.

- **Open Nightfall Cortex** brings up chat. **Start server** lets a paired phone connect without a chat window.
- **Stop server** disconnects your phone. Finish active work and close the chat window first. Saved chats stay on your PC.
- **Quit tray** removes the icon while leaving the server as it is.

See [Windows tray help](install/windows/README.md#control-the-server-from-the-taskbar) or [Linux requirements](install/linux/README.md#control-the-server-from-the-tray).

## Useful controls

| Task | How to start |
| --- | --- |
| Reopen setup | Type `/setup` for model, phone, voice and connection options. |
| Dictate on Windows | Wait for your first reply. Press **F9**, select **Ask now** and wait for **Listening**. Speak, then edit the draft. **Enter** sends it. **Esc** discards it. [Windows controls](voice/addons/windows/README.md) |
| Use hands-free voice on Linux | Run `~/.local/bin/larpcode-community --setup-voice` in a terminal. Open **F9 → Train my voice**, press **S** to save and start the microphone, then type `/linkvoice` in an idle chat. [Linux requirements](voice/docs/install.md) |
| Improve recognition | Choose **F9 → Practice my voice**. Check **My training results** to compare scores. [Training guide](voice/docs/training.md) |
| Track performance | Open the sidebar to see tokens per second. [Test a local model](BENCH.md) |
| Connect Gmail, Calendar or Drive | Create a [Google client](integrations/README.md). Open **Nightfall Cortex Connect**, choose an option from **2–5**, then authorize the selected services in `/mcps`. Access is read-only. |
| Continue a project in a new chat | Save a [project summary](projects/README.md) on Linux. Switching models in the same chat needs no summary. |
