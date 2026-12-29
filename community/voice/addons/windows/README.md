# Nightfall Cortex Voice for Windows

**Windows terminal preview** for Nightfall Cortex on 64-bit Windows 10 or 11. Dictate one message, edit it in your chat, then hear a short reply. The microphone stays off until you ask to use it. Speech uses Windows, so the add-on itself needs no GPU, Python, model download or Linux installation.

## Start here

1. Extract the Nightfall Cortex Windows ZIP. Run **Install.cmd** in the top-level folder.
2. In Windows Sound settings, choose your microphone and headphones as the default input and output.
3. Open **Nightfall Cortex** in Start. Press **F9** or type **/voice** to open the menu. Neither starts the microphone.
4. Type **/voice** and choose **Test speaking voice**, then **Test microphone**. The microphone test displays one line without sending anything to a chat.
5. Pick a model. Send one typed message, wait for its answer and leave the chat open. Press **F9**, choose **Ask now**, wait for **Listening**, then speak one sentence. Review the text, saved agent and model. **Enter** sends the edited draft. **Esc** discards it.
6. Use **/dictate** to skip the menu next time. Leave the tab in front to hear the result. **F9** stops listening or speaking. A submitted task keeps running. Use **/readreply** to hear the most recent answer again. Review permissions on screen.

**If a voice draft appears by mistake, press Esc.** You can type your message in the chat instead. The one-line draft shows what Windows heard. The word **build** is the name of the mode that will handle your request. It does not mean the app is installing an update.

When switching between Plan and Build, send a typed message with the new selection first. The voice prompt uses the chat's saved agent. If the review shows a different agent than you want, press Esc.

## Make it work for you

Press **F9** to open **Voice controls**. The microphone stays off until you pick an action that uses it.

- **Train my voice** walks you through 30 lines. Wait for **Listening** before reading each line. Retry a missed line or continue. Choose **Save scores** at the end to set your baseline.
- **Practice my voice** offers 6 practice lines and 6 checks. No practice phrase can send a message or approve anything.
- **My training results** compares your latest first-try scores with your first saved round. Windows measures the words it understood. Use **Voice words** to fix recurring spelling errors.
- **Forget my voice** clears saved scores after confirmation. Saved word corrections stay available separately.
- **Voice words** lets you teach a name or remove a saved correction. For example, teach it to change “penguin” to “PengVIn” in drafts. These corrections apply only to text shown for your review.
- **Dictate with a text reply** keeps the response quiet. The other modes play on the Windows default output, which other apps might capture.
- For a single graphics card, start with one model. You can try the plugin with your existing provider. For an optional local model, install [Ollama for Windows](https://ollama.com/download/windows), download a small model such as **qwen3:4b** using **ollama pull qwen3:4b**, and confirm its tag with **ollama list**. See the separate local model example in the source guide. A local model shares memory with games.

## Privacy and limits

The plugin uses installed Windows speech recognition and synthesis. Training saves scores only when you choose Save scores. It keeps no microphone archive. Practice never sends a chat message. Saved name pairs and practice scores use Nightfall Cortex's plugin storage. Never teach it secrets. Normal sent text enters the chat history and may go online through the selected provider. Check permissions and model selection before sending. The extension has no automatic permission approval.

This preview does not provide the Linux wake word, speaker identification, adaptive voice profile or automatic GPU routing. Dictation practice measures recognition and helps tune word corrections. It cannot guarantee that Windows retrains its speech engine. Hardware testing on a Windows PC is still needed.

## Troubleshooting and removal

- **No voice menu** - open the Nightfall Cortex terminal and try `/voice` if another application uses F9.
- **Practice misses words** — Select **F9 → Test microphone**. Read one sentence after “Listening” and check the transcript. If you see unrelated words, confirm the default microphone and speech language in Windows. Training uses an installed English recognizer for the English exercises and allows longer pauses. Free dictation keeps your Windows language. For an unfinished sentence, try a shorter pause where the retry screen says recognition stopped.
- **No speech** - check Windows desktop microphone access, speech language, installed voices and default audio devices. This preview expects Windows PowerShell 5.1 with System.Speech. If unavailable, typing still works.
- **Removal** - the Nightfall Cortex uninstaller leaves preferences in place. Clear saved corrections in Voice words first if you want to erase them.

[Microsoft speech recognition](https://learn.microsoft.com/en-us/dotnet/api/system.speech.recognition.speechrecognitionengine?view=netframework-4.8.1)
