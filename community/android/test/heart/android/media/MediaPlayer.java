package android.media;
import java.util.ArrayList;
import java.util.List;

/** The test controls each callback. start() may return before the decoder fails. */
public final class MediaPlayer {
    public interface OnPreparedListener { void onPrepared(MediaPlayer player); }
    public interface OnCompletionListener { void onCompletion(MediaPlayer player); }
    public interface OnErrorListener { boolean onError(MediaPlayer player, int what, int extra); }
    public static final List<MediaPlayer> instances = new ArrayList<>();
    private OnPreparedListener prepared;
    private OnCompletionListener completed;
    private OnErrorListener error;
    public boolean started, released;
    public MediaPlayer() { instances.add(this); }
    public void setOnPreparedListener(OnPreparedListener cb) { prepared = cb; }
    public void setOnCompletionListener(OnCompletionListener cb) { completed = cb; }
    public void setOnErrorListener(OnErrorListener cb) { error = cb; }
    public void setDataSource(MediaDataSource data) {}
    public void setAudioAttributes(AudioAttributes attributes) {}
    public void prepareAsync() {}
    public void start() { started = true; }
    public void release() { released = true; }
    public void ready() { prepared.onPrepared(this); }
    public void complete() { completed.onCompletion(this); }
    public void fail() {
        if (!error.onError(this, 1, -1004)) throw new AssertionError("error was not consumed");
    }
}
