package app.larpcode.echo;

import java.io.IOException;
import java.util.List;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public final class SpokenAudioTest {
    private static void invalid(byte[] data) {
        try { SpokenAudio.validate(data); throw new AssertionError("Bad WAV accepted"); }
        catch (IOException expected) {}
    }
    private static void expectParts(String input, String... expected) {
        if (!SpokenAudio.parts(input).equals(List.of(expected))) throw new AssertionError("Unexpected speech split");
    }

    public static void main(String[] args) throws Exception {
        String sentence = "a".repeat(83) + ".";
        String shortPair = sentence + " " + "b".repeat(37);
        expectParts(shortPair, shortPair);
        expectParts(shortPair + "b", sentence, "b".repeat(38));
        expectParts(sentence + " " + sentence, sentence, sentence);
        String prefix = "x".repeat(500);
        expectParts(prefix, prefix);
        expectParts(prefix + "x", prefix, "x");
        // Java counts UTF-16 units. Keep both halves of a supplementary character together.
        expectParts("x".repeat(499) + "😀", "x".repeat(499), "😀");
        expectParts("x".repeat(498) + "😀b", "x".repeat(498) + "😀", "b");
        expectParts("   ");
        expectParts("  Wait...  Really?!  ", "Wait...  Really?!");
        String two = "Your build finished successfully. Want me to walk you through what changed?";
        if (SpokenAudio.parts(two).size()!=1) throw new AssertionError();
        for (String s : new String[]{two, two+" "+two+" "+two, new String(new char[1050]).replace('\0','a')}) {
            List<String> parts = SpokenAudio.parts(s);
            for (String p : parts) if (p.length() > 500 || p.isEmpty()) throw new AssertionError();
            if (!String.join("",parts).replace(" ","").equals(s.replace(" ",""))) throw new AssertionError();
        }
        invalid(new byte[44]); invalid(new byte[SpokenAudio.MAX+1]);
        for (int rate : new int[]{16000,22050}) {
            ByteBuffer b=ByteBuffer.allocate(1044).order(ByteOrder.LITTLE_ENDIAN);
            b.putInt(0x46464952).putInt(1036).putInt(0x45564157).putInt(0x20746d66).putInt(16)
                .putInt(65537).putInt(rate).putInt(2*rate).putInt(0x100002).putInt(0x61746164).putInt(1000);
            SpokenAudio.validate(b.array());
            for (int i=0;i<44;i++) {
                byte[] changed=b.array().clone();
                changed[i]^=1;
                invalid(changed);
            }
        }
    }
}
