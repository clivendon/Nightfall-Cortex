# Voice training on Windows and Linux

Press **F9** or type **/voice**. Choose **Train my voice** for the 30-line first round or **Practice my voice** for 12 shorter exercises. Check **My training results** to compare scores. **Voice words** saves corrections for names.

On **Windows**, wait for **Listening**, read the line and choose whether to retry a miss. Choose **Save scores** at the end to keep the results. Windows measures dictation accuracy. It does not build a voice identity profile or grant approvals. See the [Windows guide](../addons/windows/README.md).

On **Linux**, the optional voice setup can also learn to recognize your voice. The remaining steps on this page are for Linux.

Choose **Train my voice** in the Nightfall Cortex voice menu. Use the microphone and distance you normally use. Turn down nearby speakers and wait until **Listening** appears before reading each prompt. Press **Enter** for the next line.

- **Lines 1–3** establish the original voice reference. You can press **S** to save as soon as you finish these three.
- **Lines 4–20** add examples of short requests, conversation and numbers. If a line is too quiet, too loud or too different from the reference, try it again. A longer prompt may appear.
- **Lines 21–30** measure recognition on fresh speech. A missed match counts toward the result. These readings never change the reference or the practice averages.

Press **S** to save your progress. Reopen training to continue on the next line. Cancel to discard changes since your last save. After a complete round, training starts again on line 4 while preserving your original reference. To replace the original reference, forget the saved profile first.

The result compares how often the original reference and the trained profile accepted the same test recordings. For example, **Trained 8/10** means eight of your ten test readings matched. It tells you nothing about how often another speaker might pass. The test uses voice characteristics alone. It skips speech-to-text and executes no requests, including the sample confirmations. Peak level is in dBFS. A reading close to zero can mean the microphone gain is too high.

## Prepare the local model

The standard `--setup-voice` installer handles this step. Only follow these instructions for a manual installation from source.

The speaker installer needs Linux, Python with pip and NumPy, and network access during setup. The pinned wheels cover glibc Linux on x86-64 and ARM64 with standard CPython 3.10–3.15. Use the same interpreter as the installed voice service. Set `TARGET` to the private installation directory containing `engine.py`. From the repository root run

```sh
"$TARGET/.venv/bin/python" -IB community/voice/scripts/prepare-speaker.py "$TARGET"
```

This downloads the [WeSpeaker VoxCeleb ResNet34 model](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models) to `identity/wespeaker.onnx`. The [WeSpeaker contributors](https://github.com/wenet-e2e/wespeaker/blob/master/docs/pretrained.md) provide this model under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The filename changes and the contents remain unchanged. Its pinned SHA-256 is `6928c40c3b5c695352998c261cb6f2250c4e52a991e324c0f63c2e10fe7c31f8`.

The installer checks the model and pinned wheels for [sherpa-onnx](https://pypi.org/project/sherpa-onnx/2.0.4/) and [sherpa-onnx-core](https://pypi.org/project/sherpa-onnx-core/2.0.4/) 2.0.4. It checks that CPU inference can load the model before replacing the dedicated `identity/lib` runtime directory. Keep other files out of that directory. The microphone stays closed during installation. The audio helpers and microphone configuration are separate prerequisites for actual recording.

## Practice between sessions

Choose **F9 → Practice my voice** after enrollment. Press **Enter**, wait for **Listening** and speak normally. Try a different time of day or a natural change in your speaking pace. Give the microphone a clear sample without other people talking over you.

The first six lines update a proposed copy of your short, conversational and number examples. The next six compare both profiles using separate speech. The text rotates between sessions. A test line is never used for learning. A result like **Current 4/6 → With practice 6/6** means the new profile accepted two more of those readings. It measures speaker matching. Use **Voice words** for spelling mistakes.

Press **S** to keep the update or **Esc** to discard it. The app keeps the existing profile if a previously accepted test line fails, fewer than four new checks pass, or the profile changed outside practice. Your initial reference, automatic learning, vocabulary, approval thresholds and original 30-line progress are preserved. The last six saved score summaries and a lifetime session count stay in your profile. No raw practice recordings or transcripts are saved. Open **F9 → My training results** to see your latest scores.

## Privacy and recovery

The file `identity/profile.json` contains sensitive biometric data. Keep the directory private (0700) and the file readable and writable only by its owner (0600). It stores a fixed voice reference, a moving reference, up to three practice averages, progress, aggregate scores, peak level and update metadata. Training retains no raw recordings or transcripts on disk. After enrollment, high-confidence longer requests can update the moving reference at most once every 90 seconds. Confirmation turns never update it.

A similar speaker, a recording or a synthetic voice may pass. Use explicit confirmation for sensitive actions. Keep profiles out of source control, support bundles and shared folders.

With the service stopped, these commands show aggregate results or remove the saved profile. Forgetting a profile discards all training progress. The next training session begins at line 1.

```sh
"$TARGET/.venv/bin/python" -IB "$TARGET/training_result.py"
# Only run this to erase the enrolled profile
"$TARGET/.venv/bin/python" -IB "$TARGET/forget_voice.py"
```
