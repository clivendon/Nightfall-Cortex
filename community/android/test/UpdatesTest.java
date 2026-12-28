package app.larpcode.echo;

import java.io.*;
import java.net.URI;

/** Boundary checks on the JVM with android.jar. No network or paired PC required. */
public final class UpdatesTest {
    public static void main(String[] args) throws Exception {
        if(!Updates.newer("0.10.0","0.9.99") || !Updates.newer("1.0.0","0.10.0")
                || !Updates.newer("1.0.1","1.0.0") || Updates.newer("1.0.1","1.0.1")
                || Updates.newer("0.2.4","0.2.6"))throw new AssertionError("Version ordering");
        if(!Updates.newer("0.2.11","0.2.10") || Updates.newer("0.2.10","0.2.11"))
            throw new AssertionError("Experimental upgrade ordering");
        for(String bad:new String[]{null,"1","2.3","2.3.4.5","1.2.3/other","1.02.0","1.2.3-beta","2147483648.0.0"})
            if(Updates.version(bad))throw new AssertionError("Bad tag");
        String host="release-assets.githubusercontent.com";
        if(!Updates.redirect(new URI("https://"+host+"/asset?sig=value")))throw new AssertionError("GitHub CDN");
        for(String bad:new String[]{"http://"+host,"https://"+host+".example.org","https://"+host+"@other.org",
                "https://user@"+host,"https://"+host+":9443","https://github.com/unrelated","/relative"})
            if(Updates.redirect(new URI(bad)))throw new AssertionError("Bad redirect");
        byte[] data=new byte[20000];
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        if(Updates.copy(new ByteArrayInputStream(data),out,data.length,System.nanoTime())!=data.length
            || out.size()!=data.length)throw new AssertionError("Short read");
        out.reset();
        try {
            Updates.copy(new ByteArrayInputStream(data),out,data.length-1,System.nanoTime());
            throw new AssertionError("Oversized response");
        } catch(IOException expected) {
            if(out.size()>=data.length)throw new AssertionError("Oversized write");
        }
    }
}
