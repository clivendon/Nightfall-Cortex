# Linux release installer

These instructions cover the **experimental Nightfall Relay 1.1.27** desktop release.

1. [Download Nightfall Relay 1.1.27 for Linux](https://github.com/clivendon/Nightfall-Relay/releases/download/nightfall-v1.1.27/Nightfall-Relay-Linux-x64.tar.gz). Choose **Extract Here** in your file manager.
2. Open the folder containing **install.sh**. Right-click in the folder, open a terminal there and run `bash install.sh` as your regular user.
3. Open **Nightfall Relay** in your application menu or run `~/.local/bin/larpcode-community`. Follow the [first message guide](https://github.com/clivendon/Nightfall-Relay#send-your-first-message).

You need x86-64 Linux with glibc, Bash and Python 3.8 or later. The optional voice setup has [additional requirements](../../voice/docs/install.md).

| Launcher option | Effect |
| --- | --- |
| `--connect` | Open the optional Android and Google setup menu. |
| `--tray` | Open the optional server controls beside the clock. |
| `--setup-voice` | Run the optional packaged voice setup. |
| `--rollback` | Switch to the previous verified release. |
| `--uninstall` | Remove managed package files and launch links. Keep chats, preferences and separate voice data. |

For optional connections, open **Nightfall Relay Connect** in the application menu. Choose **1** for [Android pairing](../../PHONE.md). Finish active work first. You must confirm before the remote tunnel starts. Keep the QR code private. Closing this window leaves the tunnel running.

Choose **2** for Gmail, **3** for Calendar, **4** for Drive or **5** for all three. Follow [Google setup](../../integrations/README.md) to create your own OAuth client. Choose **6** to check local settings. Press Enter at the menu to leave without changes. After setup, open `/mcps` inside Nightfall Relay to connect and sign in.

## Control the server from the tray

Open **Nightfall Relay Tray** from the application menu. Right-click its icon beside the clock. Opening the tray checks the server without starting it.

- **Open Nightfall Relay** opens the terminal or tries to bring an existing Konsole window forward.
- **Start server** can restore remote access if you enabled it earlier. Review the prompt before confirming.
- **Stop server** disconnects phones. Finish your tasks and approvals, close the chat window, then confirm. Saved chats and pairings stay on the PC.
- **Quit tray** closes the icon and leaves the server as it is. The tray does not start automatically at login.

If the entry is missing, install **PyQt6**, **psutil**, **gio** and **systemd-run** with your distribution's package manager. Run the installer again to add the menu entry. You need a desktop with a system tray and a running systemd user session. To see startup errors, run `~/.local/bin/larpcode-community --tray` in a terminal.

## Update or remove

To upgrade, stop the server after your work finishes, quit the tray and run the new release's installer. Reinstalling the same build restores missing launch links. The installer verifies both supplied and installed files and keeps one previous version in `~/.local/opt/larpcode-community`. If it reports changed files, back them up first. Keep personal files outside the release folders. The extracted installer also accepts `--rollback` and `--uninstall`.

For packaging, include every regular file under `app/` in standard `sha256sum` format. Paths may all start with `app/` or all be relative to it. Do not include links. The native entry is `app/larpcode-community` and optional voice setup lives at `app/community/voice/setup.sh`. Run `python3 -IB test_install.py` for disposable-home checks.
