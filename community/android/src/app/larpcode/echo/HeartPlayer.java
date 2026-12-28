package app.larpcode.echo;

import android.media.AudioAttributes;
import android.media.MediaDataSource;
import android.media.MediaPlayer;
import android.os.Handler;
import android.os.Looper;
import java.io.IOException;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Future;
import java.util.function.Consumer;

/** One foreground readback, with at most one sentence group prepared ahead. */
final class HeartPlayer {
    private final EchoClient client;
    private final ExecutorService worker;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final List<String> parts;
    private final Runnable started, done;
    private final Consumer<String> fallback;
    // Starting a clip allows prefetch, but only completion retires its text.
    private int index, completed;
    private boolean closed, failed;
    private MediaPlayer current;
    private Future<?> job;
    private byte[] ready;

    HeartPlayer(EchoClient api, ExecutorService worker, String text, Runnable started,
                Runnable done, Consumer<String> fallback) {
        this.client = api;
        this.worker = worker;
        this.parts = SpokenAudio.parts(text);
        this.started = started;
        this.done = done;
        this.fallback = fallback;
    }

    void fetch() {
        if (closed || index >= parts.size()) return;
        String text = parts.get(index);
        job = worker.submit(() -> {
            try {
                byte[] audio = client.speech(text);
                main.post(() -> {
                    if (closed) return;
                    ready = audio;
                    pump();
                });
            } catch (IOException | RuntimeException e) {
                main.post(() -> {
                    if (closed) return;
                    failed = true;
                    pump();
                });
            }
        });
    }

    void close() {
        closed = true;
        if (job != null) job.cancel(true);
        ready = null;
        releasePlayer();
    }

    private void releasePlayer() {
        MediaPlayer old = current;
        current = null;
        if (old != null) old.release();
    }

    private void usePhone() {
        close();
        if (completed >= parts.size()) done.run();
        else fallback.accept(String.join(" ", parts.subList(completed, parts.size())));
    }

    private void pump() {
        if (closed || current != null) return;
        if (index >= parts.size()) { close(); done.run(); return; }
        if (failed) { usePhone(); return; }
        if (ready == null) return;
        try {
            MediaPlayer p = current = new MediaPlayer();
            p.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build());
            p.setOnErrorListener((m, what, extra) -> {
                if (m == current && !closed) usePhone();
                return true;
            });
            p.setOnCompletionListener(m -> {
                if (m != current || closed) return;
                completed++;
                releasePlayer();
                pump();
            });
            p.setOnPreparedListener(m -> {
                if (m != current || closed) return;
                try { m.start(); } catch (RuntimeException e) { usePhone(); return; }
                index++;
                started.run();
                fetch();
            });
            p.setDataSource(new Memory(ready));
            ready = null;
            p.prepareAsync();
        } catch (RuntimeException e) { usePhone(); }
    }

    private static final class Memory extends MediaDataSource {
        private final byte[] bytes;
        Memory(byte[] data) { bytes = data; }
        public int readAt(long offset, byte[] target, int start, int count) {
            if (count == 0) return 0;
            if (offset < 0 || offset >= bytes.length) return -1;
            int n = Math.min(count, bytes.length - (int) offset);
            System.arraycopy(bytes, (int) offset, target, start, n);
            return n;
        }
        public long getSize() { return bytes.length; }
        public void close() {}
    }
}
