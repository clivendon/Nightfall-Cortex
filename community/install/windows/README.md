# LarpCode Echo for Windows

Put `Install.cmd`, `setup.ps1`, `README.txt`, `SHA256SUMS.txt` and `app/` at the ZIP root. Include `app/larpcode-community.exe` and list every payload file as 64 SHA-256 hex digits, two spaces, then its relative path starting with `app/`. Use forward slashes and UTF-8. Setup copies only listed files. The included checksums detect corruption. Verify the ZIP against the release publisher separately.

Extract `LarpCode-Echo-Windows-x64.zip`, double-click `Install.cmd`, choose whether to add a desktop shortcut, then open **LarpCode Echo** in Start. If Windows blocks scripts, follow your device policy. The extracted executable also runs directly. No administrator account, downloads or execution policy changes are needed by setup.

For optional connections, open **LarpCode Echo Connect** in Start. Choose **1** to [pair Android](../../PHONE.md) without Python. Finish active work before confirming. Keep the QR code private. Closing this window leaves the remote tunnel running.

Choose **2** for Gmail, **3** for Calendar, **4** for Drive, **5** for all three or **6** to check local Google settings. These choices need Python 3.8 or newer with the Windows `py` launcher. Follow [Google setup](../../integrations/README.md) to create your own OAuth client. Open `/mcps` inside Echo to connect and sign in. Press Enter at the menu to leave without changes.

## Upgrade an existing installation

Close the old app, then run `Install.cmd` from the newly extracted ZIP. The installer keeps the existing `%LOCALAPPDATA%\LarpCode Community` directory, `larpcode-community.exe` binary name and profile locations. Your chats and settings stay in place. If the old installer created a desktop shortcut, Echo replaces it automatically.

Echo verifies its new shortcuts before removing matching Community shortcuts. It leaves unrelated Community shortcuts alone. An unrelated shortcut using an Echo name stops installation so you can resolve the naming conflict. The installer retains earlier builds.

## Remove Echo

Close the app and choose **Uninstall LarpCode Echo** in Start to remove all verified builds. Changed binaries or unrelated shortcuts stop removal. Unlisted files, user settings and chats are left alone.

Run `powershell.exe -NoProfile -File .\test-setup.ps1` for disposable file and shortcut ownership tests. Verify actual shortcut creation, launching and uninstallation on Windows before release.
