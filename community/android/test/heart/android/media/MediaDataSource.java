package android.media;
public abstract class MediaDataSource {
    public abstract int readAt(long offset, byte[] destination, int start, int count);
    public abstract long getSize();
    public abstract void close();
}
