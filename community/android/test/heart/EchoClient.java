package app.larpcode.echo;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
/** No socket or audio stack is used. */
final class EchoClient {
    final List<String> calls = new ArrayList<>();
    int failAt;
    byte[] speech(String text) throws IOException {
        calls.add(text);
        if (calls.size() == failAt) throw new IOException("synthetic fetch failure");
        return new byte[]{0};
    }
}
