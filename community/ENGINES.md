# Choose your local GPU

With one Ollama service, the default is `127.0.0.1:11434`. Type `/local`, choose a tag and wait for the local model name before sending a message.

With two services, first start a separate Ollama server on each GPU. The [GPU guide](voice/docs/gpu-setup.md) covers GPU UUIDs, memory and launch commands on Linux. Make sure each server reports the intended GPU independently. Menu labels identify your configured ports. Changing a label does not move a running model.

## Show two devices in the picker

Finish your current turn, close Nightfall Cortex and stop its background server with `larpcode-community service stop` if running. Save the following example as `local-engines.json` in your Nightfall Cortex configuration folder. Use the actual ports assigned to your servers. Neither account credentials nor GPU UUIDs belong here.

- Linux uses `~/.config/larpcode-community`.
- Windows uses `%LOCALAPPDATA%\LarpCodeCommunityData\xdg\config\larpcode-community`.
- When `XDG_CONFIG_HOME` is set, use its `larpcode-community` subdirectory.

```json
[
  {"name": "Coding GPU", "port": 11435},
  {"name": "Assistant GPU", "port": 11434}
]
```

Only loopback connections and distinct ports from 1024 through 65535 are supported. Keep the order stable because saved sessions use the first and second slots, called `ollama` and `ollama-side`. The optional Linux voice setup uses the first slot for direct local answers. Linked chats use the model saved in the selected session.

Open Nightfall Cortex and type `/local`. Choose a device and then a model. Use `/quick` to switch to your first favorited local model. To free the coding card for a game, switch to the assistant or type `/cloud` after a turn. Ollama can keep models in memory after a request, so allow time for its keep-alive timer. This switch never unloads an unrelated job. Automatic routing is a [separate opt-in](voice/addons/auto/README.md).

To restore the default, stop Nightfall Cortex and its service, move the configuration file aside and reopen the app. Recheck the model assigned to any old chat before continuing.
