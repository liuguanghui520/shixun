package android.os;

public final class Handler {
    private final Looper main;
    public Handler(Looper main) { this.main = main; }
    public boolean post(Runnable task) { return main.pending.offer(task); }
}
