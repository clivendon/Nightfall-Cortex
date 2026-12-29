# Privacy and security

**Windows terminal preview** uses one utterance per request and speaks on the Windows default output. Practice scores and explicitly saved name corrections live in terminal plugin storage. Review the agent, provider and text before sending. Windows approvals stay on screen. See [Windows setup and removal](addons/windows/README.md).

## Linux hands-free worker

The local profile includes any short word pairs you explicitly teach. Never teach private details or credentials. The same-user socket can display a pending code or manage word pairs. Avoid sharing the terminal during approvals. The code expires after five minutes, and a decision still needs a voice match and an unchanged request. Voice matching is fallible, including with recorded or synthesized speech.

## What stays on the computer

The user service listens on the selected physical microphone while active. Training pauses wake listening and captures a line only after you press Enter. Saving starts the worker. Closing the terminal can leave it running. Use **F9 → Pause microphone** or `systemctl --user stop larpcode-voice.service` to stop it outside training.

The worker processes audio in memory. It logs status and timing, keeps a short conversation in memory and makes a recent answer available to the terminal. It has no recording archive. Other software may independently capture the mic, screen, headphone leakage or system audio. A selected output name cannot establish which device is plugged into a jack.

The runtime in `~/.local/share/larpcode-voice` contains private device settings, session references and preferences. **Treat identity/profile.json as sensitive biometric data.** It contains voice vectors, progress, scores and update metadata. The directory should have mode 0700 and the profile 0600. **Forget my voice** removes the active profile. This leaves host chats, independent backups and external provider history in place.

## What can leave the computer

Setup retrieves dependencies and public models. At runtime, optional Ollama requests can include recognized text, recent context and hardware readings. Only configure a trusted local endpoint and model. A loopback service can itself forward requests online. The local provider classification depends on your settings. A matched, linked voice can send open-ended questions to the chat. A follow-up may include the last local reading in a dedicated local conversation with quick diagnostics enabled.

While enabled with a profile, the worker checks the linked chat for updates and can speak results from typed tasks. The worker may read the immediately preceding answer when a recap request produces a voice capability disclaimer. A linked chat keeps messages in normal Nightfall Cortex history and uses the selected provider and tools. A confirmed task may send text or files to external services. Check the destination and review permissions. Avoid dictating credentials. Pattern checks can miss sensitive content.

## Control boundaries

- Before enrollment, nearby speakers can trigger local questions. Voice tasks, permission decisions and RGB actions require a voice match. Matching is fallible. A recording, similar speaker or synthesized voice may pass.
- Dictation and supported one-use permissions require the current spoken number. The number helps confirm intent. It cannot prove identity. For an action too long or sensitive to read aloud, the prompt directs you to review the full request on screen before speaking its code. A permission can execute a command with your user privileges. Review sensitive operations directly in Nightfall Cortex.
- The dedicated Voice chat allows file listing and search. Other tool calls use its permission rules. Existing chats retain their own permissions.
- Optional `quick_diagnostics` bypasses the send readback for some requests in the dedicated local chat. Its keyword filter cannot guarantee a task is read-only. It defaults to false. Optional OpenRGB changes can apply immediately after voice matching.
- The local control socket checks the connecting user. Other processes under the same account are in the trust boundary.

## Reporting problems

For ordinary bugs, [open an issue](https://github.com/clivendon/Nightfall-Relay/issues) with a short description, operating system, host version and steps using dummy data. Never attach your runtime, host config, voice profile, account recovery codes, complete logs, chat database or raw recordings.

For a potential vulnerability, use **Security → Report a vulnerability** if available. If you cannot find a private reporting option, ask the maintainer for a secure contact method without posting sensitive details in an issue.
