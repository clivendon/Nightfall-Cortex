package app.larpcode.echo;

import java.io.IOException;
import java.util.HashMap;
import java.util.Map;

/** Run on a JDK with android.jar on the classpath. These boundary tests need no device or network. */
public final class EchoClientTest {
    private static final String PATH = "/auth/connect/ABCdefg_123456789-ABCD";

    private static void rejected(String value, boolean link) throws IOException {
        try {
            if (link) EchoClient.pairingUri(value);
            else EchoClient.sessionPath(value);
            throw new AssertionError("Accepted malformed input");
        } catch (IOException expected) {
            if (expected.getMessage().contains(PATH)) throw new AssertionError("Pairing URL in an error");
        }
    }

    private static void legacySwarm(int processed,Map<String,Object> counts) {
        StringBuilder body=new StringBuilder();
        String chat=Desktop.swarmProgress(processed,counts==null?null:counts::get,"working","41.2 tok/s",body);
        if(!chat.equals("Swarm "+processed+"/80  ·  working  ·  Last 41.2 tok/s")
                || !body.toString().equals("## Nightfall Swarm  ·  "+processed+"/80\n"))
            throw new AssertionError("Lost primary progress");
    }

    private static void swarm() {
        Map<String,Object> counts=new HashMap<>();
        counts.put("total",84);
        counts.put("reviewed",11);
        counts.put("applied",5);
        counts.put("held",3);
        counts.put("retry",2);
        counts.put("blocked",4);
        counts.put("pending",59);
        StringBuilder body=new StringBuilder();
        String chat=Desktop.swarmProgress(80,counts::get,"working","41.2 tok/s",body);
        if(!chat.equals("Swarm · Follow-up 19/84 · working")
                || !body.toString().equals("## Nightfall Swarm  ·  Primary 80/80\nFollow-up 19/84\n"
                    +"Reviewed 11 · Applied 5 · Held 3\nPending 59 · Retries 2 · Blocked 4\n"))
            throw new AssertionError("Wrong follow-up progress or breakdown");
        legacySwarm(79,counts);
        legacySwarm(80,null);
        for(String key:counts.keySet()) {
            Map<String,Object> bad=new HashMap<>(counts);
            bad.remove(key);
            legacySwarm(80,bad);
            for(Object invalid:new Object[]{-1,Double.NaN,Double.POSITIVE_INFINITY,Long.MAX_VALUE,
                    counts.get(key).toString(),(int)counts.get(key)+0.5,true}) {
                bad.put(key,invalid);
                legacySwarm(80,bad);
            }
        }
        counts.put("total",85);
        legacySwarm(80,counts);
        counts.replaceAll((key,value)->0);
        for(int total:new int[]{0,1,10000,10001}) {
            counts.put("total",total);
            counts.put("pending",total);
            if(total==0 || total>10000)legacySwarm(80,counts);
            else if(!Desktop.swarmProgress(80,counts::get,"waiting","",new StringBuilder())
                    .equals("Swarm · Follow-up 0/"+total+" · waiting"))
                throw new AssertionError("Invalid follow-up boundary");
        }
        Desktop.Run local=new Desktop.Run(true,false,3,54);
        if(!local.mode.equals("Local only") || !local.speed.equals("54.0 tok/s")
                || !local.average.equals("Total average  54.0 tok/s  (3/3 stages)\n")
                || !new Desktop.Run(true,false,2,54).average.contains("partial  (2/3 stages)")
                || !new Desktop.Run(true,false,4,54).average.isEmpty())
            throw new AssertionError("Wrong local-only stage count");
        Desktop.Run mixed=new Desktop.Run(false,false,3,54);
        if(!mixed.mode.equals("Cloud  incomplete") || !mixed.average.contains("partial  (3/4 stages)")
                || !new Desktop.Run(false,true,4,54).mode.equals("Cloud  done"))
            throw new AssertionError("Lost cloud status or stage count");
    }

    private static void durations() {
        double[] seconds = {Double.NaN, Double.POSITIVE_INFINITY, -1, 0, .0002, .01, .049, .999, 1, 15.87};
        String[] labels = {"—", "—", "—", "0 ms", "<1 ms", "10 ms", "49 ms", "999 ms", "1.0 s", "15.9 s"};
        for (int i = 0; i < labels.length; ++i) {
            String actual = Desktop.duration(seconds[i]);
            if (!labels[i].equals(actual)) throw new AssertionError("Expected " + labels[i] + ", got " + actual);
        }
    }

    public static void main(String[] args) throws Exception {
        durations();
        swarm();
        Desktop.Readings busy = new Desktop.Readings(100, 67, 12288, 16384);
        if (!busy.summary("5080", "reviewing", "153.4 tok/s").equals("5080 100% 67°C  12.0 GiB  153.4 tok/s")
                || !busy.details().equals("100% load  ·  67°C\n12.0 / 16.0 GiB VRAM\n"))
            throw new AssertionError("GPU readings lost during generation");
        Desktop.Readings older = new Desktop.Readings(0, null, 0, 8192);
        if (!older.summary("4060", "idle", "").equals("4060 0%  0.0 GiB")
                || !older.details().equals("0% load\n0.0 / 8.0 GiB VRAM\n"))
            throw new AssertionError("Missing temperature hid zero readings");
        if (!new Desktop.Readings(101, 125, 9, 8).details().equals("125°C\n")
                || !new Desktop.Readings(null, 0, null, null).details().equals("0°C\n"))
            throw new AssertionError("Missing load hid temperature");
        for (Object bad : new Object[]{-1, 126, 4.5, Long.MAX_VALUE, Double.NaN, Double.POSITIVE_INFINITY, "5", true, null}) {
            Desktop.Readings missing = new Desktop.Readings(bad, bad, null, null);
            if (!missing.details().isEmpty() || !missing.summary("5080", "loaded", "").equals("5080  loaded"))
                throw new AssertionError("Invalid GPU reading");
        }
        if(!busy.workerLine("5080","reviewing","","Review\ncompaction.ts")
                .equals("5080 100% 67°C  12.0 GiB  ·  Review compaction.ts")
            || !older.workerLine("4060","idle","","Previous job").equals("4060 0%  0.0 GiB")
            || !older.workerLine("4060","reviewing","43.1 tok/s","Fix timing")
                .endsWith("43.1 tok/s  ·  Fix timing")
            || !busy.workerLine("5080","reviewing","","12345678901234567890🚀xy")
                .endsWith("🚀…"))throw new AssertionError("Worker summary corrupted or stale");
        Desktop.LocalRates live=new Desktop.LocalRates();
        live.add("5080","reviewing",153.4);
        live.add("4060","reviewing",42.2);
        live.add("5080","reviewing",153.4);
        live.add("cloud","reviewing",90);
        if(!live.line("prior").equals("Local total ≈ 195.6 tok/s")) throw new AssertionError("Wrong combined speed");
        Desktop.LocalRates partial=new Desktop.LocalRates();
        partial.add("4060","reviewing",Double.NaN);
        if(!partial.line("prior").contains("waiting for tokens")) throw new AssertionError("Replayed stale speed");
        partial.add("5080","reviewing",130);
        if(!partial.line("").contains("1/2 reporting")) throw new AssertionError("Missing partial label");
        partial.add("4060","reviewing",0);
        partial.add("4060","reviewing",46.5);
        partial.add("4060","reviewing",99);
        if(!partial.line("").equals("Local total ≈ 176.5 tok/s"))throw new AssertionError("Missing delayed GPU speed: "+partial.line(""));
        Desktop.LocalRates idle=new Desktop.LocalRates();
        idle.add("4060","loaded",42.2);
        if(!idle.line("5080 130.0 tok/s").equals("Local total · idle  ·  Last 5080 130.0 tok/s"))
            throw new AssertionError("Idle GPU counted as active");
        if (!"Model picker cancellation".equals(EchoClient.Stat.title(75,"private"))
                || !"Other".equals(EchoClient.Stat.title(0, "private"))
                || !"MiMo".equals(EchoClient.Stat.title(0, "MiMo"))
                || EchoClient.Stat.metric(0.5, 10) != 0.5) throw new AssertionError("Wrong stats metadata");
        for (Object bad : new Object[]{-1, Double.NaN, Double.POSITIVE_INFINITY, 11, "10", true, null}) {
            try {
                EchoClient.Stat.metric(bad, 10);
                throw new AssertionError("Accepted malformed statistic");
            } catch (IOException expected) {}
        }
        for (EchoClient.Decision choice : EchoClient.Decision.values()) {
            String expected = "{\"decision\":\"" + choice.name().toLowerCase(java.util.Locale.ROOT) + "\"}";
            if (!expected.equals(EchoClient.replyBody(choice,"test*"))) throw new AssertionError(choice);
        }
        try {
            EchoClient.replyBody(EchoClient.Decision.ALWAYS,null);
            throw new AssertionError("No pattern to save");
        } catch (IOException expected) {}
        if (!EchoClient.localModel("ollama", "example:1b") || !EchoClient.localModel("ollama-side", "hf.co/demo/model:q4"))
            throw new AssertionError("Safe local tag rejected");
        for (String bad : new String[]{"cloud", "demo:Cloud", "demo-cloud:1b", "cloud/test", "a..b", "demo?test", ""})
            if (EchoClient.localModel("ollama", bad)) throw new AssertionError("Accepted nonlocal model");
        if (EchoClient.localModel("other", "demo") || !EchoClient.loopback("http://127.0.0.1:11434/v1"))
            throw new AssertionError("Incorrect local provider");
        for (String bad : new String[]{"http://example.org:11434/v1", "http://127.0.0.1:99999/v1", "http://127.0.0.1:11434/v1?x"})
            if (EchoClient.loopback(bad)) throw new AssertionError("Accepted invalid provider endpoint");
        if (!"Read file · done".equals(EchoClient.toolLabel("read", "completed"))
                || !"Tool · running".equals(EchoClient.toolLabel("sensitive", "running"))
                || !"Tool".equals(EchoClient.toolLabel("sensitive", "private")))
            throw new AssertionError("Unsafe tool summary");
        String origin = "https://echo.example:8443";
        if (!EchoClient.pairingUri("  " + origin + PATH + " ").getHost().equals("echo.example"))
            throw new AssertionError("Invalid host");
        for (String bad : new String[]{"http://echo.example", "https://user@echo.example", "https://a:b@echo.example",
                "file://echo.example", "https://", "https://echo.example:0", "https://echo.example:99999",
                "https://echo.example/../", "https://echo.example%2F", "https://echo.example\\@evil.example"})
            rejected(bad + PATH, true);
        for (String suffix : new String[]{"?copy=1", "#copy", "/..", "%00", "/", "more", "\nsecret"})
            rejected(origin + PATH + suffix, true);
        rejected(origin, true);
        rejected(null, true);
        if (!EchoClient.sessionPath("ses_123-ab").equals("/api/session/ses_123-ab")) throw new AssertionError();
        for (String bad : new String[]{null, "not_a_session", "ses_a/../b", "ses_a?copy", "ses_a%2fb", "ses_a#x"})
            rejected(bad, false);
        if (!"ok\\u202e\\u0000\nnext".equals(EchoClient.visible("ok\u202e\0\nnext"))) throw new AssertionError();
    }
}
