package app.larpcode.echo;

import android.content.Context;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** Standalone JDK test. Run with assertions on. All requests are intercepted in this JVM. */
public final class ChildApprovalTest {
    static final String ROOT = "ses_root", CHILD = "ses_child";
    static final String CHAT = "/api/session/"+ROOT, SUB = "/api/session/"+CHILD;
    static final String KIDS = "/api/session?parentID="+ROOT+"&archived=false&order=desc&limit=3";
    static final String ASK = SUB+"/permission/per_demo";
    static final Deque<Reply> script = new ArrayDeque<>();
    static int writes;

    static class Reply {
        String path, decision;
        Boolean archive;
        JSONObject result;
        int status = 200;
        Runnable during;
    }
    static Reply send(String path,Object data) {
        Reply next=new Reply();
        next.path=path;
        next.result=new JSONObject().put("data",data);
        script.add(next);
        return next;
    }
    static void reply(String path,String decision) {
        Reply next=send(path+"/reply",null);
        next.status=204;
        next.decision=decision;
    }
    static class Transport extends HttpURLConnection {
        ByteArrayOutputStream body=new ByteArrayOutputStream();
        Transport(URL url) { super(url); }
        // Android supports PATCH, while the JDK base class rejects it before reaching this test transport.
        public void setRequestMethod(String verb) throws ProtocolException {
            if ("PATCH".equals(verb)) method=verb;
            else super.setRequestMethod(verb);
        }
        public boolean usingProxy() { return false; }
        public void connect() { throw new AssertionError("No sockets"); }
        public void disconnect() {}
        public OutputStream getOutputStream() { return body; }
        public int getResponseCode() throws IOException {
            Reply next=script.remove();
            assert next.path.equals(url.getFile()) : url;
            if ("PATCH".equals(method)) {
                writes++;
                assert next.archive!=null && next.decision==null;
                assert CHAT.equals(url.getFile());
                assert body.toString("UTF-8").equals("{\"archived\":"+next.archive+"}");
            } else if ("POST".equals(method) && url.getFile().equals(CHAT+"/model")) {
                writes++;
                assert body.toString("UTF-8").equals("{model={providerID=ollama, id=qwen:35b}}");
            } else if ("POST".equals(method)) {
                writes++;
                assert next.decision!=null;
                assert body.toString("UTF-8").equals("{\"decision\":\""+next.decision+"\"}");
            } else assert "GET".equals(method) && next.decision==null && next.archive==null;
            if(next.during!=null)next.during.run();
            if(next.status==0)throw new IOException("Synthetic outage");
            JSONObject.reply=next.result;
            return next.status;
        }
        public InputStream getInputStream() {
            return new ByteArrayInputStream("fixture".getBytes(StandardCharsets.UTF_8));
        }
    }

    // Inject only a synthetic in-memory account, avoiding Android keystore and pairing entirely.
    static void signIn(EchoClient client) {
        try {
            var field=EchoClient.class.getDeclaredField("account");
            field.setAccessible(true);
            var constructor=field.getType().getDeclaredConstructor(String.class,String.class);
            constructor.setAccessible(true);
            field.set(client,constructor.newInstance("https://fixture.invalid","fixture"));
        } catch(ReflectiveOperationException e) { throw new AssertionError(e); }
    }
    static JSONObject chat(String id,String parent) {
        JSONObject row=new JSONObject().put("id",id).put("projectID","demo")
                .put("location",new JSONObject().put("directory","/demo")).put("time",new JSONObject());
        if(parent!=null)row.put("parentID",parent);
        return row;
    }
    static JSONObject ask(String id) {
        return new JSONObject().put("id","per_demo").put("sessionID",id).put("action","edit")
                .put("resources",new JSONArray("demo.java")).put("save",new JSONArray("*.java"));
    }
    interface Action { void run() throws IOException; }
    static void rejected(Action task) {
        int prior=writes;
        try { task.run();throw new AssertionError("Unexpected success"); }
        catch(IOException expected) {}
        assert prior==writes && script.isEmpty();
    }
    static void live() {
        send(CHAT,chat(ROOT,null));
        send(SUB,chat(CHILD,ROOT));
    }
    static JSONObject archivedRoot() {
        return chat(ROOT,null).put("time",new JSONObject().put("archived",5));
    }
    static void quiet(JSONObject latest) {
        send(CHAT,chat(ROOT,null));
        send("/api/session/active",new JSONObject());
        for (String key:new String[]{"permission","form","inbox"}) send(CHAT+"/"+key,new JSONArray());
        send("/api/session?parentID="+ROOT+"&archived=false&order=desc&limit=50",new JSONArray());
        send("/api/session/active",new JSONObject());
        send(CHAT,latest);
    }
    static void archives(EchoClient api) throws IOException {
        signIn(api);
        final String active="/api/session/active";
        send("/api/session?parentID=null&archived=false&order=desc&limit=50",
                new JSONArray(chat(ROOT,null),archivedRoot(),chat(CHILD,ROOT)));
        List<EchoClient.Chat> shown=api.sessions(false);
        assert shown.size()==1 && !shown.get(0).archived;
        EchoClient.Chat root=shown.get(0);
        Action archive=()->api.setArchived(root,true);
        rejected(()->api.setArchived(root,false));
        for(JSONObject stale:new JSONObject[]{archivedRoot(),chat(ROOT,CHILD),chat(CHILD,null),
                chat(ROOT,null).put("projectID","other"),chat(ROOT,null).put("agent","other"),
                chat(ROOT,null).put("time",new JSONObject().put("updated",1))}) {
            send(CHAT,stale);rejected(archive);
        }
        send(CHAT,chat(ROOT,null));send(active,new JSONObject().put(ROOT,true));rejected(archive);
        send(CHAT,chat(ROOT,null));send(active,null).status=503;rejected(archive);
        for (String key:new String[]{"permission","form","inbox"}) {
            send(CHAT,chat(ROOT,null));send(active,new JSONObject());
            for(String item:new String[]{"permission","form","inbox"}) {
                if(item.equals(key)){send(CHAT+"/"+item,new JSONArray(ask(ROOT)));break;}
                send(CHAT+"/"+item,new JSONArray());
            }
            rejected(archive);
        }
        send(CHAT,chat(ROOT,null));send(active,new JSONObject());
        for(String key:new String[]{"permission","form","inbox"})send(CHAT+"/"+key,new JSONArray());
        send("/api/session?parentID="+ROOT+"&archived=false&order=desc&limit=50",new JSONArray(chat(CHILD,ROOT)));
        send(SUB+"/permission",new JSONArray(ask(CHILD)));rejected(archive);
        quiet(chat(ROOT,null).put("title","Changed"));rejected(archive);
        quiet(chat(ROOT,null));Reply yes=send(CHAT,null);yes.archive=true;yes.status=204;
        api.setArchived(root,true);
        send("/api/session?parentID=null&archived=true&order=desc&limit=50",new JSONArray(archivedRoot(),chat(ROOT,null)));
        List<EchoClient.Chat> hidden=api.sessions(true);
        assert hidden.size()==1 && hidden.get(0).archived;
        EchoClient.Chat saved=hidden.get(0);
        send(CHAT,chat(ROOT,null));rejected(()->api.setArchived(saved,false));
        send(CHAT,archivedRoot());Reply no=send(CHAT,null);no.archive=false;no.status=204;
        api.setArchived(saved,false);
        send(CHAT,chat(ROOT,null)).during=()->signIn(api);rejected(archive);
        rejected(archive);
        assert writes==6 && script.isEmpty();
    }

    private static void liveWorkers() {
        JSONObject worker=new JSONObject().put("gpu","5080").put("state","reviewing").put("task","Review compaction.ts");
        JSONObject call=new JSONObject().put("gpu","4060").put("ok",true).put("tokens",90).put("seconds",2).put("tps",45);
        JSONObject partial=new JSONObject().put("gpu","5080").put("seconds",-1).put("tokens","bad");
        JSONObject stopped=new JSONObject().put("ok",false).put("outcome","Test failed");
        Desktop status=new Desktop(new JSONObject().put("version",1).put("cards",new JSONArray(worker))
            .put("recent",new JSONArray(call,partial,stopped)));
        assert status.generating && status.summary.contains("Review compaction.ts");
        assert status.local.contains("1 worker") && !status.local.contains("45.0");
        assert status.details.contains("Completed   2s   90 tokens   45.0 tok/s");
        assert status.details.contains("Status unknown") && !status.details.contains("-1s");
        assert status.details.contains("Stopped\nTest failed");
    }

    public static void main(String[] args) throws Exception {
        liveWorkers();
        if(!ChildApprovalTest.class.desiredAssertionStatus())throw new AssertionError("Use -ea");
        URL.setURLStreamHandlerFactory(protocol -> new URLStreamHandler() {
            protected URLConnection openConnection(URL url) { return new Transport(url); }
        });
        EchoClient api=new EchoClient(new Context());
        signIn(api);
        JSONObject model=new JSONObject().put("providerID","ollama").put("id","qwen:35b").put("enabled",true);
        java.util.List<EchoClient.Choice> models=EchoClient.choices(new JSONArray(
                new JSONObject().put("providerID","remote").put("id","cloud").put("enabled",true),
                new JSONObject().put("providerID","remote").put("id","off").put("enabled",false),model));
        assert models.size()==2&&models.get(0).local&&!models.get(1).local;
        JSONObject err=new JSONObject().put("message","output token limit secret").put("type","TokenError");
        JSONObject bad=new JSONObject().put("type","assistant").put("model",model).put("content",new JSONArray())
                .put("retry",new JSONObject().put("attempt",2).put("error",err)).put("error",err);
        java.util.List<EchoClient.Message> diagnostics=EchoClient.transcript(new JSONArray(bad));
        assert diagnostics.size()==2&&diagnostics.get(0).text.contains("retry 2");
        assert diagnostics.get(1).text.contains("qwen:35b failed · TokenError · output limit reached");
        assert !diagnostics.get(1).text.contains("secret");
        JSONObject call = new JSONObject().put("type","tool").put("name","bash")
                .put("time",new JSONObject().put("created",100L).put("completed",1300L))
                .put("state",new JSONObject().put("status","completed")
                .put("metadata",new JSONObject().put("exit",0))
                .put("input",new JSONObject().put("command","bun test --key secret")));
        JSONObject edit = new JSONObject().put("type","tool").put("name","edit")
                .put("state",new JSONObject().put("status","running")
                .put("input",new JSONObject().put("filePath","src/hello.java").put("newString","secret")));
        JSONObject assistant = new JSONObject().put("type","assistant").put("id","msg_response")
                .put("content",new JSONArray(call,edit,new JSONObject().put("type","reasoning").put("text","secret")));
        Object[] batch = new Object[40];
        Arrays.fill(batch,new JSONObject().put("type","idle").put("outcome","succeeded"));
        batch[0]=assistant;
        send(CHAT+"/message?order=desc&limit=40",new JSONArray(batch))
                .result.put("cursor",new JSONObject().put("next","next/+"));
        EchoClient.MessagePage first=api.messagePage(ROOT,"");
        assert first.messages.size()==1;
        JSONObject sideReply = new JSONObject().put("type","assistant").put("id","msg_local")
                .put("model",new JSONObject().put("providerID","ollama-side"))
                .put("content",new JSONArray(new JSONObject().put("type","reasoning").put("text","Inspecting files"),
                        call,new JSONObject().put("type","text").put("text","Done")));
        java.util.List<EchoClient.Message> rows=EchoClient.transcript(new JSONArray(sideReply));
        assert rows.size()==3 : rows.size();
        assert "thought".equals(rows.get(0).role) && "Inspecting files".equals(rows.get(0).text);
        assert "tool".equals(rows.get(1).role) && !rows.get(1).text.contains("secret");
        assert "assistant".equals(rows.get(2).role) && "Done".equals(rows.get(2).text);
        sideReply.put("model",new JSONObject().put("providerID","remote"));
        assert EchoClient.transcript(new JSONArray(sideReply)).size()==2;
        String detail=first.messages.get(0).text;
        assert detail.contains("Run tests · done · bun test · exit 0 · 1 s") : detail;
        assert detail.contains("Edit files · running · src/hello.java") && !detail.contains("secret");
        JSONObject patch = new JSONObject().put("name","patch").put("state",new JSONObject()
                .put("status","completed").put("input",new JSONObject().put("patchText","*** Update File: src/echo.java\n+secret"))
                .put("metadata",new JSONObject().put("files",new JSONArray(new JSONObject().put("additions",2).put("deletions",1)))));
        assert EchoClient.activityLabel(patch).equals("Edit files · done\n  Update src/echo.java · +2 −1") : EchoClient.activityLabel(patch);
        JSONObject progress = new JSONObject().put("name","todowrite").put("state",new JSONObject().put("status","completed")
                .put("input",new JSONObject().put("todos",new JSONArray(new JSONObject().put("status","completed"),
                        new JSONObject().put("status","in_progress")))));
        assert EchoClient.activityLabel(progress).contains("1/2 complete · 1 active");
        send(CHAT+"/message?cursor=next%2F%2B&limit=40",new JSONArray(
                new JSONObject().put("type","user").put("text","hello")))
                .result.put("cursor",new JSONObject().put("next","next/+"));
        EchoClient.MessagePage previous=api.messagePage(ROOT,first.next);
        assert previous.next.isEmpty() && previous.messages.get(0).text.equals("hello");
        send(CHAT,chat(ROOT,null));
        EchoClient.Chat parent=api.chat(ROOT);
        // Follow a new PC session that was absent when the list opened.
        send("/api/session?parentID=null&archived=false&order=desc&limit=50",new JSONArray(chat(ROOT,null)));
        assert api.sessions().size()==1;
        send("/api/session/ses_newpc",chat("ses_newpc",null));
        assert api.followTarget("ses_newpc",parent).id.equals("ses_newpc");
        assert api.followTarget(ROOT,parent)==null && api.followTarget("",parent)==null;
        send(SUB,chat(CHILD,ROOT));
        assert api.followTarget(CHILD,parent)==null;
        send(SUB,chat(CHILD,null).put("time",new JSONObject().put("archived",1)));
        rejected(()->api.followTarget(CHILD,parent));
        send(SUB,chat(ROOT,null));
        rejected(()->api.followTarget(CHILD,parent));
        send(CHAT+"/permission",new JSONArray());
        assert api.permissions(parent).isEmpty();
        send(KIDS,new JSONArray(chat("ses_other","ses_foreign"),chat("ses_archived",ROOT).put("time",
                new JSONObject().put("archived",1)),chat("ses_moved",ROOT).put("location",
                new JSONObject().put("directory","/different")))).result.put("cursor", new JSONObject().put("next","page_2"));
        EchoClient.ChildPage skipped=api.childPermissions(parent,"");
        assert skipped.requests.isEmpty() && skipped.next.equals("page_2") && script.isEmpty();
        send("/api/session?cursor=page_2&limit=3",new JSONArray(chat(CHILD,ROOT)));
        send(SUB+"/permission",new JSONArray());
        EchoClient.ChildPage end=api.childPermissions(parent,skipped.next);
        assert end.requests.isEmpty() && end.next.isEmpty();
        send(KIDS,new JSONArray(chat("ses_1",ROOT),chat("ses_2",ROOT),chat("ses_3",ROOT),chat("ses_4",ROOT)));
        rejected(()->api.childPermissions(parent,""));
        send(KIDS,new JSONArray(chat("ses_other","ses_foreign"),chat("ses_unknown",ROOT).put("projectID","other"),
                chat(CHILD,ROOT)));
        send(SUB+"/permission",new JSONArray(ask(CHILD)));
        EchoClient.Permission child=api.childPermissions(parent,"").requests.get(0);
        assert child.child() && child.detail.contains(CHILD) && child.savedRule.contains("*.java");
        for(int status:new int[]{404,503,403}) {
            send(KIDS,new JSONArray(chat("ses_gone",ROOT),chat(CHILD,ROOT)));
            send("/api/session/ses_gone/permission",null).status=status;
            if(status==403) {
                rejected(()->api.childPermissions(parent,""));
            } else {
                send(SUB+"/permission",new JSONArray(ask(CHILD)));
                assert api.childPermissions(parent,"").requests.get(0).matches(child);
            }
        }
        // A page can end on the page boundary without returning a cursor.
        send(KIDS,new JSONArray(chat("ses_a","ses_other"),chat("ses_b","ses_other"),chat("ses_c","ses_other")));
        assert api.childPermissions(parent,"").next.isEmpty();
        for(EchoClient.Decision action:EchoClient.Decision.values()) {
            live();
            send(ASK,ask(CHILD));
            reply(ASK,action.name().toLowerCase(Locale.ROOT));
            api.decide(parent,child,action);
        }
        assert writes==3;
        send(CHAT+"/permission",new JSONArray(ask(ROOT)));
        EchoClient.Permission local=api.permissions(parent).get(0);
        assert !local.child() && !local.matches(child);
        send(CHAT+"/permission/per_demo",ask(ROOT));
        reply(CHAT+"/permission/per_demo","once");
        api.decide(parent,local,EchoClient.Decision.ONCE);
        send(KIDS,new JSONArray(chat(CHILD,ROOT)));
        send(SUB+"/permission",new JSONArray(ask("ses_other")));
        rejected(()->api.childPermissions(parent,""));
        send(KIDS,new JSONArray(chat(CHILD,ROOT)));
        send(SUB+"/permission",new JSONArray(ask(CHILD).put("save",new JSONArray(""))));
        EchoClient.Permission onceOnly=api.childPermissions(parent,"").requests.get(0);
        assert onceOnly.savedRule==null;
        live();
        send(ASK,ask(CHILD).put("save",new JSONArray("")));
        rejected(()->api.decide(parent,onceOnly,EchoClient.Decision.ALWAYS));
        Action approve=()->api.decide(parent,child,EchoClient.Decision.ONCE);
        for(JSONObject changed:new JSONObject[]{ask("ses_wrong"),ask(CHILD).put("save",new JSONArray("*")),
                ask(CHILD).put("resources",new JSONArray("other"))}) {
            live();
            send(ASK,changed);
            rejected(approve);
        }
        for(JSONObject stale:new JSONObject[]{chat(CHILD,"ses_else"),chat("ses_else",ROOT),
                chat(CHILD,ROOT).put("projectID","other"),chat(CHILD,ROOT).put("time",new JSONObject().put("archived",1))}) {
            send(CHAT,chat(ROOT,null));
            send(SUB,stale);
            rejected(approve);
        }
        live();
        send(ASK,null).status=404;
        rejected(approve);
        send(CHAT,chat(ROOT,null));
        send(SUB,null).status=404;
        rejected(approve);
        send(CHAT,chat(ROOT,null));
        EchoClient.Chat another=api.chat(ROOT);
        rejected(()->api.decide(another,child,EchoClient.Decision.ONCE));
        send("/api/session/active",null).status=503;
        assert api.activity(parent)==null;
        send("/api/session/active",null).status=403;
        rejected(()->api.activity(parent));
        send("/api/session/active",null).status=0;
        assert api.activity(parent)==null;
        send("/api/session/active",new JSONObject().put(CHILD,true));
        assert !api.activity(parent);
        send("/api/session/active",new JSONObject().put(ROOT,true));
        assert api.activity(parent);
        live();
        send(ASK,ask(CHILD)).during=()->signIn(api);
        rejected(approve);
        rejected(approve);
        rejected(()->api.childPermissions(parent,""));
        rejected(()->api.activity(parent));
        send(CHAT,chat(ROOT,null));
        EchoClient.Chat fresh=api.chat(ROOT);
        send("/api/session/active",null).status=401;
        rejected(()->api.activity(fresh));
        assert !api.paired() && writes==4 && script.isEmpty();
        archives(api);
        signIn(api);
        send(CHAT,chat(ROOT,null));
        EchoClient.Chat original=api.chat(ROOT);
        for(boolean busy:new boolean[]{true,false}){
            send("/api/model?location%5Bdirectory%5D=%2Fdemo",new JSONArray(model));
            send("/api/provider/ollama?location%5Bdirectory%5D=%2Fdemo",new JSONObject().put("id","ollama")
                    .put("settings",new JSONObject().put("baseURL","http://127.0.0.1:11439/v1")));
            send(CHAT,chat(ROOT,null));
            send("/api/session/active",busy?new JSONObject().put(ROOT,true):new JSONObject());
            if(busy){rejected(()->api.switchModel(original,models.get(0)));continue;}
            send(CHAT+"/model",null).status=204;
            send(CHAT,chat(ROOT,null).put("model",model));
            assert api.switchModel(original,models.get(0)).model.equals("qwen:35b");
        }
        assert writes==7 && script.isEmpty();
        System.out.println("Model selection, busy check, verified switch and retry diagnostics passed");
        System.out.println("Archive, restore, stale and busy protection passed");
        System.out.println("Child approval routing, scope, stale requests, account changes and activity fallback passed");
    }
}
