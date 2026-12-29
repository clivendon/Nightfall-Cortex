# Nightfall Cortex for Windows

These instructions cover the **experimental Nightfall Cortex 1.1.29** desktop release.

1. [Download Nightfall Cortex 1.1.29 for Windows](https://github.com/clivendon/Nightfall-Cortex/releases/download/nightfall-v1.1.29/Nightfall-Cortex-Windows-x64.zip). Open **Downloads**, right-click the ZIP and choose **Extract All → Extract**.
2. In the extracted folder, double-click **Install.cmd**. Type **Y** and press **Enter** if you want a desktop shortcut. Press **Enter** alone to skip it.
3. After the installer says **Installed**, open **Start → Nightfall Cortex**. Use the arrow keys and **Enter** to choose **Choose a free cloud model**. Select a model marked **OpenCode · free** if available, then type a message and press **Enter**.

If you hit a free usage limit (error 429), wait for the quota to reset or [set up Ollama](../../MODELS.md#run-on-one-gpu). Once the turn ends, type `/local` in the same chat and select your installed model.

### If setup stops

- **A file is missing.** Extract the entire ZIP into a new folder. Keep the **app** folder beside **Install.cmd**, **setup.ps1** and **SHA256SUMS.txt**.
- **Windows blocks setup.** The installer and tray use unsigned PowerShell scripts. Some PCs block them by default. Leave your security settings in place. If your device allows it, open **app** in the extracted folder and double-click **larpcode-community.exe** to use the terminal without installing shortcuts.
- **You see a list of phone and Google options.** Close it and open **Nightfall Cortex** from Start. **Nightfall Cortex Connect** is only for the optional connections below.

### Control the server from the taskbar

Open **Start → Nightfall Cortex Tray**. Right-click the Nightfall icon beside the clock. If you don’t see it, open the hidden icons arrow. You can launch the tray whenever you need it. It doesn’t start at sign-in.

- **Refresh status** checks the server without starting it. **Not detected** can also mean the server is still starting. Wait and refresh before starting another copy.
- **Open Nightfall Cortex** opens the terminal. Opening the terminal normally starts the server if needed.
- **Start server** runs it in the background. This can restore remote access if you enabled it earlier.
- **Stop server** disconnects phones and chats and can interrupt work. Save first, close open terminals and confirm. This keeps your pairing settings.
- **Quit tray** closes the icon only. To stop everything, stop the server first, wait for the new status and then quit the tray.

**No icon after launching the tray?** Right-click **Nightfall Cortex Tray** in Start and choose **Open file location**. Open the shortcut’s **Properties**. Find the folder containing `sable-tray.ps1` in **Target**. Open PowerShell in that folder and run `powershell.exe -NoProfile -STA -File .\sable-tray.ps1` to see startup errors. If your PC blocks scripts, keep the policy in place and use the terminal instead.

### Optional connections

For optional connections, open **Nightfall Cortex Connect** in Start. Choose **1** to [pair Android](../../PHONE.md) without Python. Finish active work before confirming. Keep the QR code private. Closing this window leaves the remote tunnel running.

Choose **2** for Gmail, **3** for Calendar, **4** for Drive, **5** for all three or **6** to check local Google settings. These choices need Python 3.8 or newer with the Windows `py` launcher. Follow [Google setup](../../integrations/README.md) to create your own OAuth client. Open `/mcps` inside Nightfall Cortex to connect and sign in. Press Enter at the menu to leave without changes.

## Upgrade an existing installation

Quit the tray if it is open. Close the old app, then run `Install.cmd` from the newly extracted ZIP. The installer keeps the existing `%LOCALAPPDATA%\LarpCode Community` directory, `larpcode-community.exe` binary name and profile locations. Your chats and settings stay in place. If the old installer created a desktop shortcut, Nightfall Cortex replaces it automatically.

Nightfall Cortex verifies its new shortcuts before removing matching Sable Relay, LarpCode Echo or LarpCode Community shortcuts. It leaves unrelated older shortcuts alone. An unrelated shortcut using a Nightfall Cortex name stops installation so you can resolve the naming conflict. The installer retains earlier builds.

## Remove Nightfall Cortex

Quit the tray if it is open. Close the app and choose **Uninstall Nightfall Cortex** in Start to remove all verified builds. Changed binaries or unrelated shortcuts stop removal. Unlisted files, user settings and chats are left alone.

## Developer tests

Run `powershell.exe -NoProfile -File .\test-setup.ps1` for disposable file and shortcut ownership tests. Run `powershell.exe -NoProfile -File .\test-tray.ps1` for offline tray checks. Verify actual shortcut creation, launching and uninstallation on Windows before release.
