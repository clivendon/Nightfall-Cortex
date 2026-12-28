package android.os;
import java.util.ArrayDeque;
public final class Handler {
    private static final ArrayDeque<Runnable> pending = new ArrayDeque<>();
    public Handler(Looper loop) {}
    public boolean post(Runnable r) { return pending.add(r); }
    public static void drain() {
        while (!pending.isEmpty()) pending.remove().run();
    }
}
