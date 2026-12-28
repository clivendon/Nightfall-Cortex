package app.larpcode.echo;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.List;

/** Bound the latency of a first sentence and the amount of audio held in memory. */
final class SpokenAudio {
    static final int MAX = 44 + 75 * 22050 * 2;

    static List<String> parts(String summary) {
        List<String> result = new ArrayList<>();
        String rest = summary.trim();
        while (rest.length() > 122) {
            int end = 0;
            // Keep complete thoughts together. Brief already rejects long run-on sentences.
            for (int i = 0; i + 1 < rest.length(); i++) {
                if (".?!".indexOf(rest.charAt(i)) < 0 || rest.charAt(i + 1) != ' ') continue;
                if (i > 2 && rest.charAt(i - 2) == '.') continue;
                if (i + 1 > 145 && end != 0) break;
                end = i + 1;
                if (end >= 84) break;
            }
            if (end == 0 && rest.length() <= 500) break;
            if (end == 0 || end > 500) {
                end = rest.lastIndexOf(' ', 500);
                if (end <= 0) end = Character.isLowSurrogate(rest.charAt(500)) ? 499 : 500;
            }
            result.add(rest.substring(0, end));
            rest = rest.substring(end).trim();
        }
        if (!rest.isEmpty()) result.add(rest);
        return result;
    }

    // A single canonical PCM chunk only. Reject codecs, playlists, metadata and external references.
    static void validate(byte[] wav) throws IOException {
        if (wav.length < 46 || wav.length > MAX || (wav.length & 1) != 0) throw new IOException();
        ByteBuffer b = ByteBuffer.wrap(wav).order(ByteOrder.LITTLE_ENDIAN);
        int rate = b.getInt(24);
        if (b.getInt(0) != 0x46464952 || b.getInt(4) != wav.length - 8 || b.getInt(8) != 0x45564157
                || b.getInt(12) != 0x20746d66 || b.getInt(16) != 16 || b.getShort(20) != 1
                || b.getShort(22) != 1 || (rate != 16000 && rate != 22050) || b.getInt(28) != 2 * rate
                || b.getShort(32) != 2 || b.getShort(34) != 16 || b.getInt(36) != 0x61746164
                || b.getInt(40) != wav.length - 44 || wav.length - 44 > rate * 150) throw new IOException();
    }

    private SpokenAudio() {}
}
