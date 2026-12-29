# Hands-free controls

| Key or command | Action |
| --- | --- |
| **F9** or `/voice` | Open the voice menu from the home screen or a chat |
| `/mic` | Start or pause wake listening |
| `/trainvoice` | Open the 30-line trainer |
| `/linkvoice` | Attach voice to the current saved, idle chat |
| `/voicechat` | Return to the linked chat |

With the mic on, choose **Ask now** to skip the wake phrase. Otherwise say **“Hey Computer”**, pause for the chime or **Listening**, then speak. During **Reply now**, you can speak again without the wake phrase. F9 lets you change the follow-up window, chime, voice and wake phrase. **Silence replies** leaves the mic active. **Pause microphone** stops the worker.

## End a follow-up on Linux

Say **“Thanks,” “That’s all I needed,” “We’re good,”** or **“Back to standby”** to end the exchange quietly. The microphone stays on for the wake phrase. Background work continues and pending decisions stay open. After a progress update, use the wake phrase or **Ask now** to speak again.

The phrase needs to stand alone. **“Thanks, now check my memory”** continues the conversation. During explicit dictation, **“Thank you”** becomes draft text. **“Cancel”** still discards a draft or dismisses the spoken decision. **“Stop listening”** turns the microphone off completely. Use **F9** to turn it back on.

## Optional microphone cleanup on Linux

For steady hum or fan noise, pause the microphone in **F9**. Add `"mic_cleanup": true` as a top-level field in `~/.local/share/larpcode-voice/settings.json`, preserving the other fields and valid JSON commas. Restart listening. To undo it, pause listening again, set the value to `false` and restart. Cleanup is off by default.

The CPU reduces low rumble for wake and speech detection, then softens steady noise in a temporary copy for transcription. Training, voice matching and spoken approval codes use original audio. The filter stores no recordings, captures no desktop playback and leaves Discord's input alone. It cannot reliably separate overlapping voices or remove video dialogue. Use headphones and turn follow-ups off in F9 if background speech keeps triggering a reply.

## Ask in your own words

Typing always works. After you enroll and link a chat, the assistant answers supported local questions immediately and passes other requests to that chat. You do not need a command prefix. It reads out the result once work finishes. If you are already waiting on a task, local measurements remain available. Another general request may need to wait for the same chat to become idle. A complete answer stays in the chat.

With the microphone on and a profile saved, the worker follows new activity in **the linked chat**. This includes answers to typed messages and new permission requests. A long answer stays intact in the terminal. The speaker selects a conclusion and a supporting detail or caveat from the text. Say **“Give me the short version”** to hear the latest overview again. This is sentence selection on the computer. Unusual formatting, tables and long passages can affect what you hear. Check the chat for exact instructions and any qualifications.

For more consistent overviews, tell the linked assistant that the voice worker handles playback. Ask it to put its conclusion in the first sentence, include one concrete observation and keep the technical details below. These preferences belong in the host’s local instructions. They do not require changing model weights.

Say **“What’s using the most memory?”**, then **“What else?”** or **“Show me the top three.”** The assistant samples readable processes under your account, groups them by executable name and uses proportional memory so shared pages count proportionally. Programs sharing an interpreter can appear under one name. A fresh sample can change the order. CPU figures are a brief sample. GPU figures use NVIDIA driver counters when available. These readings do not explain why a program is using resources.

## Things to try

- “Can you hear me?” and “What time is it?” work locally without a chat model.
- “How hot is my CPU?” uses the local sensors when available.
- “How much video memory do I have left?” uses the NVIDIA driver when available.
- “My game just crashed. Can you look into it?” The chat needs access to the relevant logs.
- “Nightfall status.” “Read the last answer.” “Check permissions.”
- “Change my RGB to blue.” Requires [OpenRGB setup](optional-integrations.md) and a matched voice.

## Teach a correction

With a matched voice, say **“When I say hover craft, I mean Hovercraft.”** For spelling, open **F9 → Voice words** while the microphone is on. Choose **Teach a correction**, enter the short phrase the recognizer produced and then the spelling you want. Select an entry to remove it. Corrections apply to future speech. They do not retry earlier work.

Up to 32 entries live in the private voice profile. Use one to four ordinary English words per side. Some action verbs, credentials, numbers and approval words are reserved. Matching uses whole words, ignores case and does one pass. Voice words never apply during a pending decision or explicit dictation. The underlying speech recognizer remains unchanged. **Forget my voice** also removes corrections.

## Dictate a task

Enroll first. Open the intended chat, check its provider, then use `/linkvoice`. For a dedicated local chat, choose **F9 → Use local Voice chat** after configuring the provider and model. The linked chat stays selected across tab changes. The Nightfall Cortex picker refreshes the link when switching that chat. Check the destination, and use `/linkvoice` again if the refresh fails or you changed the model outside the picker.

Say **“Start dictation”** and speak one short message when prompted. Keep it under 300 characters. Listen for the destination and readback. Say the four digits shown in the linked chat, one digit at a time. You can also say **“Confirm number”** followed by the digits. Say **“Repeat”** to hear it again or **“Cancel”** to discard it. After a follow-up window closes, say the wake phrase again.

## Review one permission

The assistant can read a pending permission aloud when it arrives. To ask again, say **“What needs approval?”** Listen to the entire action. Read the four digits beside **F9** to approve once. If the short form is misheard, try **“Confirm number”** followed by the digits. **“Reject number”** and its digits deny the request. **“Cancel”** leaves the permission pending. A bare “yes” cannot approve it. The linked chat shows the action, four digits and time remaining for five minutes. From another tab, choose **F9 → Pending voice decision**. After the reply window closes, say **“Hey Computer”** again before answering. After expiry, ask **“Check permissions”** for a fresh code if the request is still pending. A cancelled draft must be dictated again. Keep this part of your screen out of public streams. For a lengthy or private command, review the full request on screen before saying the code. Pause briefly between digits. If you answer in the terminal instead, the worker keeps watching the linked chat for later questions and results. See [privacy and security](../SECURITY.md).
