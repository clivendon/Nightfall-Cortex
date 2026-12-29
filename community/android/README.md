# Nightfall Cortex for Android · Experimental

[Download the signed APK](https://github.com/clivendon/Nightfall-Cortex/releases/download/sable-android-v0.2.24/Nightfall-Cortex.apk) · [Checksums and release notes](https://github.com/clivendon/Nightfall-Cortex/releases/tag/sable-android-v0.2.24)

**Updating from 0.2.22 or 0.2.23**

Keep your current app installed to preserve pairing and local settings. Version 0.2.22 skips the Cortex filename. Version 0.2.23 still checks the previous repository. Earlier versions may also need a manual update.

1. Open the [official Cortex releases](https://github.com/clivendon/Nightfall-Cortex/releases) and choose a newer stable Android release, or select the experimental 0.2.24 prerelease manually if published and you accept preview builds. If no suitable newer version is available, wait. Version 0.2.23 still uses the old updater.
2. Download Nightfall-Cortex.apk and compare its SHA-256 with SHA256SUMS from that release. Stop on a mismatch.
3. Open the APK and choose **Update**. If prompted, allow installation for the app that opened the download, then revoke that permission afterward. If Android reports a conflict or offers a separate installation, stop and keep the existing app.
4. Reopen Cortex and check your pairing and chats. Continue using manual updates until the release notes confirm the updater fix.

The corrected updater offers stable Android releases only. Experimental builds require a separate manual choice.

Your computer runs Nightfall. The Android app lets you see the same conversations, send messages and review requests from your phone. You need Android 8 or later and a PC that stays awake and online.

Open **••• → Stats** for task history or **Stream** to follow recent worker output. These views need a PC publishing activity data. The optional worker feed is not bundled with the public desktop preview. You can still use chat, voice and approvals without it.

## Find a conversation

Scroll to the top of a chat and tap **↑ Older**. Tap **Newer** to go forward a page or **Latest ↓** to return to live messages. Sending always goes to the live chat. Large conversations load in smaller pages. A single entry over 4 MiB may still require the PC.

Tap **Chats → Archive** next to a conversation and confirm to hide it on both devices. **Archived → Restore** brings it back with its messages intact. On the PC, type **/sessions** and use **Ctrl+A** to toggle between the current folder and all projects. Android shows up to 50 recent chats across all projects.

Choosing a chat manually pauses automatic switching. Use **••• → Follow PC chat** to follow the desktop again, including chats started after the phone opened. Finish your draft and return to the latest messages before switching.

Tap the model under the chat title or choose **••• → Switch model**. Wait for the chat to finish its current turn first. The new model applies to the same chat on both devices. The app asks before switching to an external or custom provider because it may receive chat history or incur charges.

Tap **+ Thoughts** to expand text shared by a local model, or tap a blue activity row to inspect tool updates. Green means done, amber means running, and red means failed. Thoughts stay collapsed until you open them and are excluded from voice playback.

Chat activity can show file paths, changed line counts, test runners, exit codes, durations and progress when the PC supplies them. Screenshots work in chats and Stats by default. Use **••• → Protect screenshots** to block capture in these views. Check for private details before sharing. Pairing and permission review stay protected.

## 1. Install the app

- **On your PC**, [install Nightfall Cortex](https://github.com/clivendon/Nightfall-Cortex#start-here). Send one message and wait for the reply. This gives you a chat to open on your phone.
- **On your phone**, tap **Download the signed APK** above. Open the downloaded file. If Android asks, allow your browser to install the app, then turn that permission off again. Tap **Update** if you have an older version. Uninstalling it first erases your saved pairing.

### Get the next update

In Android 0.2.21 or later, open the paired app and tap **••• → Check for updates**. The app checks GitHub for a newer Android release, including experimental builds. Check the version before you download. Nightfall verifies the download and signing key. Android asks you to confirm installation. If asked, allow installs from Nightfall Cortex for this update, then turn that permission off again. Keep the old app installed so you keep your pairing.

## 2. Show the pairing code on your PC

Choose **one** connection method. Anyone who uses the code first can run tasks through your account. Keep the code off shared screens and out of messages.

**Built-in remote access**

1. Finish any active task. In the Windows Start menu or Linux application menu, open **Nightfall Cortex Connect**.
2. Choose **1** to pair an Android phone. Type **Y** and press **Enter** to continue.
3. Read the warning. Enabling the tunnel restarts the background server and makes its sign-in page reachable over the internet. If you agree, choose **Yes** at **Enable remote access?** Wait for the QR code.

If the menu shortcut is missing, use the [Linux or Windows pairing command](../PHONE.md#linux). If remote access is already set up, type `/phone` in Nightfall to display a fresh code.

**Existing private network**

If you already use a private HTTPS address for Nightfall, connect both devices to that network. For Tailscale Serve, keep Tailscale connected on both devices. Replace `YOUR-HOST` with the existing private hostname. The command generates a pairing link for that address. It does not create the network or configure HTTPS.

- Linux terminal — `~/.local/bin/larpcode-community pair --url https://YOUR-HOST`
- Windows PowerShell in the folder containing the executable — `.\larpcode-community.exe pair --url https://YOUR-HOST`

## 3. Connect on your phone

1. Open **Nightfall Cortex** and tap **Scan pairing QR**. Allow camera access while scanning. Keep the phone’s regular Camera app closed so your browser doesn’t use the code.
2. Check that the address matches your PC, then tap **Pair**. Without a camera, use **Enter pairing link → Continue → Pair**.
3. Look for **Connected**. Open **Chats**, choose your first conversation and send a message. Before leaving home, try the same test with phone Wi-Fi off and mobile data on.

Each code works once for five minutes. If your browser used the code or the link expired, generate a new one. If you see **Can’t reach Nightfall Cortex**, verify the PC is awake, check your network, then select **Refresh** in the app menu. If you lose your phone, [revoke paired sessions](../PHONE.md#disconnect-or-revoke-access) and remove the phone from your private network.

## Voice and controls

| To do this | Tap |
| --- | --- |
| Dictate a message | **Mic**, then check the text and tap **Send**. The mic only listens when you start dictation. |
| Hear a reply | **Quick overview**. For longer replies, tap **More detail**. |
| Ask for more by voice | With an empty draft, tap **Mic** and say “Tell me more” during the six-second follow-up. If it appears as a draft, you can delete it and tap **More detail**. |
| Stop speech | **Done**. The task keeps running. |
| Hear replies to typed messages | **••• → Read new replies aloud**. Keep the conversation open. |
| Review a permission | Open the chat and tap **Review permission**. Requests from its direct subagents in the same project folder appear here too. Check the session and action before approving. Choose **Allow once**, **Reject** or **Later**. If the PC offers a reusable rule, tap **Always allow…** and check the patterns before confirming. Matching pending and future requests across this project can proceed without asking. |
| See performance history | **••• → Stats** or **PC → Stats**. Choose **Tasks** or **Chats**, then tap **Refresh** for the latest measurements. |
| Check the version | Open **•••** and look at the bottom of the menu. |
| View context usage | **PC**. Additional GPU readings and automatic desktop chat selection require an optional PC extension. |

Android 12 and later can use on-device speech recognition when available. Otherwise, Nightfall asks before using your phone’s speech provider. You can always type. Your selected chat model handles the submitted text. A cloud model can receive the chat history.

The standard setup uses an offline English voice installed on Android. With the optional PC speech extension, **Speaking · Heart** means your PC generated the voice and the audio plays on your phone. Select **Use Android voice** in the menu to switch back.

## Stats preview

**Local total** in the chat header, **PC → Live** and **Stats** estimates the sum of active local GPU generation speeds. It excludes cloud requests and the last chat reply. If only one of two active GPUs has a speed sample, you’ll see **1/2 reporting**. When idle, **Last** identifies the latest measured GPU run. Tap **PC** to see each card’s GPU utilization, temperature in °C and VRAM use when the PC reports those sensors. A loaded model can occupy memory while the GPU is idle.

If the PC has the optional project inbox, type or dictate a project idea in a chat and choose **••• → Send to Swarm → Queue**. This shares only that draft with the project team, including Codex when active. Leave out secrets. A receipt means the PC saved the suggestion for review. For a normal chat reply, use **Send** instead.

Once the first 80 Swarm reviews finish, **Follow-up** shows the next batch. Open **PC → Live** for the breakdown. **Held** means a review finished and its proposed change needs a decision. **Applied** counts changes on the local test branch. **Blocked** and **Retries** stay outside the completed count. On a **Local only** run, the two GPU workers and the reviewer make up all three generation stages.

The private desktop bridge that supplies these measurements is currently installed only on the maintainer’s PC. The public desktop installer does not include it. If you see **History unavailable**, your pairing can still be fine. Return to **Live** or close the panel to keep chatting.

**Tasks** shows duration, token counts, checks passed and generation speed on each GPU. Overall speed includes loading and tests. **Chats** shows how long each model response took to start and how quickly the model generated it. A dash means the PC had no measurement.

## Build on Linux

Use JDK 21, Android SDK platform 35 and build-tools 35.0.0. Install Bash, Python 3, curl, OpenSSL and flock. Set ANDROID_HOME and JAVA_HOME, then run `bash community/android/build.sh`. The script verifies pinned ZXing files and signs and verifies the APK. The state directory defaults to `~/.local/state/larp-personal-lab`. Set ECHO_ANDROID_STATE to change it.

For updates, keep the original Android app installed. Its display name changes to Nightfall Cortex. The app is written to `android-build/Nightfall-Cortex.apk` under that directory. Back up the private `android-signing` directory securely outside the repository. A self-built APK uses your own signing key and cannot update the published build in place.

Run `LARPCODE_TEST_BINARY=/path/to/larpcode-community python3 -IB community/android/test/test_api.py -v` with bubblewrap to test the desktop protocol in isolation. Java test entry points are in `test/`. The APK includes ZXing’s license and notices.

## Test playback without a phone

From the repository root run `python3 -IB community/android/test/test_heart.py -v` with JDK 17 or later. Set `JAVA_HOME` to your JDK folder if needed. This runs six playback and recovery cases with simulated Android callbacks. It needs no Android SDK, pairing, audio device or signing key.
