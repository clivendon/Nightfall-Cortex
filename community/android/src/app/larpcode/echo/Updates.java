package app.larpcode.echo;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.*;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import org.json.*;
import javax.net.ssl.HttpsURLConnection;
import java.io.*;
import java.net.URI;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.Callable;

import static java.nio.charset.StandardCharsets.UTF_8;

/** User-initiated public GitHub requests, independent of the paired PC. */
final class Updates {
    private static final String REPO="clivendon/Nightfall-Cortex";
    private static final String API="https://api.github.com/repos/"+REPO+"/releases?per_page=30";
    private static final String TAG="sable-android-v", APK="Nightfall-Cortex.apk";
    private static final int MAX_APK=32*1024*1024;
    private static final int SIGNING=Build.VERSION.SDK_INT>=28?
        PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;

    static boolean version(String value) {
        return value!=null && value.matches("(0|[1-9][0-9]{0,8})([.](0|[1-9][0-9]{0,8})){2}");
    }
    static boolean newer(String candidate,String installed) {
        if(!version(candidate) || !version(installed))return false;
        String[] a=candidate.split("[.]"), b=installed.split("[.]");
        for(int i=0;i<3;i++){
            int delta=Integer.parseInt(a[i])-Integer.parseInt(b[i]);
            if(delta!=0)return delta>0;
        }
        return false;
    }
    static boolean redirect(URI uri) {
        return "https".equals(uri.getScheme()) && uri.getRawUserInfo()==null &&
            uri.getRawFragment()==null && uri.getPort()==-1 &&
            ("release-assets.githubusercontent.com".equals(uri.getHost()) ||
             "objects.githubusercontent.com".equals(uri.getHost()));
    }

    private static final class Release {
        final String version, url, digest;
        final boolean experimental;
        final int size;
        Release(String version,boolean experimental,JSONObject asset) throws Exception {
            this.version=version;
            this.experimental=experimental;
            url="https://github.com/"+REPO+"/releases/download/"+TAG+version+"/"+asset.getString("name");
            digest=asset.getString("digest");
            long bytes=asset.getLong("size");
            if(!url.equals(asset.getString("browser_download_url")) || !digest.matches("sha256:[0-9a-f]{64}") ||
                bytes<=0 || bytes>MAX_APK)throw new IOException();
            size=(int)bytes;
        }
    }
    private static Release latest(String current) throws Exception {
        if(!version(current))throw new IOException();
        ByteArrayOutputStream response=new ByteArrayOutputStream();
        fetch(API,response,4*1024*1024,false);
        JSONArray releases=new JSONArray(new String(response.toByteArray(),UTF_8));
        Release best=null;
        boolean found=false;
        boolean conflict=false;
        for(int i=0;i<releases.length();i++){
            String v;
            JSONArray assets;
            try{
                JSONObject release=releases.getJSONObject(i);
                String tag=release.getString("tag_name");
                if(!Boolean.FALSE.equals(release.opt("draft")) || !tag.startsWith(TAG))continue;
                v=tag.substring(TAG.length());
                if(!version(v))continue;
                Object preview=release.opt("prerelease");
                if(Boolean.TRUE.equals(preview)){found=true;continue;}
                if(!Boolean.FALSE.equals(preview))continue;
                assets=release.getJSONArray("assets");
            }catch(Exception malformedRow){continue;}
            for(int j=0;j<assets.length();j++){
                Release candidate;
                try{
                    JSONObject asset=assets.getJSONObject(j);
                    String name=asset.getString("name");
                    if(!APK.equals(name) && !"Sable-Relay.apk".equals(name) && !"Nightfall-Relay.apk".equals(name))continue;
                    if(!"uploaded".equals(asset.getString("state")))continue;
                    candidate=new Release(v,false,asset);
                }catch(Exception malformedAsset){continue;}
                found=true;
                if(newer(v,best==null?current:best.version)){
                    best=candidate;
                    conflict=false;
                }else if(best!=null && best.version.equals(v)){
                    if(!best.digest.equals(candidate.digest) || best.size!=candidate.size)conflict=true;
                    else if(candidate.url.compareTo(best.url)<0)best=candidate;
                }
            }
        }
        if(conflict)throw new IOException("Conflicting Android update metadata");
        if(!found)throw new IOException();
        return best;
    }

    static int copy(InputStream in,OutputStream out,int limit,long started) throws IOException {
        byte[] buffer=new byte[16384];
        int count=0;
        for(int n;(n=in.read(buffer))!=-1;){
            if(n>limit-count || Thread.currentThread().isInterrupted() ||
                System.nanoTime()-started>90000000000L)throw new IOException();
            out.write(buffer,0,n);
            count+=n;
        }
        return count;
    }
    private static void fetch(String url,OutputStream out,int limit,boolean apk) throws Exception {
        URI uri=new URI(url);
        long started=System.nanoTime();
        for(int hop=0;hop<=3;hop++){
            HttpsURLConnection connection=(HttpsURLConnection)uri.toURL().openConnection();
            try {
                connection.setInstanceFollowRedirects(false);
                connection.setUseCaches(false);
                connection.setConnectTimeout(7000);
                connection.setReadTimeout(15000);
                connection.setRequestProperty("User-Agent","Nightfall-Relay-Android");
                connection.setRequestProperty("Accept-Encoding","identity");
                int code=connection.getResponseCode();
                if(apk && (code==301 || code==302 || code==303 || code==307 || code==308)){
                    uri=new URI(connection.getHeaderField("Location"));
                    if(!redirect(uri))throw new IOException();
                    continue;
                }
                if(code!=200 || connection.getContentLengthLong()>limit)throw new IOException();
                try(InputStream input=connection.getInputStream()){
                    if(copy(input,out,limit,started)!=limit && apk)throw new IOException();
                }
                return;
            } finally { connection.disconnect(); }
        }
        throw new IOException();
    }

    private static Signature[] signers(PackageInfo app) {
        return Build.VERSION.SDK_INT>=28?app.signingInfo.getApkContentsSigners():app.signatures;
    }
    private static long code(PackageInfo app) {
        return Build.VERSION.SDK_INT>=28?app.getLongVersionCode():app.versionCode;
    }
    private static synchronized void download(Activity activity,Release release) throws Exception {
        File temp=File.createTempFile("update-",".apk",activity.getCacheDir());
        try {
            MessageDigest sha=MessageDigest.getInstance("SHA-256");
            try(OutputStream out=new java.security.DigestOutputStream(new FileOutputStream(temp),sha)){
                fetch(release.url,out,release.size,true);
            }
            StringBuilder digest=new StringBuilder("sha256:");
            for(byte b:sha.digest())digest.append(String.format(Locale.US,"%02x",b&255));
            if(!release.digest.contentEquals(digest))throw new IOException();
            PackageManager pm=activity.getPackageManager();
            PackageInfo installed=pm.getPackageInfo(activity.getPackageName(),SIGNING);
            PackageInfo apk=pm.getPackageArchiveInfo(temp.getPath(),SIGNING);
            if(apk==null || !installed.packageName.equals(apk.packageName) ||
                !release.version.equals(apk.versionName) || !newer(apk.versionName,installed.versionName) ||
                code(apk)<=code(installed) || signers(installed).length==0 ||
                !Arrays.equals(signers(installed),signers(apk)))throw new IOException();
            if(!temp.renameTo(UpdateProvider.verified(activity)))throw new IOException();
        } finally { temp.delete(); }
    }

    // Main thread only. Dismiss outstanding worker UI, never the installer settings dialog.
    private static final java.util.WeakHashMap<Activity,java.lang.ref.WeakReference<AlertDialog>> pendingUpdates=new java.util.WeakHashMap<>();
    static void pause(Activity activity){
        java.lang.ref.WeakReference<AlertDialog> ref=pendingUpdates.remove(activity);
        AlertDialog dialog=ref==null?null:ref.get();
        if(dialog!=null && dialog.isShowing())dialog.dismiss();
    }
    static void check(Activity activity) {
        run(activity,"Checking GitHub for Android updates…",()->{
            String current=activity.getPackageManager().getPackageInfo(activity.getPackageName(),0).versionName;
            Release update=latest(current);
            if(update==null)return ()->notice(activity,"Nightfall Cortex "+current+" — no newer stable Android release found.");
            return ()->offer(activity,current,update);
        },"Couldn’t check GitHub releases. Check your connection and try again later.");
    }
    private static void offer(Activity activity,String current,Release update) {
        String label=update.version+(update.experimental?" (Experimental)":"");
        new AlertDialog.Builder(activity).setTitle("Nightfall Cortex "+label)
            .setMessage("Installed version "+current+". Download the update from GitHub? Android will ask before installing.")
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Download",(d,w)->run(activity,"Downloading and verifying "+label+"…",()->{
                download(activity,update);
                return ()->install(activity,label);
            },"Download or verification failed. Check your connection and make sure you installed the official APK."))
            .show();
    }
    private static void install(Activity activity,String label) {
        AlertDialog dialog=new AlertDialog.Builder(activity).setTitle("Install "+label+"?")
            .setMessage("The download and signing certificate match. If Android asks, allow installs from Nightfall Cortex, then return and tap Install again.")
            .setNegativeButton("Cancel",null).setPositiveButton("Install",null).show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view->{
            try {
                if(!activity.getPackageManager().canRequestPackageInstalls()){
                    activity.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:"+activity.getPackageName())));
                    return;
                }
                Intent install=new Intent(Intent.ACTION_INSTALL_PACKAGE)
                    .setDataAndType(UpdateProvider.URI,UpdateProvider.TYPE)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                int flags=PackageManager.MATCH_DEFAULT_ONLY|PackageManager.MATCH_SYSTEM_ONLY;
                for(ResolveInfo handler:activity.getPackageManager().queryIntentActivities(install,flags)){
                    if(!handler.activityInfo.exported)continue;
                    activity.startActivity(install.setClassName(handler.activityInfo.packageName,handler.activityInfo.name));
                    dialog.dismiss();
                    return;
                }
                notice(activity,"No Android package installer is available.");
            } catch(RuntimeException error) { notice(activity,"Android couldn’t open the installer. Check device restrictions."); }
        });
    }
    private static void notice(Activity activity,String message) {
        new AlertDialog.Builder(activity).setTitle("Nightfall Cortex updates").setMessage(message)
            .setPositiveButton("OK",null).show();
    }
    private static void run(Activity activity,String message,Callable<Runnable> task,String failure) {
        AlertDialog progress=new AlertDialog.Builder(activity).setMessage(message).setNegativeButton("Cancel",null).create();
        Thread worker=new Thread(()->{
            Runnable result;
            try { result=task.call(); }
            catch(Exception error) { result=()->notice(activity,failure); }
            Runnable next=result;
            activity.runOnUiThread(()->{
                if(activity.isFinishing() || activity.isDestroyed() || !progress.isShowing())return;
                progress.dismiss();
                next.run();
            });
        },"Nightfall update");
        progress.setOnDismissListener(d->worker.interrupt());
        pause(activity);
        pendingUpdates.put(activity,new java.lang.ref.WeakReference<>(progress));
        progress.show();
        worker.start();
    }
}
