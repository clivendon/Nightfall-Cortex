# Use Sable Relay on Android

For the native Android app, follow the [APK and pairing guide](android/README.md). Scan your one-time pairing QR **inside Sable Relay**. The browser instructions below are an alternative.

## Browser setup

Your phone can open the same projects and chats through the web app. Your PC runs the server and needs to stay awake and online. Remote access uses a built-in HTTPS tunnel through OpenTunnel. You can leave this feature off for local work.

### Connect once

1. Finish any active task. Enabling the tunnel restarts the background service. Keep your terminal off screen shares and streams.
2. Type `/phone` in Sable Relay. If you see a QR code, skip to step 4. Otherwise use the command for your PC below in a separate terminal.
3. Review the prompt. Anyone who uses the link first can access your server. Choose **Yes** only if you want the tunnel enabled. Initial setup can take several minutes. The app remembers your choice.
4. Point the Android camera at the QR code. Open the HTTPS link in **Chrome**. It signs the browser in and redirects to the app. Each code can be used once within five minutes. Leave the link private and avoid opening it on your PC first.
5. After the app loads, open Chrome’s **⋮** menu and choose **Add to Home screen** or **Install app**, then follow the prompts. Open the new icon. If offered a choice, choose **Install**. You can also keep using Chrome.

### Linux

```sh
~/.local/bin/larpcode-community pair --remote
```

### Windows

Open the folder containing `larpcode-community.exe`. For an installed copy, open the Start shortcut’s properties and check **Target** for the app folder. Open PowerShell in that folder.

```powershell
.\larpcode-community.exe pair --remote
```

## Reconnect in the browser

The sign-in lasts up to 30 days. An installed app may have a separate sign-in. If **Connect to a server** appears, open `/phone` again on your PC for a **fresh** code. Inside the Android app, select **Use pairing link** if needed and tap **Scan QR code**. Allow the camera while scanning. You can also paste the fresh link into **Pairing link** and tap **Connect**.

If a link expires or a preview uses it first, close and reopen `/phone`. If no QR appears, check that your PC is awake and run the remote pairing command again. Enlarge the terminal if part of the QR is missing. Avoid sending pairing links to yourself through messaging services.

## Disconnect or revoke access

Closing the terminal or uninstalling the Android app leaves the tunnel enabled. Finish active work before using these commands because they stop the background service. Reopen Sable Relay afterward.

| Action | Linux | Windows PowerShell in the app folder |
| --- | --- | --- |
| Turn off the tunnel | `~/.local/bin/larpcode-community service unset remote` | `.\larpcode-community.exe service unset remote` |
| Revoke all paired sessions | `~/.local/bin/larpcode-community service unset password` | `.\larpcode-community.exe service unset password` |

For a lost phone or shared code, run both commands in order. The second clears the stored server password. Sable Relay generates a fresh one on the next service start, invalidating every previous session. Turning the tunnel off alone forgets the address. Re-enabling it creates a new one and may skip the original confirmation. Pair again and replace the old home screen icon if its address no longer works.
