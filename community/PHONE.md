# Connect a phone to Nightfall Cortex

**Using the Android app?** Follow the [Android setup guide](android/README.md). Scan the pairing code inside Nightfall Cortex.

## Browser access

To use a browser instead, finish any active task and open **Nightfall Cortex Connect** on your PC. Select **1** and review the remote access prompt. The HTTPS tunnel restarts the service and makes its sign-in page reachable over the internet. Only enable it if you want remote access.

Use your phone camera to scan the QR code and open the link in your browser. Each code pairs one device within five minutes. Keep it private. A paired device can run tasks with your PC account’s permissions.

In Chrome, you can optionally choose **⋮ → Add to Home screen**. The browser and the Android APK have separate sign-ins. If the browser asks you to reconnect, generate a new code. Sign-ins last up to 30 days.

## Pair from a terminal

If the Connect shortcut is missing, use the command for your computer. Review the remote access prompt before continuing.

### Linux

```sh
~/.local/bin/larpcode-community pair --remote
```

### Windows

Open the folder containing `larpcode-community.exe`. For an installed copy, open the Start shortcut’s properties and check **Target** for the app folder. Open PowerShell in that folder.

```powershell
.\larpcode-community.exe pair --remote
```

## Disconnect or revoke access

Closing the terminal or uninstalling the Android app leaves the tunnel enabled. Finish active work before using these commands because they stop the background service. Reopen Nightfall Cortex afterward.

| Action | Linux | Windows PowerShell in the app folder |
| --- | --- | --- |
| Turn off the tunnel | `~/.local/bin/larpcode-community service unset remote` | `.\larpcode-community.exe service unset remote` |
| Revoke all paired sessions | `~/.local/bin/larpcode-community service unset password` | `.\larpcode-community.exe service unset password` |

For a lost phone or shared code, run both commands in order. The second clears the stored server password. Nightfall Cortex generates a fresh one on the next service start, invalidating every previous session. Turning the tunnel off alone forgets the address. Re-enabling it creates a new one and may skip the original confirmation. Pair again and replace the old home screen icon if its address no longer works.
