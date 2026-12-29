package app.larpcode.echo;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.KeyStore;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import javax.net.ssl.SSLException;

import static java.nio.charset.StandardCharsets.UTF_8;

/** A single paired PC. Call network methods on a worker thread. */
public final class EchoClient {
    private static final String ALIAS = "echo.pairing.v1";
    private static final String KEYSTORE = "AndroidKeyStore";
    private static final String REPAIR = "Open /phone on your PC and use a fresh pairing link.";
    private final File file;
    private volatile Account account;
    private long revision;
    private volatile String shortHistory;
    private Chat limitChat;
    private long limitTime, limitValue;

    private static final class Account {
        final String origin, token;
        Account(String origin, String token) {
            this.origin = origin;
            this.token = token;
        }
    }

    public static final class Chat {
        public final String id, title, directory, provider, model, agent;
        private final String variant, revert, parent, project;
        private final Account owner;
        public final long updated, tokens;
        public final boolean archived;
        private final long archivedAt;

        private Chat(Account owner, JSONObject item) throws IOException {
            this.owner = owner;
            tokens = usage(item.optJSONObject("tokens"));
            JSONObject boundary = item.optJSONObject("revert");
            revert = boundary == null ? "" : boundary.optString("messageID");
            id = item.optString("id");
            sessionPath(id);
            parent = item.optString("parentID", "");
            project = item.optString("projectID", "");
            title = item.optString("title", "Untitled chat");
            directory = object(item, "location").optString("directory");
            JSONObject time = object(item, "time");
            updated = time.optLong("updated");
            archived = !time.isNull("archived");
            if (archived && !(time.opt("archived") instanceof Number)) throw invalid();
            archivedAt = time.optLong("archived");
            JSONObject ref = item.optJSONObject("model");
            provider = ref == null ? "" : ref.optString("providerID");
            model = ref == null ? "" : ref.optString("id");
            variant = ref == null || "default".equals(ref.optString("variant")) ? "" : ref.optString("variant");
            agent = item.optString("agent");
        }

        boolean sameTarget(Chat other) {
            return other != null && owner == other.owner && directory.equals(other.directory)
                    && provider.equals(other.provider) && model.equals(other.model)
                    && agent.equals(other.agent) && variant.equals(other.variant);
        }

        boolean canTemplate() {
            return !directory.isEmpty() && !agent.trim().isEmpty() && localModel(provider, model);
        }

        String destination() {
            String route = provider.isEmpty() || model.isEmpty() ? "PC default (may use cloud)" : provider + " / " + model;
            return visible(route + (variant.isEmpty() ? "" : " #" + variant) + (agent.isEmpty() ? "" : " · " + agent));
        }
    }

    static final class TargetChanged extends IOException {
        final Chat latest;
        TargetChanged(Chat latest) {
            super("Your PC changed this chat. Review the destination before sending.");
            this.latest = latest;
        }
    }

    public static final class Message {
        public final String id, role, text;
        public final long tokens;
        final String metrics;
        private final String provider, model;
        private final boolean resetsContext;
        private Message(JSONObject item, String role, String text, boolean includeUsage) {
            this.id = item.optString("id");
            this.role = role;
            this.text = text;
            tokens = includeUsage ? usage(item.optJSONObject("tokens")) : -1;
            JSONObject ref = item.optJSONObject("model");
            provider = ref == null ? "" : ref.optString("providerID");
            model = ref == null ? "" : ref.optString("id");
            JSONObject time=item.optJSONObject("time"), counts=item.optJSONObject("tokens");
            long output=counts==null?-1:counts.optLong("output");
            long start=time==null?0:time.optLong("firstToken"),end=time==null?0:time.optLong("streamed");
            metrics=provider.isEmpty()||model.isEmpty()?"":visible(provider+" / "+model)
                    +(output>=0?" · "+output+" out":"")+(output>0&&start>0&&end>start?
                    String.format(java.util.Locale.US," · %.1f tok/s",1000.0*output/(end-start)):"");
            resetsContext = "compaction".equals(item.optString("type")) && "completed".equals(item.optString("status"));
        }
    }

    public static final class Permission {
        public final String id, detail, savedRule;
        private final String snapshot, sessionId;
        private final Chat root;

        boolean child() { return !root.id.equals(sessionId); }

        boolean matches(Permission other) {
            return other != null && root == other.root && sessionId.equals(other.sessionId)
                    && snapshot.equals(other.snapshot);
        }

        private Permission(Chat root, String sessionId, JSONObject item) throws IOException {
            this.root = root;
            this.sessionId = sessionId;
            id = item.optString("id");
            if (!id.matches("per[A-Za-z0-9_-]{1,160}") || !sessionId.equals(item.optString("sessionID"))
                    || item.optString("action").trim().isEmpty() || item.optJSONArray("resources") == null)
                throw invalid();
            // Compare all fields, including the originating tool and its metadata, before replying.
            snapshot = item.toString();
            StringBuilder body = new StringBuilder("Action: ").append(item.optString("action"));
            JSONArray resources = item.optJSONArray("resources");
            for (int i = 0; i < resources.length(); i++)
                body.append("\nResource: ").append(resources.optString(i));
            if (item.has("message")) body.append("\n").append(item.optString("message"));
            if (item.has("metadata")) {
                try { body.append("\nDetails:\n").append(object(item, "metadata").toString(2)); }
                catch (JSONException e) { throw invalid(); }
            }
            // Make invisible controls, including bidi overrides, visible during review.
            detail = (child() ? "Child session: " + sessionId + "\n" : "") + visible(body.toString());
            JSONArray save = item.optJSONArray("save");
            StringBuilder scope = new StringBuilder();
            if (save != null) for (int i=0; i<save.length(); i++) {
                Object rule = save.opt(i);
                if (!(rule instanceof String) || ((String)rule).trim().isEmpty()) {
                    scope.setLength(0);
                    break;
                }
                scope.append("\n").append(JSONObject.quote((String)rule));
            }
            savedRule = scope.length()==0 ? null : visible(JSONObject.quote(item.optString("action")) + scope);

        }
    }

    public EchoClient(Context context) {
        file = new File(context.getNoBackupFilesDir(), "echo-pairing");
        if (!file.isFile()) return;
        try {
            byte[] bytes = Files.readAllBytes(file.toPath());
            Cipher aes = Cipher.getInstance("AES/GCM/NoPadding");
            aes.init(Cipher.DECRYPT_MODE, key(false), new GCMParameterSpec(128, bytes, 0, 12));
            String[] pair = new String(aes.doFinal(bytes, 12, bytes.length - 12), UTF_8).split("\n", 2);
            account = new Account(pair[0], pair[1]);
        } catch (Exception ignored) {
            // A lost or invalidated Android key requires pairing again. Never fall back to plaintext.
        }
    }

    private static SecretKey key(boolean create) throws Exception {
        KeyStore store = KeyStore.getInstance(KEYSTORE);
        store.load(null);
        if (!create || store.containsAlias(ALIAS)) return (SecretKey) store.getKey(ALIAS, null);
        KeyGenerator gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE);
        gen.init(new KeyGenParameterSpec.Builder(ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return gen.generateKey();
    }

    private void save(Account next) throws IOException {
        File tmp = new File(file.getParentFile(), "echo-pairing.tmp");
        try {
            Cipher aes = Cipher.getInstance("AES/GCM/NoPadding");
            aes.init(Cipher.ENCRYPT_MODE, key(true));
            byte[] ciphertext = aes.doFinal((next.origin + "\n" + next.token).getBytes(UTF_8));
            try (OutputStream out = Files.newOutputStream(tmp.toPath())) {
                out.write(aes.getIV());
                out.write(ciphertext);
            }
            Files.move(tmp.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } catch (Exception e) {
            throw new IOException("Android could not securely save this pairing. Unlock your phone and try a fresh link.");
        } finally {
            tmp.delete();
        }
    }

    public boolean paired() { return account != null; }

    public String host() {
        Account current = account;
        return current == null ? "" : URI.create(current.origin).getAuthority();
    }

    public synchronized void clear() {
        revision++;
        account = null;
        file.delete();
        try {
            KeyStore store = KeyStore.getInstance(KEYSTORE);
            store.load(null);
            store.deleteEntry(ALIAS);
        } catch (Exception ignored) {
            // The key may already have been invalidated by Android.
        }
    }

    static URI pairingUri(String input) throws IOException {
        try {
            URI uri = new URI(input == null ? "" : input.trim()).parseServerAuthority();
            if ("https".equalsIgnoreCase(uri.getScheme()) && uri.getHost() != null
                    && uri.getRawUserInfo() == null && uri.getRawQuery() == null && uri.getRawFragment() == null
                    && uri.getPort() != 0 && uri.getPort() <= 65535 && !uri.getRawAuthority().endsWith(":")
                    && !uri.getRawAuthority().contains("%") && uri.getRawPath().matches("/auth/connect/[A-Za-z0-9_-]{22}"))
                return uri;
        } catch (URISyntaxException ignored) { }
        throw new IOException("Use the full HTTPS pairing link from /phone on your PC.");
    }

    public void pair(String link) throws IOException {
        URI uri = pairingUri(link);
        long attempt;
        synchronized (this) { attempt = ++revision; }
        String origin = "https://" + uri.getRawAuthority();
        String token = request(origin, null, uri.getRawPath(), null).optString("token");
        if (!token.matches("[0-9]{10,12}\\.[A-Za-z0-9_-]{43}")) throw invalid();
        Account next = new Account(origin, token);
        synchronized (this) {
            if (revision != attempt) throw changed();
            save(next);
            shortHistory = null;
            account = next;
        }
    }

    public List<Chat> sessions() throws IOException {
        return sessions(false);
    }

    public List<Chat> sessions(boolean archived) throws IOException {
        Account owner = current();
        JSONArray items = data(api(owner, "/api/session?parentID=null&archived=" + archived + "&order=desc&limit=50", null));
        List<Chat> result = new ArrayList<>();
        for (int i = 0; i < items.length(); i++) {
            Chat chat = new Chat(owner, row(items, i));
            if (chat.archived == archived && chat.parent.isEmpty()) result.add(chat);
        }
        return result;
    }

    private void verifyArchiveTarget(Account owner, Chat shown) throws IOException {
        Chat live = new Chat(owner, object(api(owner, sessionPath(shown.id), null), "data"));
        if (!shown.id.equals(live.id) || !live.parent.isEmpty() || !shown.project.equals(live.project)
                || !shown.sameTarget(live) || !shown.title.equals(live.title) || shown.updated != live.updated
                || shown.archived != live.archived || shown.archivedAt != live.archivedAt
                || !shown.revert.equals(live.revert)) throw changed();
    }

    private void requireQuiet(Chat root) throws IOException {
        Account owner = root.owner;
        JSONObject active = object(api(owner, "/api/session/active", null), "data");
        List<Chat> tree = new ArrayList<>();
        tree.add(root);
        for (int i = 0; i < tree.size(); i++) {
            Chat chat = tree.get(i);
            String path = sessionPath(chat.id);
            if (active.has(chat.id)) throw new IOException("Wait until this chat and its agents finish.");
            for (String key : new String[]{"permission", "form", "inbox"}) {
                if (data(api(owner, path + "/" + key, null)).length() != 0)
                    throw new IOException("Resolve pending requests and queued work before archiving.");
            }
            // Check delegated sessions too. Stop safely on oversized or malformed trees.
            JSONObject page = api(owner, "/api/session?parentID=" + chat.id + "&archived=false&order=desc&limit=50", null);
            JSONArray children = data(page);
            if (tree.size() + children.length() > 50)
                throw new IOException("Too many agent sessions to check here. Review this chat on your PC.");
            for (int j = 0; j < children.length(); j++) {
                Chat child = new Chat(owner, row(children,j));
                if (!chat.id.equals(child.parent) || child.archived) throw changed();
                for (Chat seen : tree) if (seen.id.equals(child.id)) throw changed();
                tree.add(child);
            }
        }
        active = object(api(owner, "/api/session/active", null), "data");
        for (Chat chat : tree) if (active.has(chat.id)) throw changed();
    }

    public void setArchived(Chat shown, boolean archive) throws IOException {
        Account owner = current();
        if (shown == null || shown.owner != owner || !shown.parent.isEmpty() || shown.archived == archive) throw changed();
        verifyArchiveTarget(owner,shown);
        if (archive) {
            requireQuiet(shown);
            verifyArchiveTarget(owner,shown);
        }
        if (owner != account) throw changed();
        request(owner.origin, owner, sessionPath(shown.id), "{\"archived\":" + archive + "}", true);
        if (owner != account) throw changed();
    }

    JSONObject desktop() throws IOException {
        return api(current(), "/echo-mobile/v1", null);
    }

    /** Read-only performance metadata. Never display a model-generated title or error. */
    static final class Stat {
        final int task, tokens, passed;
        final long at;
        final boolean ok, cloud;
        final String title, stage;
        final double seconds, rate, ttft, generation, gpu5080, gpu4060, localRate, checkSeconds;

        private static final String[] TOPICS = {
            "Playback cancellation", "Speech boundaries", "Voice follow-up", "Speech summary",
            "Readback lifecycle", "Live PC metrics", "Follow selected chat", "Chat scroll position",
            "Context usage", "Local chat creation", "QR scan lifecycle", "Markdown spacing",
            "Ollama inventory", "Download progress", "Model picker cancellation", "Cloud handoff",
            "Voice practice", "Microphone pacing", "Status readback", "Application usage"
        };

        static String title(int task, String name) {
            if (task > 0) return TOPICS[(task - 1) % TOPICS.length];
            return "Gemma".equals(name) || "MiMo".equals(name) || "Qwen".equals(name) ? name : "Other";
        }

        static double metric(Object raw, double max) throws IOException {
            if (!(raw instanceof Number)) throw invalid();
            double value = ((Number) raw).doubleValue();
            if (!Double.isFinite(value) || value < 0 || value > max) throw invalid();
            return value;
        }

        private static long integer(JSONObject item, String key, long max) throws IOException {
            double value = metric(item.opt(key), max);
            if (value != Math.floor(value)) throw invalid();
            return (long) value;
        }

        private static double optional(JSONObject item, String key) throws IOException {
            return item.isNull(key) ? Double.NaN : metric(item.opt(key), 1e9);
        }

        Stat(JSONObject item, boolean chat) throws IOException {
            task = (int) integer(item, "task", 80);
            at = integer(item, "at", 253402300799L);
            tokens = (int) integer(item, "tokens", 4000000);
            seconds = metric(item.opt("seconds"), 604800);
            if (chat != (task == 0) || at == 0 || seconds == 0 || !(item.opt("ok") instanceof Boolean))
                throw invalid();
            ok = item.optBoolean("ok");
            title = title(task, item.optString("title"));
            String kind = item.optString("stage");
            stage = kind.matches(chat ? "stop|tool-calls|length|error" : "logic|correctness|speed|handoff")
                    ? kind : "other";
            rate = optional(item, "rate");
            ttft = optional(item, "ttft");
            generation = optional(item, "generation");
            gpu5080 = optional(item, "gpu5080");
            gpu4060 = optional(item, "gpu4060");
            localRate = optional(item, "localRate");
            checkSeconds = optional(item, "checkSeconds");
            passed = chat ? 0 : (int) integer(item, "passed", 1000000);
            cloud = !chat && Boolean.TRUE.equals(item.opt("cloud"));
        }
    }

    static final class Worker {
        final double avg, peak;
        final long calls, tokens;
        final SpeedSeries bins;

        Worker(JSONObject item) throws IOException {
            avg=Stat.metric(item.opt("avg"),1e9);
            peak=Stat.metric(item.opt("peak"),1e9);
            calls=Stat.integer(item,"calls",1000000000);
            tokens=Stat.integer(item,"tokens",1000000000000L);
            JSONArray data=item.optJSONArray("bins");
            if(data==null || data.length()!=30)throw invalid();
            double[] values=new double[30];
            for(int i=0;i<values.length;i++)
                values[i]=data.isNull(i)?Double.NaN:Stat.metric(data.opt(i),1e9);
            bins=new SpeedSeries(values);
        }
    }

    static final class Stats {
        final List<Stat> tasks, chats;
        final java.util.Map<String,Worker> workers=new java.util.HashMap<>();

        private static List<Stat> parse(JSONArray items, boolean chat) throws IOException {
            if (items == null || items.length() > 80) throw invalid();
            List<Stat> result = new ArrayList<>();
            for (int i = 0; i < items.length(); i++) result.add(new Stat(row(items, i), chat));
            return result;
        }

        Stats(JSONObject response) throws IOException {
            tasks = parse(response.optJSONArray("tasks"), false);
            chats = parse(response.optJSONArray("chats"), true);
            JSONObject metrics=response.optJSONObject("workers");
            if(metrics!=null)for(String key:new String[]{"5080","4060","total"}){
                JSONObject item=metrics.optJSONObject(key);
                if(item!=null)try {
                    workers.put(key,new Worker(item));
                } catch(IOException ignored) {
                    // An incompatible optional graph must not hide task and chat history.
                }
            }
        }
    }

    Stats stats() throws IOException {
        return new Stats(api(current(), "/echo-mobile/stats", null));
    }

    byte[] speech(String text) throws IOException {
        if (text.isEmpty() || text.length() > 600 || Thread.currentThread().isInterrupted()) throw new IOException();
        Account owner = current();
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(owner.origin + "/echo-mobile/speech").openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setUseCaches(false);
            conn.setConnectTimeout(3500);
            conn.setReadTimeout(12000);
            conn.setRequestMethod("POST");
            conn.setRequestProperty("Accept", "audio/wav");
            conn.setRequestProperty("Cache-Control", "no-store");
            conn.setRequestProperty("Content-Type", "application/json");
            byte[] key = ("opencode:" + owner.token).getBytes(UTF_8);
            conn.setRequestProperty("Authorization", "Basic " + Base64.getEncoder().encodeToString(key));
            byte[] body = new JSONObject().put("text", text).toString().getBytes(UTF_8);
            conn.setDoOutput(true);
            conn.setFixedLengthStreamingMode(body.length);
            if (owner != account || Thread.currentThread().isInterrupted()) throw changed();
            try (OutputStream out = conn.getOutputStream()) { out.write(body); }
            if (conn.getResponseCode() != 200 || !"audio/wav".equalsIgnoreCase(conn.getContentType())
                    || conn.getContentLengthLong() > SpokenAudio.MAX) throw new IOException();
            ByteArrayOutputStream pcm = new ByteArrayOutputStream();
            try (InputStream in = conn.getInputStream()) {
                byte[] chunk = new byte[8192];
                int n;
                while ((n = in.read(chunk)) != -1) {
                    if (Thread.currentThread().isInterrupted() || pcm.size() + n > SpokenAudio.MAX) throw new IOException();
                    pcm.write(chunk, 0, n);
                }
            }
            if (owner != account) throw changed();
            byte[] result = pcm.toByteArray();
            SpokenAudio.validate(result);
            return result;
        } catch (JSONException | RuntimeException e) {
            throw new IOException("PC speech unavailable.");
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    Chat followTarget(String sessionId, Chat shown) throws IOException {
        if(sessionId.isEmpty() || (shown!=null && shown.id.equals(sessionId)))return null;
        Account owner=current();
        if(shown!=null && shown.owner!=owner)throw changed();
        Chat candidate=chat(owner,sessionId);
        return candidate.parent.isEmpty()?candidate:null;
    }

    public Chat chat(String sessionId) throws IOException {
        return chat(current(), sessionId);
    }

    private Chat chat(Account owner, String sessionId) throws IOException {
        JSONObject item = object(api(owner, sessionPath(sessionId), null), "data");
        Chat live = new Chat(owner, item);
        if (!live.id.equals(sessionId) || !object(item, "time").isNull("archived")) throw changed();
        return live;
    }

    private void verify(Account owner, Chat shown) throws IOException {
        if (shown.owner != owner) throw changed();
        Chat live = chat(owner, shown.id);
        if (!shown.sameTarget(live)) throw new TargetChanged(live);
    }

    static boolean localModel(String provider, String model) {
        return ("ollama".equals(provider) || "ollama-side".equals(provider)) && model.length() <= 160
                && model.matches("(?:hf\\.co/)?(?:[A-Za-z0-9][A-Za-z0-9_.-]*/)?[A-Za-z0-9][A-Za-z0-9_.-]*(?::[A-Za-z0-9][A-Za-z0-9_.-]*)?")
                && !model.contains("..") && !model.matches("(?i)(?:.*[:/._-])?cloud(?:[-:._/].*)?");
    }

    static boolean loopback(String value) {
        if (!value.matches("http://127\\.0\\.0\\.1:[0-9]{4,5}/v1/?")) return false;
        int port = URI.create(value).getPort();
        return port >= 1024 && port <= 65535;
    }

    private static String location(Chat c) throws IOException {
        return "?location%5Bdirectory%5D=" + URLEncoder.encode(c.directory, "UTF-8");
    }

    // Start an empty chat, never copy a transcript, saved approvals or private metadata.
    public Chat newChat(Chat template) throws IOException {
        Account owner = current();
        if (!template.canTemplate() || template.owner != owner) throw new IOException("Choose an existing local Ollama chat.");
        String query = location(template);
        JSONObject provider = object(api(owner, "/api/provider/" + template.provider + query, null), "data");
        if (!template.provider.equals(provider.optString("id")) ||
                !loopback(object(provider, "settings").optString("baseURL")) || modelInfo(owner, template) == null)
            throw new IOException("This local model is unavailable. Check the model on your PC.");
        verify(owner, template);
        try {
            JSONObject model = new JSONObject().put("id", template.model).put("providerID", template.provider);
            if (!template.variant.isEmpty()) model.put("variant", template.variant);
            JSONObject body = new JSONObject().put("model", model).put("agent", template.agent)
                    .put("location", new JSONObject().put("directory", template.directory));
            Chat created = new Chat(owner, object(api(owner, "/api/session", body.toString()), "data"));
            if (created.id.equals(template.id) || !template.sameTarget(created)) throw changed();
            return created;
        } catch (JSONException e) { throw invalid(); }
    }

    static final class Choice {
        final String provider,id;
        final boolean local;
        Choice(String provider,String id) {
            this.provider=provider;
            this.id=id;
            local=localModel(provider,id);
        }
        String label() { return (local?"Ollama":"External or custom")+" · "+provider+" / "+id; }
    }

    static List<Choice> choices(JSONArray items) throws IOException {
        List<Choice> models=new ArrayList<>();
        for(int i=0;i<items.length();i++) {
            JSONObject item=row(items,i);
            String provider=item.optString("providerID"), id=item.optString("id");
            if(item.optBoolean("enabled") && provider.matches("[a-zA-Z0-9._-]{1,100}")
                    && id.matches("[a-zA-Z0-9_./:+-]{1,200}")) models.add(new Choice(provider,id));
        }
        models.sort((a,b)->a.local==b.local?a.label().compareToIgnoreCase(b.label()):a.local?-1:1);
        return models;
    }

    List<Choice> choices(Chat c) throws IOException {
        if(!attached(c))throw changed();
        return choices(data(api(c.owner,"/api/model"+location(c),null)));
    }

    Chat switchModel(Chat c,Choice next) throws IOException {
        Account owner=current();
        boolean found=false;
        for(Choice model:choices(c)) if(model.id.equals(next.id)&&model.provider.equals(next.provider))found=true;
        if(!found)throw new IOException("Model unavailable. Refresh the model list.");
        if(next.local) {
            JSONObject provider=object(api(owner,"/api/provider/"+next.provider+location(c),null),"data");
            if(!next.provider.equals(provider.optString("id")) || !loopback(object(provider,"settings").optString("baseURL")))
                throw new IOException("Could not verify the PC's local Ollama endpoint.");
        }
        verify(owner,c);
        if(!Boolean.FALSE.equals(activity(c)))throw new IOException("Wait for this chat to be idle before switching models.");
        try {
            JSONObject ref=new JSONObject().put("providerID",next.provider).put("id",next.id);
            api(owner,sessionPath(c.id)+"/model",new JSONObject().put("model",ref).toString());
        } catch(JSONException e) { throw invalid(); }
        Chat updated=chat(owner,c.id);
        if(!next.provider.equals(updated.provider)||!next.id.equals(updated.model)
                ||!updated.agent.equals(c.agent)||!updated.directory.equals(c.directory))throw new TargetChanged(updated);
        return updated;
    }

    private JSONObject modelInfo(Account owner, Chat c) throws IOException {
        JSONArray items = data(api(owner, "/api/model" + location(c), null));
        for (int i = 0; i < items.length(); i++) {
            JSONObject model = row(items, i);
            if (model.optBoolean("enabled") && c.provider.equals(model.optString("providerID"))
                    && c.model.equals(model.optString("id"))) return model;
        }
        return null;
    }

    public long contextLimit(Chat c) throws IOException {
        Account owner = current();
        if (c.owner != owner || c.model.isEmpty() || c.provider.isEmpty()) return -1;
        long now = System.nanoTime();
        if (c.sameTarget(limitChat) && now - limitTime < 60000000000L) return limitValue;
        JSONObject info = modelInfo(owner, c);
        JSONObject limit = info == null ? null : info.optJSONObject("limit");
        long n = limit == null ? -1 : limit.optLong("context", -1);
        limitValue = n > 0 ? n : -1;
        limitChat = c;
        limitTime = now;
        return limitValue;
    }

    // Match Echo's TokenUsage.total and lastAssistantWithUsage. Unknown is never reported as zero.
    private static long usage(JSONObject value) {
        if (value == null || value.optJSONObject("cache") == null) return -1;
        JSONObject cache = value.optJSONObject("cache");
        long sum = 0;
        for (Object field : new Object[]{value.opt("input"), value.opt("output"), value.opt("reasoning"),
                cache.opt("read"), cache.opt("write")}) {
            if (!(field instanceof Number)) return -1;
            Number n = (Number)field;
            if (n.longValue() < 0 || n.doubleValue() != n.longValue() || n.longValue() > Long.MAX_VALUE - sum) return -1;
            sum += n.longValue();
        }
        return sum;
    }

    static long contextTokens(Chat chat, List<Message> messages) {
        boolean before = chat.revert.isEmpty();
        for (int i = messages.size() - 1; i >= 0; i--) {
            Message message = messages.get(i);
            if (chat.revert.equals(message.id) && !chat.revert.isEmpty()) { before = true; continue; }
            if (!before) continue;
            if (message.resetsContext) return -1;
            if (message.tokens >= 0)
                return message.tokens > 0 && message.provider.equals(chat.provider) && message.model.equals(chat.model)
                        ? message.tokens : -1;
        }
        return -1;
    }

    static final class MessagePage {
        final List<Message> messages;
        final String next;
        MessagePage(JSONObject response, String cursor, int limit) throws IOException {
            JSONArray items = data(response);
            messages = transcript(items);
            JSONObject links = response.optJSONObject("cursor");
            String value = links == null || links.isNull("next") ? "" : links.optString("next");
            next = items.length() < limit || value.length() > 4096 || value.equals(cursor) ? "" : value;
        }
    }

    MessagePage messagePage(String sessionId, String cursor) throws IOException {
        Account owner = current();
        String path = sessionPath(sessionId) + "/message?" + (cursor.isEmpty() ? "order=desc"
                : "cursor=" + URLEncoder.encode(cursor, "UTF-8")) + "&limit=";
        for (int limit : new int[]{40, 6, 1}) {
            if (limit == 40 && sessionId.equals(shortHistory)) continue;
            try {
                return new MessagePage(api(owner, path + limit, null), cursor, limit);
            } catch (LargeResponse e) {
                if (limit == 1) throw e;
                shortHistory = sessionId;
            }
        }
        throw invalid();
    }

    // Only summarize structured activity. Never echo raw commands, output, prompts or reasoning.
    static String activityLabel(JSONObject part) {
        String name = part.optString("name");
        JSONObject state = part.optJSONObject("state");
        String status = state == null ? "" : state.optString("status");
        String label = toolLabel(name, status);
        if (state == null) return label;
        if ("error".equals(status)) label += " · "+failure(state.optJSONObject("error"));
        JSONObject input = state.opt("input") instanceof JSONObject ? state.optJSONObject("input") : null;
        if (input != null) {
            if (name.matches("edit|write|read|glob|list|grep|apply_patch|patch|test")) {
                String path = input.optString("filePath", input.optString("path",""));
                if (!path.isEmpty() && path.length() <= 180 && path.matches("[\\p{L}0-9_./ -]+")
                        && !path.contains("/auth/connect/")) label += " · " + path;
                if (name.equals("apply_patch") || name.equals("patch")) {
                    java.util.regex.Matcher m = java.util.regex.Pattern.compile(
                            "(?m)^\\*\\*\\* (Add|Update|Delete) File: ([\\p{L}0-9_./ -]{1,180})$").matcher(input.optString("patchText"));
                    int count = 0;
                    while (m.find()) {
                        if (++count <= 3 && !m.group(2).contains("/auth/connect/"))
                            label += "\n  " + m.group(1) + " " + m.group(2);
                    }
                    if (count > 3) label += "\n  +" + (count-3) + " more files";
                }
            } else if (name.equals("todowrite")) {
                JSONArray todos = input.optJSONArray("todos");
                if (todos != null) {
                    int done = 0, active = 0;
                    for (int i = 0; i < todos.length(); i++) {
                        JSONObject todo = todos.optJSONObject(i);
                        if (todo == null) continue;
                        if ("completed".equals(todo.optString("status"))) done++;
                        if ("in_progress".equals(todo.optString("status"))) active++;
                    }
                    label += " · " + done + "/" + todos.length() + " complete · " + active + " active";
                }
            } else if (name.matches("bash|shell")) {
                String command = input.optString("command").trim();
                java.util.regex.Matcher match = java.util.regex.Pattern.compile(
                        "(?:^|&&\\s*|;\\s*)(pytest|python3? -m (?:pytest|unittest)|(?:bun|npm|pnpm|yarn|cargo|go) test|gradlew test|mvn test)\\b").matcher(command);
                if (match.find()) label = toolLabel("test",status) + " · " + match.group(1);
                else {
                    String exe = command.split("\\s+",2)[0];
                    if (exe.matches("git|rg|grep|find|ls|cat|sed|make|java|javac|python3?|bun|node|npm|cargo|go|bash"))
                        label += " · " + exe;
                }
            }
        }
        JSONObject meta = state.optJSONObject("metadata");
        if (meta != null) {
            Object exit = meta.has("exit") ? meta.opt("exit") : meta.opt("exitCode");
            if (exit instanceof Number) label += " · exit " + exit;
            if ("running".equals(meta.optString("status")) && name.equals("shell")) label += " · background running";
            JSONArray files = meta.optJSONArray("files");
            if (files != null) {
                int measured = 0;
                long added = 0, removed = 0;
                for (int i = 0; i < files.length(); i++) {
                    JSONObject diff = files.optJSONObject(i);
                    if (diff == null || !(diff.opt("additions") instanceof Number) || !(diff.opt("deletions") instanceof Number)) continue;
                    measured++;
                    added += diff.optLong("additions");
                    removed += diff.optLong("deletions");
                }
                if (measured > 0) label += " · +" + added + " −" + removed;
            }
        }
        JSONObject time = part.optJSONObject("time");
        if (time != null) {
            long start = time.optLong("ran");
            if (start <= 0) start = time.optLong("created");
            long elapsed = time.optLong("completed") - start;
            if (start > 0 && elapsed >= 0) label += " · " + (elapsed < 1000 ? elapsed + " ms" : elapsed / 1000 + " s");
        }
        return label;
    }

    static String toolLabel(String name, String state) {
        String action;
        switch (name) {
            case "read": action = "Read file"; break;
            case "edit": case "patch": case "apply_patch": action = "Edit files"; break;
            case "write": action = "Write file"; break;
            case "bash": case "shell": action = "Run command"; break;
            case "grep": case "glob": case "list": action = "Find files"; break;
            case "websearch": case "webfetch": action = "Check web"; break;
            case "todowrite": action = "Task progress"; break;
            case "task": case "subagent": action = "Delegate task"; break;
            case "test": action = "Run tests"; break;
            default: action = "Tool";
        }
        switch (state) {
            case "completed": return action + " · done";
            case "error": return action + " · failed";
            case "streaming": return action + " · preparing";
            case "running": return action + " · running";
            default: return action;
        }
    }

    // Never relay response bodies, tool arguments or provider exception text to notifications or speech.
    static String failure(JSONObject error) {
        if(error==null)return "No error details reported";
        String type=error.optString("type");
        if(!type.matches("[a-zA-Z0-9._-]{1,80}"))type="Error";
        long status=error.optLong("status");
        String code=type+(status>=100&&status<=599?" HTTP "+status:"");
        String message=error.optString("message").toLowerCase(java.util.Locale.ROOT);
        if(status==429)return code+" · provider rate limit";
        if(status==401||status==403)return code+" · provider refused access";
        if(message.contains("context"))return code+" · model context exhausted";
        if(message.contains("truncat")||message.contains("output token"))return code+" · output limit reached";
        if(message.contains("repet")||message.contains("loop detected"))return code+" · repetitive generation";
        if(message.contains("json")||message.contains("tool argument"))return code+" · invalid structured output";
        if(message.contains("timed out")||message.contains("timeout"))return code+" · timed out";
        if(message.contains("memory"))return code+" · memory error";
        if(message.contains("connection refused"))return code+" · connection refused";
        return code;
    }

    static List<Message> transcript(JSONArray items) throws IOException {
        List<Message> result = new ArrayList<>();
        for (int i = items.length() - 1; i >= 0; i--) {
            JSONObject item = row(items, i);
            String type = item.optString("type");
            if ("user".equals(type)) {
                String text = item.optString("text");
                result.add(new Message(item, "user", text.trim().isEmpty() ? "Attachment" : text, false));
            } else if ("assistant".equals(type)) {
                JSONArray content = item.optJSONArray("content");
                if (content == null) throw invalid();
                StringBuilder text = new StringBuilder();
                StringBuilder tools = new StringBuilder();
                StringBuilder thought = new StringBuilder();
                JSONObject ref = item.optJSONObject("model");
                String provider = ref == null ? "" : ref.optString("providerID");
                boolean showThoughts = provider.matches("ollama|ollama-side|local5080|local4060");
                for (int j = 0; j < content.length(); j++) {
                    JSONObject part = row(content, j);
                    if ("text".equals(part.optString("type"))) {
                        if (text.length() > 0) text.append('\n');
                        text.append(part.optString("text"));
                    } else if (showThoughts && "reasoning".equals(part.optString("type"))) {
                        // Only the display text already supplied by the paired PC, never native metadata.
                        String fragment = part.optString("text").trim();
                        if (!fragment.isEmpty()) {
                            if (thought.length() > 0) thought.append("\n\n");
                            thought.append(fragment);
                        }
                    } else if ("tool".equals(part.optString("type"))) {
                        if (tools.length() > 0) tools.append('\n');
                        tools.append(activityLabel(part));
                    }
                }
                boolean spoken = !text.toString().trim().isEmpty();
                if (thought.length() > 0)
                    result.add(new Message(item, "thought", thought.toString(), !spoken && tools.length()==0 && !item.has("error")));
                if (tools.length() > 0) result.add(new Message(item, "tool", tools.toString(), !spoken));
                if (spoken) result.add(new Message(item, "assistant", text.toString(), true));
                String route=ref==null?"Generation":visible(provider+" / "+ref.optString("id"));
                JSONObject retry=item.optJSONObject("retry");
                if(retry!=null)result.add(new Message(item,"status",route+" · retry "+retry.optLong("attempt")+" · "+
                        failure(retry.optJSONObject("error")),false));
                if (item.has("error")) result.add(new Message(item,"status",route+" failed · "+failure(item.optJSONObject("error")), !spoken && tools.length()==0));
                else if ("length".equals(item.optString("finish"))) result.add(new Message(item,"status",route+" · output limit reached",false));
            } else if ("compaction".equals(type)) {
                String state = item.optString("status");
                String label = "completed".equals(state) ? "Conversation summarized"
                        : "failed".equals(state) ? "Summary failed" : "Summarizing conversation";
                if(item.has("error"))label+=" · "+failure(item.optJSONObject("error"));
                result.add(new Message(item, "status", label, false));
            } else if ("idle".equals(type) && !"succeeded".equals(item.optString("outcome"))) {
                result.add(new Message(item, "status", "interrupted".equals(item.optString("outcome"))
                        ? "Task stopped" : "Task failed · "+failure(item.optJSONObject("error")), false));
            }
        }
        return result;
    }

    boolean attached(Chat chat) { return chat != null && chat.owner == account; }

    // A temporary status failure must not hide an independently verified permission.
    // Null means unknown, so the UI must neither offer Stop nor infer that work ended.
    Boolean activity(Chat chat) throws IOException {
        if (!attached(chat)) throw changed();
        try {
            return object(api(chat.owner, "/api/session/active", null), "data").has(chat.id);
        } catch (IOException error) {
            if (!attached(chat) || error instanceof Notice) throw error;
            return null;
        }
    }

    public void send(Chat shown, String text, String messageID) throws IOException {
        if (text == null || text.trim().isEmpty()) throw new IOException("Enter a message first.");
        Account owner = current();
        String path = sessionPath(shown.id);
        verify(owner, shown);
        String body = "{\"metadata\":{\"echoOrigin\":\"android\"},\"id\":" + JSONObject.quote(messageID) + ",\"text\":" + JSONObject.quote(text) + "}";
        object(api(owner, path + "/prompt", body), "data");
    }

    void queueRequest(String text,String id) throws IOException {
        String body="{\"id\":"+JSONObject.quote(id)+",\"text\":"+JSONObject.quote(text)+"}";
        JSONObject result=api(current(),"/echo-mobile/requests",body);
        if(!id.equals(result.optString("id")) || !Boolean.TRUE.equals(result.opt("queued")))
            throw new Notice("Swarm didn't confirm the request. Your draft is still here.");
    }

    public void interrupt(String sessionId) throws IOException {
        JSONObject result = api(current(), sessionPath(sessionId) + "/interrupt", "{}");
        if (!result.optBoolean("interrupted")) throw new IOException("This chat is already idle.");
    }

    private List<Permission> permissions(Chat root, String id) throws IOException {
        JSONArray items = data(api(root.owner, sessionPath(id) + "/permission", null));
        List<Permission> result = new ArrayList<>();
        for (int i = 0; i < items.length(); i++) result.add(new Permission(root, id, row(items, i)));
        return result;
    }

    List<Permission> permissions(Chat root) throws IOException {
        return permissions(root, root.id);
    }

    private static boolean childOf(Chat root, Chat child) {
        return root.owner == child.owner && root.parent.isEmpty() && !root.id.equals(child.id)
                && root.id.equals(child.parent) && !root.project.isEmpty() && root.project.equals(child.project)
                && !root.directory.isEmpty() && root.directory.equals(child.directory);
    }

    static final class ChildPage {
        final List<Permission> requests;
        final String next;
        ChildPage(List<Permission> requests, String next) {
            this.requests = requests;
            this.next = next;
        }
    }

    // Query only direct children of this chat. Bound the work per background poll.
    ChildPage childPermissions(Chat root, String cursor) throws IOException {
        final int limit = 3;
        String filter = cursor.isEmpty() ? "parentID=" + root.id + "&archived=false&order=desc"
                : "cursor=" + URLEncoder.encode(cursor, "UTF-8");
        JSONObject page = api(root.owner, "/api/session?" + filter + "&limit=" + limit, null);
        JSONArray items = data(page);
        if (items.length() > limit) throw invalid();
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = row(items, i);
            Chat child = new Chat(root.owner, item);
            if (!childOf(root, child) || !object(item, "time").isNull("archived")) continue;
            List<Permission> pending;
            try {
                pending = permissions(root, child.id);
            } catch (UnavailableList | LargeResponse unavailable) {
                if (!attached(root)) throw changed();
                // One unavailable child must not obscure other agents on this page.
                continue;
            }
            if (!pending.isEmpty()) return new ChildPage(pending, cursor);
        }
        JSONObject pagination = page.optJSONObject("cursor");
        String next = items.length() == limit && pagination != null && !pagination.isNull("next")
                ? pagination.optString("next", "") : "";
        if (next.length() > 4096 || next.equals(cursor)) next = "";
        return new ChildPage(new ArrayList<>(), next);
    }

    enum Decision { ONCE, ALWAYS, REJECT }
    static String replyBody(Decision decision, String rule) throws IOException {
        if (decision == Decision.ONCE) return "{\"decision\":\"once\"}";
        if (decision == Decision.REJECT) return "{\"decision\":\"reject\"}";
        if (decision == Decision.ALWAYS && rule != null && !rule.trim().isEmpty())
            return "{\"decision\":\"always\"}";
        throw changed();
    }
    void decide(Chat shown, Permission request, Decision decision) throws IOException {
        if (!attached(shown) || request == null || request.root != shown) throw changed();
        Account owner = shown.owner;
        if (request.child()) {
            Chat root = chat(owner, shown.id);
            Chat child = chat(owner, request.sessionId);
            if (!shown.project.equals(root.project) || !shown.directory.equals(root.directory)
                    || !childOf(root, child)) throw changed();
        }
        String path = sessionPath(request.sessionId) + "/permission/" + request.id;
        JSONObject pending = object(api(owner, path, null), "data");
        if (!request.snapshot.equals(pending.toString())) throw changed();
        api(owner, path + "/reply", replyBody(decision, request.savedRule));
    }

    static String sessionPath(String id) throws IOException {
        if (id == null || !id.matches("ses[A-Za-z0-9_-]{1,160}")) throw invalid();
        return "/api/session/" + id;
    }

    private static IOException invalid() { return new IOException("Unexpected reply from Nightfall Cortex. Check the PC and link."); }
    private static IOException changed() { return new IOException("That request changed. Refresh and review it again."); }

    private static JSONObject object(JSONObject item, String key) throws IOException {
        JSONObject value = item.optJSONObject(key);
        if (value == null) throw invalid();
        return value;
    }

    private static JSONObject row(JSONArray items, int i) throws IOException {
        JSONObject value = items.optJSONObject(i);
        if (value == null) throw invalid();
        return value;
    }

    private static JSONArray data(JSONObject root) throws IOException {
        JSONArray value = root.optJSONArray("data");
        if (value == null) throw invalid();
        return value;
    }

    static String visible(String text) {
        StringBuilder safe = new StringBuilder();
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if ((Character.isISOControl(c) && c != '\n') || Character.getType(c) == Character.FORMAT)
                safe.append(String.format("\\u%04x", (int) c));
            else safe.append(c);
        }
        return safe.toString();
    }

    private Account current() throws IOException {
        Account current = account;
        if (current == null) throw new IOException(REPAIR);
        return current;
    }

    private JSONObject api(Account owner, String path, String body) throws IOException {
        if (owner != account) throw changed();
        JSONObject value = request(owner.origin, owner, path, body);
        if (owner != account) throw changed();
        return value;
    }

    // Never propagate raw transport/parser exceptions. They can contain the one-use URL or response.
    private static class Notice extends IOException {
        Notice(String message) { super(message); }
    }

    private static final class UnavailableList extends Notice {
        UnavailableList() { super("Approval list unavailable. Refresh to check again."); }
    }

    private static final class LargeResponse extends Notice {
        LargeResponse() { super("This response is too large. Open it on your PC."); }
    }

    private JSONObject request(String origin, Account owner, String path, String body) throws IOException {
        return request(origin, owner, path, body, false);
    }

    private JSONObject request(String origin, Account owner, String path, String body, boolean patch) throws IOException {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(origin + path).openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setUseCaches(false);
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(15000);
            conn.setRequestProperty("Accept", "application/json");
            conn.setRequestProperty("Cache-Control", "no-store");
            if (path.contains("/message?"))
                conn.setRequestProperty("X-OpenCode-Capabilities", "experimental-media-uri");
            if (owner != null) {
                byte[] value = ("opencode:" + owner.token).getBytes(UTF_8);
                conn.setRequestProperty("Authorization", "Basic " + Base64.getEncoder().encodeToString(value));
            }
            if (body != null) {
                byte[] content = body.getBytes(UTF_8);
                conn.setRequestMethod(patch ? "PATCH" : "POST");
                conn.setRequestProperty("Content-Type", "application/json");
                conn.setDoOutput(true);
                conn.setFixedLengthStreamingMode(content.length);
                try (OutputStream out = conn.getOutputStream()) { out.write(content); }
            }
            int status = conn.getResponseCode();
            // Older paired bridges return 401 for unknown routes. Leave pairing
            // intact until a known endpoint confirms the login has expired.
            if ((status == 401 || status == 404) && path.equals("/echo-mobile/requests"))
                throw new Notice("Swarm inbox unavailable. Check your pairing and update the PC bridge.");
            if ((status == 401 || status == 404) && path.equals("/echo-mobile/stats"))
                throw new Notice("Stats are unavailable. Check your pairing and update the PC bridge.");
            if (status == 401) {
                if (owner == null) throw new Notice("That link expired or was used. " + REPAIR);
                synchronized (this) {
                    if (account == owner) clear();
                }
                throw new Notice("Your sign-in expired. " + REPAIR);
            }
            if (status >= 300 && status < 400) throw new Notice("Nightfall Cortex refused a redirect. " + REPAIR);
            if ((status == 404 || (status >= 500 && status < 600)) && path.endsWith("/permission"))
                throw new UnavailableList();
            if (status == 404 && path.contains("/permission/")) throw new Notice("That approval is no longer pending.");
            if (patch) {
                if (status == 204) return new JSONObject();
                throw new Notice("Archive change was not confirmed. Refresh the chat list.");
            }
            if (status == 204 && (path.endsWith("/reply") || path.endsWith("/model"))) return new JSONObject();
            if (status >= 500 && status < 600 && path.equals("/api/session/active"))
                throw new IOException("Activity unavailable.");
            if (status != 200) throw new Notice("Nightfall Cortex returned HTTP " + status + ". Check the PC and refresh.");
            ByteArrayOutputStream buffer = new ByteArrayOutputStream();
            try (InputStream in = conn.getInputStream()) {
                byte[] chunk = new byte[8192];
                int n;
                while ((n = in.read(chunk)) != -1) {
                    if (buffer.size() + n > (path.equals("/echo-mobile/stats") ? 128 : 4096) * 1024) throw new LargeResponse();
                    buffer.write(chunk, 0, n);
                }
            }
            return new JSONObject(buffer.toString("UTF-8"));
        } catch (Notice e) {
            throw e;
        } catch (SSLException e) {
            throw new IOException("Could not verify the secure connection to your PC.");
        } catch (JSONException e) {
            throw invalid();
        } catch (IOException | RuntimeException e) {
            throw new IOException(body == null ? "Can't reach Nightfall Cortex. Check the PC and its remote connection."
                    : "Connection lost. Refresh the chat before trying again.");
        } finally {
            if (conn != null) conn.disconnect();
        }
    }
}
