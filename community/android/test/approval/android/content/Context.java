package android.content;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;

/** JDK fixture. The client can only see an empty temporary pairing directory. */
public final class Context {
    private final File dir;
    public Context() throws IOException {
        dir = Files.createTempDirectory("approval-fixture-").toFile();
        dir.deleteOnExit();
    }
    public File getNoBackupFilesDir() { return dir; }
}
