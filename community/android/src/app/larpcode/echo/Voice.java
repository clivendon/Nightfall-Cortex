package app.larpcode.echo;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Application;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import java.util.ArrayList;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.Consumer;

/** A single foreground dictation or local readback. Only the owner can submit text. */
final class Voice implements Application.ActivityLifecycleCallbacks {
    private final Activity activity;
    private final Consumer<String> transcript, status;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final AtomicLong generation = new AtomicLong();
    private volatile boolean paused, closed;
    private SpeechRecognizer mic;
    private AlertDialog consent;
    private TextToSpeech speaker;
    private final EchoClient client;
    private final ExecutorService audio = Executors.newSingleThreadExecutor();
    private HeartPlayer heart;
    boolean preferHeart;
    Runnable afterSpeech=()->{};

    Voice(Activity a, EchoClient client, Consumer<String> finalTranscript, Consumer<String> status) {
        this.activity = a;
        this.client = client;
        this.transcript = finalTranscript;
        this.status = status;
        a.getApplication().registerActivityLifecycleCallbacks(this);
    }

    private boolean current(long turn) {
        return generation.get() == turn && !closed && !paused
                && !activity.isFinishing() && !activity.isDestroyed();
    }

    private void release() {
        if (heart != null) { heart.close(); heart = null; }
        if (consent != null) { consent.dismiss(); consent = null; }
        if (mic != null) {
            try { mic.cancel(); } catch (RuntimeException ignored) {}
            mic.destroy();
            mic = null;
        }
        if (speaker != null) {
            try { speaker.stop(); } catch (RuntimeException ignored) {}
            speaker.shutdown();
            speaker = null;
        }
    }

    void stop() {
        long turn = generation.incrementAndGet();
        activity.runOnUiThread(() -> { if (turn == generation.get()) release(); });
    }

    void close() {
        if (closed) return;
        closed = true;
        audio.shutdownNow();
        stop();
        activity.getApplication().unregisterActivityLifecycleCallbacks(this);
    }

    private void finish(long turn, String message) {
        if (!current(turn)) return;
        stop();
        if (message != null) status.accept(message);
    }

    void listen() {
        if (closed || paused) return;
        long turn = generation.incrementAndGet();
        activity.runOnUiThread(() -> {
            if (!current(turn)) return;
            release();
            if (Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(activity)) {
                startMic(turn, true);
            } else {
                offerSystemMic(turn);
            }
        });
    }

    private void offerSystemMic(long turn) {
        if (!current(turn)) return;
        if (!SpeechRecognizer.isRecognitionAvailable(activity)) {
            finish(turn, "Speech recognition is unavailable on this phone.");
            return;
        }
        consent = new AlertDialog.Builder(activity)
                .setTitle("Use Android speech recognition once?")
                .setMessage("On-device recognition is unavailable. Your phone’s speech provider may send audio to its servers. You can type instead.")
                .setPositiveButton("Use once", (dialog, which) -> startMic(turn, false))
                .setNegativeButton("Cancel", (dialog, which) -> finish(turn, "Dictation cancelled."))
                .setOnCancelListener(dialog -> finish(turn, "Dictation cancelled."))
                .show();
    }

    private void startMic(long turn, boolean local) {
        if (!current(turn)) return;
        try {
            mic = local ? SpeechRecognizer.createOnDeviceSpeechRecognizer(activity)
                        : SpeechRecognizer.createSpeechRecognizer(activity);
            final SpeechRecognizer source = mic;
            mic.setRecognitionListener(new RecognitionListener() {
                private boolean active() { return current(turn) && mic == source; }
                public void onReadyForSpeech(Bundle params) {
                    if (active()) status.accept(local ? "Listening on this phone…" : "Listening with Android…");
                }
                public void onEndOfSpeech() { if (active()) status.accept("Transcribing…"); }
                public void onResults(Bundle results) {
                    if (!active()) return;
                    ArrayList<String> lines = results == null ? null :
                            results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    if (lines != null) for (String line : lines) {
                        if (line == null || line.trim().isEmpty()) continue;
                        stop();
                        transcript.accept(line.trim());
                        return;
                    }
                    finish(turn, "I missed that. Tap the mic to retry.");
                }
                public void onError(int error) {
                    if (!active()) return;
                    if (local && (error == SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE
                            || error == SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED)) {
                        // Invalidate this recognizer before showing a new, explicit choice.
                        long retry = generation.incrementAndGet();
                        release();
                        offerSystemMic(retry);
                    } else if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                        finish(turn, "Allow microphone access for dictation.");
                    } else {
                        finish(turn, "I missed that. Tap the mic to retry or type your message.");
                    }
                }
                public void onBeginningOfSpeech() {}
                public void onRmsChanged(float rms) {}
                public void onBufferReceived(byte[] b) {}
                public void onPartialResults(Bundle b) {}
                public void onEvent(int event, Bundle b) {}
            });
            Intent request = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                    .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                    .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false);
            mic.startListening(request);
        } catch (RuntimeException unavailable) {
            if (!current(turn)) return;
            if (local) {
                long retry = generation.incrementAndGet();
                release();
                offerSystemMic(retry);
            } else finish(turn, "Android speech recognition is unavailable.");
        }
    }

    private static android.speech.tts.Voice offlineVoice(TextToSpeech engine) {
        Set<android.speech.tts.Voice> voices = engine.getVoices();
        android.speech.tts.Voice choice = null;
        if (voices != null) for (android.speech.tts.Voice v : voices) {
            if (v == null || v.isNetworkConnectionRequired() || !"en".equals(v.getLocale().getLanguage())
                    || (v.getFeatures() != null && v.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED))) continue;
            if (choice == null || (Locale.US.equals(v.getLocale()) && !Locale.US.equals(choice.getLocale()))
                    || (v.getLocale().equals(choice.getLocale()) && v.getQuality() > choice.getQuality())) choice = v;
        }
        return choice;
    }

    void speak(String text) {
        if (closed || paused || text == null || text.trim().isEmpty()) return;
        long turn = generation.incrementAndGet();
        activity.runOnUiThread(() -> {
            if (!current(turn)) return;
            release();
            if (text.length() > TextToSpeech.getMaxSpeechInputLength()) {
                finish(turn, "That reply is too long for readback. Select a shorter passage.");
                return;
            }
            if (!preferHeart) { phoneVoice(turn, text); return; }
            status.accept("Preparing · Heart");
            heart = new HeartPlayer(client, audio, text, () -> {
                if (current(turn)) status.accept("Speaking · Heart");
            }, () -> {
                if (!current(turn)) return;
                finish(turn, null);
                afterSpeech.run();
            }, remaining -> phoneVoice(turn, remaining));
            heart.fetch();
        });
    }

    private void phoneVoice(long turn, String text) {
        if (!current(turn)) return;
        status.accept("Speaking · Android");
        try {
            speaker = new TextToSpeech(activity.getApplicationContext(), code ->
                    main.post(() -> play(turn, text, code)));
        } catch (RuntimeException e) { finish(turn, "Readback is unavailable."); }
    }

    private void play(long turn, String text, int code) {
        if (!current(turn) || speaker == null) return;
        try {
            android.speech.tts.Voice choice = code == TextToSpeech.SUCCESS ? offlineVoice(speaker) : null;
            if (choice != null && speaker.setVoice(choice) == TextToSpeech.SUCCESS && choice.equals(speaker.getVoice())) {
                speaker.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    public void onStart(String id) {}
                    public void onDone(String id) { main.post(() -> {
                        if(!current(turn))return;
                        finish(turn,null);afterSpeech.run();
                    }); }
                    public void onError(String id) { main.post(() -> finish(turn, "Readback failed.")); }
                });
                if (!current(turn)) return;
                if (speaker.speak(text, TextToSpeech.QUEUE_FLUSH, null, "echo-" + turn) == TextToSpeech.SUCCESS) return;
            }
        } catch (RuntimeException unavailable) {
            // Never retry through a network voice.
        }
        finish(turn, "Install an offline English voice in Android's text-to-speech settings.");
    }

    public void onActivityPaused(Activity a) { if (a == activity) { paused = true; stop(); } }
    public void onActivityStopped(Activity a) { if (a == activity) { paused = true; stop(); } }
    public void onActivityResumed(Activity a) { if (a == activity) paused = false; }
    public void onActivityDestroyed(Activity a) { if (a == activity) close(); }
    public void onActivityCreated(Activity a, Bundle state) {}
    public void onActivityStarted(Activity a) {}
    public void onActivitySaveInstanceState(Activity a, Bundle state) {}
}
