# Sable Relay for Windows

1. [Download Sable Relay for Windows](https://github.com/clivendon/Sable-Relay/releases/download/sable-v1.1.2/Sable-Relay-Windows-x64.zip). Open **Downloads**, right-click the ZIP and choose **Extract All → Extract**.
2. In the extracted folder, double-click **Install.cmd**. Type **Y** and press **Enter** if you want a desktop shortcut. Press **Enter** alone to skip it.
3. After the installer says **Installed**, open **Start → Sable Relay**. Use the arrow keys and **Enter** to choose **Choose a free cloud model**. Select a model marked **Kilo · no account** if available, then type a message and press **Enter**.

### If setup stops

- **A file is missing.** Extract the entire ZIP into a new folder. Keep the **app** folder beside **Install.cmd**, **setup.ps1** and **SHA256SUMS.txt**.
- **Windows blocks setup.** Check your device policy. If permitted, open **app** in the extracted folder and run **larpcode-community.exe** directly. Leave Windows security settings in place.
- **You see a list of phone and Google options.** Close it and open **Sable Relay** from Start. **Sable Relay Connect** is only for the optional connections below.

### Optional connections

For optional connections, open **Sable Relay Connect** in Start. Choose **1** to [pair Android](../../PHONE.md) without Python. Finish active work before confirming. Keep the QR code private. Closing this window leaves the remote tunnel running.

Choose **2** for Gmail, **3** for Calendar, **4** for Drive, **5** for all three or **6** to check local Google settings. These choices need Python 3.8 or newer with the Windows `py` launcher. Follow [Google setup](../../integrations/README.md) to create your own OAuth client. Open `/mcps` inside Sable Relay to connect and sign in. Press Enter at the menu to leave without changes.

## Upgrade an existing installation

Close the old app, then run `Install.cmd` from the newly extracted ZIP. The installer keeps the existing `%LOCALAPPDATA%\LarpCode Community` directory, `larpcode-community.exe` binary name and profile locations. Your chats and settings stay in place. If the old installer created a desktop shortcut, Sable Relay replaces it automatically.

Sable Relay verifies its new shortcuts before removing matching LarpCode Echo or LarpCode Community shortcuts. It leaves unrelated older shortcuts alone. An unrelated shortcut using a Sable Relay name stops installation so you can resolve the naming conflict. The installer retains earlier builds.

## Remove Sable Relay

Close the app and choose **Uninstall Sable Relay** in Start to remove all verified builds. Changed binaries or unrelated shortcuts stop removal. Unlisted files, user settings and chats are left alone.

## Developer tests

Run `powershell.exe -NoProfile -File .\test-setup.ps1` for disposable file and shortcut ownership tests. Verify actual shortcut creation, launching and uninstallation on Windows before release.
