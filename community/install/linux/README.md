# Linux release installer

Copy `install.sh` into the extracted release root beside `app/` and `SHA256SUMS.txt`. Use a trusted x86-64 Linux archive. The manifest checks files for corruption. Verify the archive against a separately trusted release checksum before running the installer.

Run `bash install.sh` as your regular user with Bash and Python 3.8 or newer. Open **LarpCode Community** from the application menu or run `~/.local/bin/larpcode-community`. The launcher forwards normal arguments to the packaged executable.

| Launcher option | Effect |
| --- | --- |
| `--connect` | Open the optional Android and Google setup menu. |
| `--setup-voice` | Run the optional packaged voice setup. |
| `--rollback` | Switch to the previous verified release. |
| `--uninstall` | Remove managed package files and launch links. Keep chats, preferences and separate voice data. |

For optional connections, open **LarpCode Community Connect** in the application menu. Choose **1** for [Android pairing](../../PHONE.md). Finish active work first. You must confirm before the remote tunnel starts. Keep the QR code private. Closing this window leaves the tunnel running.

Choose **2** for Gmail, **3** for Calendar, **4** for Drive or **5** for all three. Follow [Google setup](../../integrations/README.md) to create your own OAuth client. Choose **6** to check local settings. Press Enter at the menu to leave without changes. After setup, open `/mcps` inside Community to connect and sign in.

To upgrade, exit the app and run the new release's installer. Reinstalling the same build restores missing launch links. The installer verifies both supplied and installed files and keeps one previous version in `~/.local/opt/larpcode-community`. If it reports changed files, back them up first. Keep personal files outside the release folders. The extracted installer also accepts `--rollback` and `--uninstall`.

For packaging, include every regular file under `app/` in standard `sha256sum` format. Paths may all start with `app/` or all be relative to it. Do not include links. The native entry is `app/larpcode-community` and optional voice setup lives at `app/community/voice/setup.sh`. Run `python3 -IB test_install.py` for disposable-home checks.
