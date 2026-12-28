# Sable Relay Voice for Windows

**Windows terminal preview** for Sable Relay v1.1.2 on 64-bit Windows 10 or 11. Dictate one message, edit it in your chat, then hear a short reply. The microphone stays off until you ask to use it. Speech uses Windows, so the add-on itself needs no GPU, Python, model download or Linux installation.

## Start here

1. Extract the Sable Relay Windows ZIP. Run **Install.cmd** in the top-level folder.
2. In Windows Sound settings, choose your microphone and headphones as the default input and output.
3. Open **Sable Relay** in Start. F9 is included.
4. Type **/voice** and choose **Test speaking voice**, then **Test microphone**. The microphone test displays one line without sending anything to a chat.
5. Pick a model. Send one typed message, wait for its answer and leave the chat open. Press **F9**, wait for **Listening**, then speak one sentence. Review the text, saved agent and model. **Enter** sends the edited draft. **Esc** discards it.
6. Leave the tab in front to hear the result. **F9** stops listening or speaking. A submitted task keeps running. Use **/readreply** to hear the most recent answer again. Review permissions on screen.

When switching between Plan and Build, send a typed message with the new selection first. The voice prompt uses the chat's saved agent. If the review shows a different agent than you want, press Esc.

## Make it work for you

- **/voice → Practice dictation** checks four lines against what Windows actually heard. Try again as often as you like. Only first attempts count. Compare with your last round. The add-on retains the count and last score.
- **/voice → Voice words** lets you teach a name or remove a saved correction. For example, teach it to change “penguin” to “PengVIn” in drafts. These corrections apply only to text shown for your review.
- **/voice → Dictate with a text reply** keeps the response quiet. The other modes play on the Windows default output, which other apps might capture.
- For a single graphics card, start with one model. You can try the plugin with your existing provider. For an optional local model, install [Ollama for Windows](https://ollama.com/download/windows), download a small model such as **qwen3:4b** using **ollama pull qwen3:4b**, and confirm its tag with **ollama list**. See the separate local model example in the source guide. A local model shares memory with games.

## Privacy and limits

The plugin uses installed Windows speech recognition and synthesis. It keeps no microphone archive. Practice never sends a chat message. Saved name pairs and practice scores use Sable Relay's plugin storage. Never teach it secrets. Normal sent text enters the chat history and may go online through the selected provider. Check permissions and model selection before sending. The extension has no automatic permission approval.

This preview does not provide the Linux wake word, speaker identification, adaptive voice profile or automatic GPU routing. Dictation practice measures recognition and helps tune word corrections. It cannot guarantee that Windows retrains its speech engine. Hardware testing on a Windows PC is still needed.

## Troubleshooting and removal

- **No voice menu** - open the Sable Relay terminal and try `/voice` if another application uses F9.
- **No speech** - check Windows desktop microphone access, speech language, installed voices and default audio devices. This preview expects Windows PowerShell 5.1 with System.Speech. If unavailable, typing still works.
- **Removal** - the Sable Relay uninstaller leaves preferences in place. Clear saved corrections in Voice words first if you want to erase them.

[Microsoft speech recognition](https://learn.microsoft.com/en-us/dotnet/api/system.speech.recognition.speechrecognitionengine?view=netframework-4.8.1)
