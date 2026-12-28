# Sable Relay for Android

[Download the signed APK](https://github.com/clivendon/Sable-Relay/releases/download/sable-android-v0.2.1/Sable-Relay.apk) · [Checksums and release notes](https://github.com/clivendon/Sable-Relay/releases/tag/sable-android-v0.2.1)

Use Android 8 or newer. Your PC runs the agent and must stay awake and connected. The app shows chats and tool activity, with controls for a phone. A paired phone can run tasks with your PC account’s access.

## Install and connect

1. Install the [desktop app](../../README.md) on your PC. Open the APK on Android. If prompted, allow your browser to install this file, then switch that permission off again. Choose **Update** for an existing install to keep its pairing.
2. Use an HTTPS address that reaches your Sable Relay server. If you already have a private HTTPS proxy such as Tailscale Serve, connect both devices to that network. Run `~/.local/bin/larpcode-community pair --url https://YOUR-HOST` on Linux or `.\larpcode-community.exe pair --url https://YOUR-HOST` from the Windows app folder. Substitute your private hostname.
3. Alternatively, finish active work and use `/phone` or the [remote pairing command](../PHONE.md#linux) on your PC. Enabling the internet tunnel restarts the server and makes its login reachable online. Read the prompt before proceeding.
4. On Android open **Sable Relay → Scan pairing QR** and check the hostname before connecting. Use **Enter pairing link** if the camera is unavailable. Keep the QR private. The first device to redeem it gets access. Each link works once within five minutes.

If the browser opened the pairing link, generate a fresh one. Avoid forwarding the link or using a shared clipboard. For a lost phone [revoke paired sessions](../PHONE.md#disconnect-or-revoke-access) and remove that device from your private network. Uninstalling the app alone leaves server access enabled.

## Use the app

- Pick a conversation in **Chats**. Type or tap **Mic**, check the transcript, then tap **Send**. The selected model handles the request, including history. Cloud models send data to their provider.
- Dictation prefers on-device speech recognition on Android 12 and up. When unavailable, you can allow the phone’s speech service once or type. The mic never waits for a wake word.
- Dictated messages can play a spoken reply while the chat is open. Use the menu to hear typed replies too. **Quick overview** reads a short excerpt. Tap **More detail** or tap **Mic** and say “tell me more” after the overview. **Done** dismisses the voice interaction and leaves the task running. A paired PC with the optional Heart extension can synthesize the spoken excerpt locally and send the audio to this phone. **Speaking · Heart** confirms it. Choose **Use Android voice** in the menu to keep readback on the phone. The standard desktop preview uses an installed offline English voice on Android. Check important details in the transcript.
- Check context usage under **PC**. GPU stats and following the active desktop tab require an optional desktop extension absent from the standard preview. Without it, select chats manually.
- Review each permission request before allowing it. Choosing **Later** keeps the decision pending.

## Build on Linux

Use JDK 21, Android SDK platform 35 and build-tools 35.0.0. Install Bash, Python 3, curl, OpenSSL and flock. Set ANDROID_HOME and JAVA_HOME, then run `bash community/android/build.sh`. The script verifies pinned ZXing files and signs and verifies the APK. The state directory defaults to `~/.local/state/larp-personal-lab`. Set ECHO_ANDROID_STATE to change it.

For updates, keep the original Android app installed. Its display name changes to Sable Relay. The app is written to `android-build/Sable-Relay.apk` under that directory. Back up the private `android-signing` directory securely outside the repository. A self-built APK uses your own signing key and cannot update the published build in place.

Run `LARPCODE_TEST_BINARY=/path/to/larpcode-community python3 -IB community/android/test/test_api.py -v` with bubblewrap to test the desktop protocol in isolation. Java test entry points are in `test/`. The APK includes ZXing’s license and notices.
