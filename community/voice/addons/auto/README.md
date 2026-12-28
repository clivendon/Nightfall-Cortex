# Optional GPU routing for LarpCode Community

Use the [one or two GPU setup guide](../../docs/gpu-setup.md) for Linux configuration, installation, verification and rollback. The installer leaves Auto disabled. It needs two local NVIDIA cards, two user-owned Ollama servers pinned to different full GPU UUIDs and the dedicated `local-auto` provider. Use the same saved assistant chat for typing and [Voice](../../README.md).

| Request | Route |
| --- | --- |
| Everyday questions, monitoring, attachments or secondary requests | Assistant GPU |
| Coding, review, debugging or a short coding follow-up | Coding GPU if free and verified |
| Steam game, other heavy graphics work, low memory or uncertain coder placement | Automatic work stays on the assistant |
| “Use the assistant GPU” or “Don't use the main GPU” | Assistant even for code |
| “Use the coding GPU” or “Use the 5080” with a configured alias | Coding GPU or a visible error if unavailable |
| Conflicting choices or requesting the text coder with attached files | Ask again with one card and plain text |
| Unverified assistant | Stop and report a configuration issue |

The English rules recognize explicit instructions in the current turn. A new automatic turn may use a different model. Quoted examples, code blocks and appended voice readings are ignored. The alias lists let you add your own short labels. Keep them unique. The plugin checks placement again between long steps and never moves a running generation. Each model fits on its own card. It does not pool VRAM, download weights or choose a cloud model.

Game and load checks are heuristics. The selected endpoint and timestamp appear in a private runtime file keyed by a hash of the session ID. Text goes through a local helper on stdin. Auto stores no transcripts. The plugin only routes the configured provider. Other providers, plugins and web tools retain their own policies.

From the source checkout root, run `python3 -IB -m unittest discover -s community/voice/addons/auto`. All hardware, services and prompts are simulated. The transport test uses Node.js 22.13+ with built-in TypeScript stripping.
