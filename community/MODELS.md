# Nightfall Cortex • Choose a model

Choose a cloud model to get started quickly or a local model to run on your computer.

| If you want to… | Start here | What you need |
| --- | --- | --- |
| Try Nightfall without a model download or leave your GPU free for a game | `/cloud` → a model labeled **OpenCode · free**, if available | Internet and an available free tier |
| Work on your PC without paying for model requests | `/local` → **Qwen 3 · 4B** | Ollama and about 2.5 GB for the model |
| Choose between two NVIDIA cards | [Set up two devices](#set-up-two-devices) | Two separate Ollama servers |

## Open Nightfall Cortex

1. Use the [Windows or Linux download button](https://github.com/clivendon/Nightfall-Relay#start-here). Extract the entire archive.
2. **Windows** — double-click `Install.cmd`, then launch **Nightfall Cortex** from Start. **Linux** — open a terminal in the extracted folder and run `bash install.sh`, then launch `~/.local/bin/larpcode-community`. The command and configuration folder retain their earlier names for upgrades.
3. Type slash commands in **Nightfall’s chat box**. Run commands beginning with `ollama` or `nvidia-smi` in **PowerShell or a Linux terminal**. Type `/setup` in chat to reopen the setup menu.

## Try a free cloud model

1. Select **Choose a free cloud model** on first launch, or type `/cloud` in chat. Pick a model labeled **OpenCode · free** if listed. Follow any sign-in instructions shown by the provider.
2. Check the displayed model name. Send a harmless test such as *Give me three names for a robot cat.*
3. If the picker is empty, check `/models` or `/connect`, or use the local option below. Free models and usage limits can change.

### If you hit a free usage limit (error 429)

Wait until the provider resets your quota, or continue on your computer.

1. If you haven’t installed a model yet, follow [Run on one GPU](#run-on-one-gpu) below.
2. Once the current turn ends, resolve any pending approvals. In the same chat, type `/local`, select your installed model and check the model name.
3. Ask Nightfall to **check what finished and continue from the last completed step**. Check any partial results before repeating a task that changes files or sends messages.

**Privacy tip.** A cloud model can receive chat history, attachments and tool results. Keep sensitive tasks in a local chat. For unrelated online work, start a fresh chat and confirm the provider before sending.

## Run on one GPU

1. Install Ollama for [Windows](https://ollama.com/download/windows) or [Linux](https://ollama.com/download/linux). Start it and run `ollama list`. An empty list is fine. If the CLI cannot connect, open the Ollama app or run `ollama serve` in a separate terminal and keep it open. The default address is `127.0.0.1:11434`.
2. On that same PC, type `/local` in Nightfall. Choose a model already installed or **Download a local model**. Confirm the download, wait for it to finish and select the installed tag.

| Menu choice | Ollama tag | Approximate download | Try it for |
| --- | --- | ---: | --- |
| Qwen 3 · 4B | [`qwen3:4b`](https://ollama.com/library/qwen3:4b) | 2.5 GB | First run, chat and simple edits |
| Qwen 3 · 8B | [`qwen3:8b`](https://ollama.com/library/qwen3:8b) | 5.2 GB | Coding tasks with more memory available |

Download sizes can change. Loading a model also needs working memory for your conversation. Start small and try the larger model if you have room. Only download the model you want.

### Download from a terminal instead

If you already downloaded the model in Nightfall, skip this step. Otherwise, open PowerShell or a Linux terminal and run these commands.

```text
ollama pull qwen3:4b
ollama show qwen3:4b
ollama list
```

### Check your first local reply

1. In `/local`, choose **Refresh installed models** if needed and select the tag. For a different model use **Enter another model tag** under the download menu. Nightfall checks that the installed model supports tools. Avoid tags ending in `:cloud`.
2. Wait for **Local** and the model name. Ask *Explain how a loop works in two sentences.* While Nightfall answers, run `ollama ps`. Its **PROCESSOR** column shows GPU, CPU or a split. If the model uses part of your CPU and feels slow, try the 4B model.
3. After the download, local inference can run without internet. Cloud chat, model downloads, online tools and remote connections still need their respective networks.

## Switch without losing your place

Finish the current turn, queued work and approvals. Use `/local` or `/cloud` in that chat. For a cloud handoff choose **Switch** only if the provider may receive this conversation. **Stay** keeps the current selection. Check the model name before sending another message.

- `/sessions` reopens a previous chat.
- In `/models`, highlight a local model and press **Ctrl+F** to add it to your favorites. `/quick` selects your first local favorite.
- Ollama can keep an idle model in memory. Check `ollama ps`. Once all users of that model have finished, `ollama stop qwen3:4b` releases that tag on the selected server. Its downloaded files remain. See the [Ollama CLI reference](https://docs.ollama.com/cli).

## Set up two devices

Optional for two NVIDIA GPUs on Windows or Linux. Choose one GPU per chat. The two cards run independent model servers and keep separate memory budgets. For example, use **Coding** for project work and **Everyday** on the smaller card while gaming.

### 1. Identify your cards

Run `nvidia-smi -L`. Note which full `GPU-…` identifier belongs to each card. Keep these IDs private. The commands below use ports **11435** and **11436** so an existing default Ollama service can stay on 11434. If either port is busy, choose another unused port and substitute it in the commands and file. See [Ollama GPU selection](https://docs.ollama.com/gpu).

### 2. Start two servers

Open **two new terminal windows**. Run the block for your OS once in each. In the first window enter the coding GPU identifier and `11435`. In the second enter the other GPU identifier and `11436`. Keep both windows open. These settings last only for those processes.

**Linux • Bash**

```bash
read -r -p 'Full GPU UUID including GPU- ' card
read -r -p 'Local port ' port
if [[ $card == GPU-* && $port =~ ^[0-9]{4,5}$ ]]; then
  CUDA_VISIBLE_DEVICES="$card" OLLAMA_HOST="127.0.0.1:$port" OLLAMA_NO_CLOUD=1 ollama serve
else
  echo 'Check the GPU identifier and port.'
fi
```

**Windows • PowerShell**

```powershell
$card = Read-Host 'Full GPU UUID including GPU-'
$port = Read-Host 'Local port'
if ($card -notlike 'GPU-*' -or $port -notmatch '^\d{4,5}$') { throw 'Check the GPU identifier and port' }
$env:CUDA_VISIBLE_DEVICES = $card
$env:OLLAMA_HOST = "127.0.0.1:$port"
$env:OLLAMA_NO_CLOUD = '1'
ollama serve
```

### 3. Add the two choices

Finish any tasks and close Nightfall Cortex. If the desktop service is running, stop it before changing the file. This also disconnects paired clients. On Linux run `~/.local/bin/larpcode-community service stop`. On Windows, open PowerShell in the extracted release folder and run `.\app\larpcode-community.exe service stop`.

Save the following as UTF-8 plain text named `local-engines.json` in the folder below. Back up any existing file first. In Notepad choose **All files** to avoid adding `.txt`.

- **Windows** — `%LOCALAPPDATA%\LarpCodeCommunityData\xdg\config\larpcode-community`
- **Linux** — `~/.config/larpcode-community`
- If you set `XDG_CONFIG_HOME`, use the `larpcode-community` folder inside it.

```json
[
  {"name": "Coding", "port": 11435},
  {"name": "Everyday", "port": 11436}
]
```

Keep the order stable. Saved chats identify the first and second entries by position. GPU assignments come from the two server processes.

### 4. Verify before using your project

Reopen Nightfall Cortex. Type `/local`, choose **Coding**, then select or download `qwen3:8b`. Send a short test and watch `nvidia-smi`. Once the turn finishes, choose **Everyday** and `qwen3:4b` and repeat. Look for the intended card’s memory use rising. On Linux, servers started by your user may have a different model library from a system service. Check the installed tags before downloading again.

To check a specific server, open a third terminal and change the port as needed.

- **Linux** — `OLLAMA_HOST=127.0.0.1:11435 ollama ps`
- **Windows** — run `$env:OLLAMA_HOST = '127.0.0.1:11435'` and then `ollama ps` in that window.

After a reboot, repeat step 2 before using the two choices. To return to one server, finish all tasks, close the app, stop its service as above and move `local-engines.json` aside. Press **Ctrl+C** in each server window you started. Reopen Nightfall and confirm the model in each existing chat.
