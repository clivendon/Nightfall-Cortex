package app.larpcode.echo;
import android.media.MediaPlayer;
import android.os.Handler;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.AbstractExecutorService;
import java.util.concurrent.TimeUnit;

/** Offline playback state tests. No Android runtime, microphone, service or speaker. */
public final class HeartPlayerTest {
    private static final String FIRST = "First sentence is complete only after the Android player has delivered the completion callback.";
    private static final String SECOND = "Second sentence should survive an asynchronous decoder failure, even with a response queued.";
    private static final String THIRD = "Third sentence is waiting for playback.";
    private static final String ALL = FIRST + " " + SECOND + " " + THIRD;
    private final EchoClient api = new EchoClient();
    private final List<String> phone = new ArrayList<>();
    private int ended, starts;
    private HeartPlayer subject;
    private static final class DirectExecutor extends AbstractExecutorService {
        public void execute(Runnable work) { work.run(); }
        public void shutdown() {}
        public List<Runnable> shutdownNow() { return Collections.emptyList(); }
        public boolean isShutdown() { return false; }
        public boolean isTerminated() { return false; }
        public boolean awaitTermination(long timeout, TimeUnit unit) { return false; }
    }
    private static void check(boolean expect, String msg) {
        if (!expect) throw new AssertionError(msg);
    }
    private MediaPlayer begin(String text) {
        MediaPlayer.instances.clear();
        subject = new HeartPlayer(api, new DirectExecutor(), text, () -> starts++, () -> ended++, phone::add);
        subject.fetch();
        Handler.drain();
        return MediaPlayer.instances.get(0);
    }
    private void failFirstPart() {
        MediaPlayer first = begin(FIRST);
        first.ready();
        check(first.started, "test did not enter the asynchronous playback window");
        first.fail();
        check(ended == 0, "start() followed by decoder error falsely signaled successful playback");
        check(phone.equals(List.of(FIRST)), "lost the one failed clip");
        check(first.released, "failed player retained");
        first.complete();
        first.fail();
        check(ended == 0 && phone.size() == 1, "stale callback signaled twice");
    }
    private void failSecondPart() {
        MediaPlayer first = begin(ALL);
        first.ready();
        Handler.drain();
        first.complete();
        MediaPlayer second = MediaPlayer.instances.get(1);
        second.ready();
        check(api.calls.equals(List.of(FIRST, SECOND, THIRD)), "third part was not prefetched");
        second.fail();
        Handler.drain();
        check(phone.equals(List.of(SECOND+" "+THIRD)), "fallback must keep interrupted part and omit completed part");
        check(ended==0 && MediaPlayer.instances.size()==2, "late prefetch resumed after fallback");
    }
    private void stopDuringPrefetch() {
        MediaPlayer first = begin(ALL);
        first.ready();
        subject.close();
        Handler.drain();
        first.complete();
        first.fail();
        check(ended==0 && phone.isEmpty() && first.released && MediaPlayer.instances.size()==1,
              "Done must suppress every delayed callback");
    }
    private void failedFetch() {
        api.failAt = 2;
        MediaPlayer first = begin(ALL);
        first.ready();
        Handler.drain();
        check(phone.isEmpty(), "fallback overlapped playback");
        first.complete();
        check(phone.equals(List.of(SECOND+" "+THIRD)) && ended==0, "wrong start after prefetch failure");
    }
    private void normalEnd() {
        begin(ALL);
        for (int i=0; i<3; i++) {
            MediaPlayer part = MediaPlayer.instances.get(i);
            part.ready();
            Handler.drain();
            part.complete();
        }
        check(ended==1 && starts==3 && phone.isEmpty(), "natural completion changed");
    }
    private void preparationFailure() {
        MediaPlayer player = begin(ALL);
        player.fail();
        check(ended==0 && phone.equals(List.of(ALL)), "unprepared playback lost a part");
    }
    public static void main(String[] args) {
        check(SpokenAudio.parts(ALL).equals(List.of(FIRST, SECOND, THIRD)), "fixture chunking changed");
        new HeartPlayerTest().normalEnd();
        new HeartPlayerTest().stopDuringPrefetch();
        new HeartPlayerTest().failedFetch();
        new HeartPlayerTest().preparationFailure();
        new HeartPlayerTest().failFirstPart();
        new HeartPlayerTest().failSecondPart();
        System.out.println("PASS 6 offline playback cases");
    }
}
