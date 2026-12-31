package android.os;

public final class SystemClock {
    private static final long origin=System.nanoTime();
    private static volatile long offset=1000000;
    public static void advance(long ms){offset+=ms;}
    public static long elapsedRealtime(){return offset+(System.nanoTime()-origin)/1000000;}
}
