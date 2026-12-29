# Local chat on one or two NVIDIA GPUs

**One card** uses the built-in Ollama provider. **Two cards** can use an optional Linux plugin called Auto. It routes everyday questions to a small local assistant and coding work to a larger local model when the second card is available. Each model must fit on its own card. Auto never selects an external provider.

The clock, microphone, speech and supported sensor questions work without a chat model. If you want hands-free control, complete [Linux voice setup](install.md) before creating the Auto directory. You can skip the chat model during voice setup and add one later. Typing works independently.

## Prepare Ollama

Use your normal desktop account. Check available cards, memory and listeners before starting a server.

```bash
nvidia-smi --query-gpu=name,uuid,memory.free --format=csv
ss -ltn | grep -E ':(11434|11435)[[:space:]]' || true
```

Keep UUIDs private. By default the built-in provider uses `127.0.0.1:11434`. If you already have a suitable server there, reuse it. Leave existing listeners alone. Auto requires **two servers owned by your user**, pinned with full GPU UUIDs and cloud access disabled. For Auto only, you can choose two unused ports instead and update the commands, provider and Auto settings together.

If the port is free, run this in terminal A. Choose your only GPU or the smaller card you want available while gaming. Keep the terminal open.

```bash
read -r -p 'Assistant GPU UUID including GPU- ' SIDE_CARD
CUDA_VISIBLE_DEVICES="${SIDE_CARD:?}" OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve
```

In another terminal, check for a local model with tool support. Use exact installed tags throughout. The examples are optional downloads. Review disk space and licenses before pulling weights.

```bash
OLLAMA_HOST=127.0.0.1:11434 ollama list
# OLLAMA_HOST=127.0.0.1:11434 ollama pull qwen3:4b
OLLAMA_HOST=127.0.0.1:11434 ollama show qwen3:4b
```

## One GPU

Open Nightfall Cortex. Select **Ollama** and the installed tag in the model picker. The fork discovers local models on the default port. Skip the plugin, custom provider and second server. Continue to [connect Voice](#connect-voice) or [verify](#verify-the-setup).

A game and local model share one card. Finish model work before gaming if memory is tight. To pause new local **voice** requests, create an empty `~/.local/share/larpcode-voice/pause-model` file in the installed voice directory. Remove that file to resume. Typed requests, a running generation and existing GPU allocations are unaffected.

## Two GPUs

For manual selection, use Nightfall Cortex’s built-in `/local` picker. Its optional `local-engines.json` is separate from Auto. Follow the steps below only if you want per-request routing.

Auto requires the Linux Nightfall Cortex fork, Python 3.12+, psutil 6 or 7 and NVIDIA drivers with `nvidia-smi pmon`. It uses the Voice virtual environment if installed. For typing alone, check `python3 -IB -c 'import psutil'` and install psutil through your distribution if needed.

Start a second server in terminal B. Choose the larger card, using its full UUID. The short keep-alive lets this separate Ollama instance release idle weights sooner.

```bash
read -r -p 'Coding GPU UUID including GPU- ' CODING_CARD
CUDA_VISIBLE_DEVICES="${CODING_CARD:?}" OLLAMA_HOST=127.0.0.1:11435 OLLAMA_NO_CLOUD=1 OLLAMA_KEEP_ALIVE=60s ollama serve
```

In a third terminal, check the coding server, tool support and counters.

```bash
OLLAMA_HOST=127.0.0.1:11435 ollama list
# OLLAMA_HOST=127.0.0.1:11435 ollama pull qwen2.5-coder:7b
OLLAMA_HOST=127.0.0.1:11435 ollama show qwen2.5-coder:7b
nvidia-smi pmon -s um -c 1
```

### Install Auto

Finish active work, pause voice and close Nightfall Cortex. Back up your configuration privately. Run these Bash commands **from the source checkout root**, or start in the extracted Linux release's `app/` directory. Both contain `community/voice`. If an Auto directory already exists, review it before updating.

```bash
umask 077
SOURCE=community/voice/addons/auto
TARGET="$HOME/.local/share/larpcode-voice"
test -f "$SOURCE/settings.example.json" &&
  mkdir -p "$TARGET" &&
  mkdir "$TARGET/auto" &&
  cp "$SOURCE"/{dispatch,game_guard,intent}.py "$TARGET/auto/" &&
  cp "$SOURCE/settings.example.json" "$TARGET/auto/settings.json"
```

Edit `$TARGET/auto/settings.json`. Match each port and model tag. Keep the provider ID `local-auto`. Use two different tags.

| Setting | Purpose |
| --- | --- |
| `side.aliases`, `coder.aliases` | Optional, distinct labels of 2–24 letters or digits. For example, enter `["4060"]` on the assistant and `["5080"]` on the coding card if those are your cards. These are speech and typing hints. The server UUIDs control physical assignment. |
| `cold_free_mib` | Minimum free memory before loading the coder. Include weights, context and desktop headroom. The example uses 8192 MiB. |
| `warm_free_mib` | Minimum free memory with that model already loaded. The example uses 1536 MiB. |
| `game_processes` | Additional executable basenames such as `["example-game.exe"]` for games the automatic checks miss. |

Merge the following into `$XDG_CONFIG_HOME/larpcode-community/opencode.json` (normally `~/.config/larpcode-community/opencode.json`). If you already use `opencode.jsonc`, edit that file instead. Preserve existing providers and permissions. The placeholder key stays local. Use the assistant port for `baseURL`. Code Mode needs no configuration change for this plugin.

```json
{
  "providers": {
    "local-auto": {
      "package": "@opencode/ai/providers/openai-compatible",
      "name": "Local Auto",
      "settings": {"provider": "local-auto", "baseURL": "http://127.0.0.1:11434/v1", "apiKey": "demo"},
      "models": {
        "qwen3:4b": {"name": "Assistant", "capabilities": {"tools": true}},
        "qwen2.5-coder:7b": {"name": "Coder", "capabilities": {"tools": true}}
      }
    }
  }
}
```

Install both plugin files under Nightfall Cortex's config root. Use the same shell as above.

```bash
PLUGIN="${XDG_CONFIG_HOME:-$HOME/.config}/larpcode-community/plugins/larpcode-auto"
mkdir -p "$(dirname "$PLUGIN")" &&
  mkdir "$PLUGIN" &&
  cp "$SOURCE"/{server.ts,tui.tsx} "$PLUGIN/"
```

Reopen Nightfall Cortex. In the full model picker, select **Local Auto → Assistant**. The `/local` picker is for manual Ollama profiles. Leave this selected for both kinds of work. The plugin selects a model per request and preserves the saved chat. Selecting another provider leaves Auto. Use the [verification steps](#verify-the-setup) before relying on routing.

## Connect Voice

Skip this section for typing alone. With the mic paused, edit `~/.local/share/larpcode-voice/settings.json`. Retain the installer's audio, binary, workspace and service paths.

| Voice setting | One GPU | Two GPUs |
| --- | --- | --- |
| `local_provider` | `"ollama"` | `"local-auto"` |
| `local_model` | `"qwen3:4b"` | `"qwen3:4b"` |
| `ollama_port` | `11434` | Assistant port |
| `ollama_model` | `"qwen3:4b"` | Assistant tag |
| `quick_diagnostics` | `false` | `false` |

For Auto, verify your provider points to loopback before marking it local. Voice checks the selected tag on the configured assistant port and verifies the provider and model use the local OpenAI-compatible endpoint. Link the assistant model when using Auto. The routing plugin chooses the coding model for appropriate turns. Other plugins, web tools and cloud chats have separate network policies.

Restart listening through **F9** and [enroll](training.md) if needed. Open a saved, idle chat with the intended model and type `/linkvoice`. Use `/voicechat` to return to it. Relink after changing models. **F9 → Use local Voice chat** creates a dedicated chat on first use. Existing dedicated chats keep their saved model. Unlinked voice conversation goes directly to the assistant and skips Auto.

## Verify the setup

1. Type “How much RAM is free?” and then “Write a Python function to add two numbers.” One card handles both. Auto should show **Local assistant**, then **Local coder** if available. Spoken sensor checks can run entirely on the CPU.
2. Type “Use the assistant GPU to review this function.” Confirm the assistant handled it. For a strict larger-card request, try “Use the coding GPU to review my project.” A busy or unverified coding GPU pauses this request. Use a configured alias like “Use the 5080” if you prefer.
3. The footer reports the selected endpoint for up to five minutes. Check actual placement during generation.

```bash
OLLAMA_HOST=127.0.0.1:11434 ollama ps
# Dual GPU only
# OLLAMA_HOST=127.0.0.1:11435 ollama ps
nvidia-smi
```

4. With voice enabled, say “Hey Computer,” wait for the chime and ask “What time is it?” Then dictate a harmless coding question. Check the chat and approval digits before confirming.
5. During the next game, repeat the automatic coding test. Expect **Assistant · coder busy**. Add an undetected game's executable basename to `game_processes` and restart the idle host. Detection is approximate. Running generations can finish and their weights can stay loaded. Auto never evicts another job.

| Symptom | Check |
| --- | --- |
| **Check local servers** | Check the assistant tag, account, port, full GPU UUID and server environment. |
| **Assistant · check coder** or **Check coding GPU** | Check distinct GPU assignments, the coder tag and driver counters. |
| **Assistant · coder busy** or **Coder busy · paused** | Check VRAM, other models, games and graphics clients. An explicit larger-card request waits for you to retry. |
| **Check GPU request** | Use one explicit card and plain text. Attachments use the assistant and require a compatible model. |
| No Auto label | Check the selected provider, both plugin files, exact tags and `XDG_RUNTIME_DIR`. Confirm placement with the driver. |

## Stop or roll back

Pause the mic with F9. After pending work finishes, choose the original provider and close Nightfall Cortex. Move the installed `larpcode-auto` directory outside the plugins directory. Restore the saved settings, reopen Nightfall Cortex and relink the intended chat. Stop only your foreground servers with **Ctrl+C** in the corresponding terminals. These commands create no Ollama startup services. See [Auto details](../addons/auto/README.md) and [Voice removal](install.md#stop-or-remove).
