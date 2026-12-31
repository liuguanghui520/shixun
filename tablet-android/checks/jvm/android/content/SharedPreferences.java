package android.content;

import java.util.HashMap;
import java.util.Map;

/** One in-memory test store reused across replacement Loopback instances. */
public final class SharedPreferences {
    private final Map<String,String> saved = new HashMap<>();
    public synchronized String getString(String key, String fallback) {
        return saved.getOrDefault(key, fallback);
    }
    public Editor edit() { return new Editor(); }
    public final class Editor {
        private final Map<String,String> updates = new HashMap<>();
        public Editor putString(String k, String v) { updates.put(k, v); return this; }
        public Editor remove(String k) { return putString(k, null); }
        public boolean commit() {
            synchronized (SharedPreferences.this) {
                updates.forEach((k, v) -> { if (v == null) saved.remove(k); else saved.put(k, v); });
            }
            return true;
        }
    }
}
