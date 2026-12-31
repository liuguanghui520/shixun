package android.content;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;

/** Test-only asset access for the real Station.load(). Not part of app/src. */
public final class Context {
    private final File assets;
    public Context(File assets) { this.assets = assets; }
    public Context getAssets() { return this; }
    public InputStream open(String file) throws IOException {
        if (!"csp01.bin".equals(file) && !"roads.json".equals(file) && !"sector.json".equals(file)) {
            throw new IOException("Unexpected asset name");
        }
        return new FileInputStream(new File(assets, file));
    }
}
