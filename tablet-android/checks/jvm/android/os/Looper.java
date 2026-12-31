package android.os;

import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/** Tests schedule callbacks on the driving thread rather than the worker pool. */
public final class Looper {
    private static final Looper MAIN = new Looper();
    final LinkedBlockingQueue<Runnable> pending = new LinkedBlockingQueue<>();
    public static Looper getMainLooper() { return MAIN; }
    public void pump() throws InterruptedException {
        Runnable r = pending.poll(16, TimeUnit.SECONDS);
        if (r == null) throw new AssertionError("Missing HTTP callback");
        r.run();
    }
}
