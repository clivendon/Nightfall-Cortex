package app.larpcode.echo;

import android.Manifest;
import android.app.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.os.*;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.io.IOException;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.Consumer;

/** Native phone companion. Only the PC runs tools and models. */
public final class MainActivity extends Activity {
    private static final int BG=0xff0a0a0a, SURFACE=0xff1e1e1e, INK=0xffeeeeee, SOFT=0xffaaaaaa,
        MINT=0xff7fd88f, ACCENT=0xff36f575, AMBER=0xffe5c07b;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Runnable refresh = this::refresh;
    private EchoClient api;
    private Voice voice;
    private QrScanner scanner;
    private EchoClient.Chat current;
    private EchoClient.Permission pending;
    private final ExecutorService approvals=Executors.newSingleThreadExecutor();
    private boolean checkingChildren;
    private long nextChildren;
    private String childCursor="";
    private LinearLayout root, feed;
    private ScrollView scroll;
    private final Set<String> expanded = new HashSet<>();
    private final Deque<String> pageStack = new ArrayDeque<>();
    private EchoClient.MessagePage latestPage;
    private boolean fetchingPage;
    private int pageRequest;
    private EditText input;
    private TextView status, detail;
    private Button review, send, listen, stop;
    private LinearLayout voiceLine;
    private TextView voiceHint;
    private final Runnable doneWait=()->voiceBar(null);
    private void voiceBar(String message){
        main.removeCallbacks(doneWait);
        if(voiceLine!=null) {
            voiceLine.setVisibility(message==null?View.GONE:View.VISIBLE);
            voiceHint.setText(message);
        }
    }
    private void finishedSpeaking() {
        if(current==null || !visible)return;
        if(detailOffer!=null) {
            offerUntil=SystemClock.elapsedRealtime()+6000;
            voiceBar("More detail? Tap Mic");
            main.postDelayed(doneWait,6000);
        }else voiceBar(null);
    }
    private boolean visible, updating, sending, reviewing, readNew, confirming;
    private int screen, idleChecks;
    private String lastRendered="", waitingFor, spokenSession;
    private long nextRefresh;
    private final ExecutorService side=Executors.newSingleThreadExecutor();
    private final Runnable pollPC=this::pollDesktop;
    private boolean following=true, polling, creating, archivedList, changingArchive;
    private Desktop pc;
    private TextView usage, stats, historySpeed;
    private final Runnable expireRates=()->{
        if(pc!=null && pc.generating){ pc=null; updateStats(); }
    };
    private AlertDialog panel;
    private History activityHistory;
    private long used=-1, capacity=-1;
    private String contextLine="";
    private String detailOffer, speakingFor;
    private long offerUntil;
    private boolean dictated, quiet;
    private void silence() {
        detailOffer=null; spokenSession=null; speakingFor=null; voice.stop();voiceBar(null);
    }
    private void speakOverview(String text) {
        if(!visible || current==null || reviewing)return;
        detailOffer=Brief.longReply(text)?text:null;
        offerUntil=SystemClock.elapsedRealtime()+55000;voiceBar("Speaking…");
        voice.speak(Brief.overview(text));
    }
    private void listenFollow(String transcript) {
        if(detailOffer!=null && SystemClock.elapsedRealtime()<offerUntil && input.length()==0) {
            int next=Brief.follow(transcript);
            if(next!=0){
                String answer=detailOffer; detailOffer=null;
                if(next>0){voiceBar("Speaking…");voice.speak(Brief.detail(answer));}
                else {voice.stop();state("Ready",MINT);}
                return;
            }
        }
        detailOffer=null; dictated=true;
        String prefix=input.getText().toString();
        input.setText(prefix+(prefix.isEmpty()?"":" ")+transcript);input.setSelection(input.length());
        state("Dictated  ·  review and send",MINT);
    }
    private void pcSoon(long delay) {
        main.removeCallbacks(pollPC);
        if(visible && api.paired() && !polling) main.postDelayed(pollPC,delay);
    }
    private void pollDesktop() {
        if(!visible || !api.paired() || polling)return;
        polling=true;
        final int token=screen;
        final EchoClient.Chat target=current;
        final boolean followAtStart=following;
        final long requested=SystemClock.elapsedRealtime();
        side.execute(()->{
            Desktop result=null;
            try { result=new Desktop(api.desktop()); } catch(IOException | IllegalArgumentException ignored) {}
            long found=-1;
            try{
                if(target!=null && (result==null || !target.id.equals(result.session) || result.limit<=0))
                    found=api.contextLimit(target);
            }catch(IOException ignored){}
            // Resolve the selected ID independently of the phone's last 50 recent chats.
            EchoClient.Chat match=null;
            if(followAtStart && result!=null)try {
                match=api.followTarget(result.session,target);
            } catch(IOException ignored) {}
            final EchoClient.Chat selected=match;
            final long contextMax=found;
            final Desktop received=result;
            main.post(()->{
                polling=false;
                if(!visible || !api.paired() || isDestroyed())return;
                if(token!=screen || target!=current){pcSoon(0);return;}
                main.removeCallbacks(expireRates);
                long remaining=5000-(SystemClock.elapsedRealtime()-requested);
                pc=received!=null && received.generating && remaining<=0?null:received;
                if(pc!=null && pc.generating)main.postDelayed(expireRates,remaining);
                voice.preferHeart=pc!=null && pc.heart && getPreferences(0).getBoolean("heart",true);
                if(contextMax>0)capacity=contextMax;
                updateStats(); followPC(selected);
                pcSoon(pc==null?(received==null?45000:1500):pc.generating?1500:panel!=null?2300:4200);
            });
        });
    }
    private void followPC(EchoClient.Chat selected) {
        if(!visible || !following || archivedList || changingArchive || fetchingPage || !pageStack.isEmpty() || pc==null || pc.session.isEmpty() || sending || creating || reviewing
            || spokenSession!=null || waitingFor!=null || pending!=null || panel!=null
            || (current!=null && (current.id.equals(pc.session) || input.length()>0 || input.hasFocus())))return;
        if(selected!=null && selected.id.equals(pc.session) && api.attached(selected))chat(selected);
    }
    private String liveSummary() {
        if(pc==null)return "Live speed unavailable";
        return pc.local+(pc.summary.isEmpty()?"":"\n"+pc.summary);
    }
    private void updateStats() {
        boolean selected=pc!=null && current!=null && current.id.equals(pc.session);
        long total=selected && pc.limit>0?pc.limit:capacity;
        long count=selected && pc.tokens>=0?pc.tokens:used;
        contextLine=total>0 && count>=0?Math.round(count*100.0/total)+"% context  ·  "+count+" / "+total:
            count>=0?count+" context tokens":"";
        if(current!=null && usage!=null){
            String context=total>0 && count>=0?Math.round(count*100.0/total)+"% ctx":count>=0?count+" tokens":"";
            String line=pc==null?context:liveSummary();
            if(pc!=null){
                if(!pc.generating && selected && pc.rate>0)
                    context+=(context.isEmpty()?"":"  ·  ")+String.format(Locale.US,"Last reply %.1f tok/s",pc.rate);
                if(!context.isEmpty())line+="\n"+context;
                if(!pc.swarm.isEmpty())line+="\n"+pc.swarm;
            }
            usage.setText(line);usage.setVisibility(line.isEmpty()?View.GONE:View.VISIBLE);
        }
        if(activityHistory!=null)activityHistory.stream(false);
        if(historySpeed!=null)historySpeed.setText(liveSummary());
        if(stats!=null) {
            String msg=pc==null?"Desktop metrics unavailable. Chat still works.":pc.details;
            if(selected && pc.rate>0)msg=String.format(Locale.US,"Last reply   %.1f tokens/s\n\n",pc.rate)+msg;
            if(current!=null)msg=current.destination()+"\n"+EchoClient.visible(current.directory)+"\n"+
                (contextLine.isEmpty()?"":contextLine+"\n")+"\n"+msg;
            if(pc!=null)msg="## "+pc.local+"\n\n"+msg;
            stats.setText(Markdown.render(msg));
        }
    }
    private void openPC() { openPC(false); }
    private void openPC(boolean showStats) {
        if(panel!=null)return;
        ScrollView pane=new ScrollView(this);stats=text("",14,INK,false);pad(stats,20,10);pane.addView(stats);
        LinearLayout content=line(false), tabs=line(true);
        pad(tabs,14,6);
        content.addView(tabs,-1,-2);
        content.addView(pane,new LinearLayout.LayoutParams(-1,0,1));
        panel=new AlertDialog.Builder(this).setTitle("PC activity").setView(content)
            .setNegativeButton("Close",null)
            .setPositiveButton("Follow PC",(d,w)->{
                if(current!=null && input.length()>0){hint("Finish your draft first.");return;}
                following=true;if(archivedList){home();return;}if(current!=null)input.clearFocus();
                if(pc==null || pc.session.isEmpty())hint("Open a chat in Nightfall Cortex on the PC.");
                main.post(()->{pcSoon(0);});
            }).create();
        protect(panel.getWindow());
        History history=new History(panel,pane,tabs);
        activityHistory=history;
        panel.setOnDismissListener(d->{activityHistory=null;panel=null;stats=null;historySpeed=null;});
        history.select(showStats?1:0);
        updateStats();panel.show();
        Window win=panel.getWindow();
        win.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);win.setBackgroundDrawable(bg(SURFACE,9));
        win.setLayout(Math.min(dp(395),Math.round(getResources().getDisplayMetrics().widthPixels*.94f)),WindowManager.LayoutParams.MATCH_PARENT);
        win.getDecorView().setTranslationX(dp(110));win.getDecorView().animate().translationX(0).setDuration(160).start();
        pcSoon(0);
    }
    /** Fetch history only on demand. A late response belongs to this particular panel. */
    private final class History {
        final AlertDialog owner;
        final ScrollView pane;
        final LinearLayout tabs;
        EchoClient.Stats snapshot;
        int selected;
        boolean loading;
        History(AlertDialog owner, ScrollView pane, LinearLayout tabs) {
            this.owner=owner; this.pane=pane; this.tabs=tabs;
        }
        TextView transcript;
        boolean pendingScroll;
        void stream(boolean force){
            if(selected!=3 || transcript==null)return;
            if(!force && !pendingScroll && pane.canScrollVertically(1))return;
            SpannableStringBuilder out=new SpannableStringBuilder();
            java.text.SimpleDateFormat stamp=new java.text.SimpleDateFormat("HH:mm:ss",Locale.getDefault());
            if(pc==null){
                if(transcript.length()>0)return;
                out.append("Connecting to PC…");
            }else if(pc.stream.isEmpty())out.append("Waiting for local worker output…");
            else for(Desktop.Event e:pc.stream){
                int color="interrupted".equals(e.phase)?AMBER:"5080".equals(e.gpu)?MINT:0xff8abff8;
                if(out.length()>0)out.append("\n\n");
                int start=out.length();
                out.append(stamp.format(new Date(e.at*1000L))).append("  ·  ").append(e.gpu)
                    .append("  ·  ").append(e.phase).append("\n").append(e.name);
                out.setSpan(new android.text.style.ForegroundColorSpan(color),start,out.length(),Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                if(!e.text.isEmpty())out.append("\n").append(e.text);
            }
            if(!force && TextUtils.equals(transcript.getText(),out))return;
            transcript.setText(out);
            pendingScroll=true;
            pane.post(()->{
                pendingScroll=false;
                if(panel==owner && selected==3)pane.scrollTo(0,transcript.getHeight());
            });
        }
        void select(int index) {
            selected=index;
            tabs.removeAllViews();
            String[] labels={"Live",index==0?"Stats":"Tasks","Chats","Stream"};
            for(int i=0;i<labels.length;i++){
                final int target=i;
                if(i>0)tabs.addView(gap(5));
                Button tab=button(labels[i],i==index?MINT:BG,()->select(target));
                tab.setSelected(i==index);
                tab.setTextSize(12);
                pad(tab,4,6);
                tabs.addView(tab,weight());
            }
            if(index==3){
                pane.removeAllViews();
                transcript=text("",13,INK,false);
                pad(transcript,14,12);
                pane.addView(transcript,-1,-2);
                stream(true);
                pcSoon(0);
            }else if(index==0){
                pane.removeAllViews();
                pane.addView(stats);
                pane.scrollTo(0,0);
            }else if(snapshot==null&&!loading)fetch();
            else render(false);
        }
        void fetch() {
            if(loading||panel!=owner||isDestroyed())return;
            loading=true;
            render(false);
            side.execute(()->{
                EchoClient.Stats result=null;
                try { result=api.stats(); } catch(IOException|IllegalArgumentException ignored) {}
                EchoClient.Stats received=result;
                main.post(()->{
                    if(isDestroyed()||panel!=owner)return;
                    loading=false;
                    if(received!=null)snapshot=received;
                    if(selected==1 || selected==2)render(received==null);
                });
            });
        }
        String number(double value) {
            return Double.isFinite(value)&&value>=0?String.format(Locale.US,"%.1f",value):"—";
        }
        void plot(LinearLayout container, String label, int color, SpeedSeries data,
                  double ceiling, boolean latency) {
            plot(container,label,color,data,ceiling,latency,null);
        }
        void plot(LinearLayout container, String label, int color, SpeedSeries data,
                  double ceiling, boolean latency, EchoClient.Worker worker) {
            if(data.count==0)return;
            String unit=latency?" s":" tok/s";
            container.addView(gap(8));
            String count=worker==null?data.count+" measured":worker.calls+" calls  ·  "+worker.tokens+" tokens";
            final double average=worker==null?data.mean:worker.avg;
            double peak=worker==null?data.peak:worker.peak;
            container.addView(text(label+"  ·  "+count,12,color,true));
            container.addView(text("Mean "+number(average)+"  ·  Peak "+number(peak)+unit,12,INK,false));
            View chart=new View(MainActivity.this){
                final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
                @Override protected void onDraw(Canvas canvas) {
                    float step=getWidth()/(float)data.samples.length;
                    float height=getHeight()-dp(6);
                    double scale=ceiling>0?ceiling:1;
                    paint.setColor(SURFACE);
                    canvas.drawRect(0,height+dp(3),getWidth(),height+dp(4),paint);
                    paint.setColor(color);
                    for(int i=0;i<data.samples.length;i++){
                        double value=data.samples[i];
                        if(!Double.isFinite(value)||value<0)continue;
                        float x=(i+.5f)*step;
                        float radius=Math.min(dp(6),step*.4f);
                        float size=Math.max(1,(float)(height*value/scale));
                        canvas.drawRect(x-radius,height+dp(3)-size,x+radius,height+dp(3),paint);
                    }
                    paint.setColor(INK);
                    paint.setAlpha(175);
                    float y=height+dp(3)-(float)(height*average/scale);
                    for(int x=0;x<getWidth();x+=dp(7))canvas.drawRect(x,y,x+dp(4),y+dp(1),paint);
                }
            };
            chart.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            container.addView(chart,-1,dp(46));
        }
        void workers(LinearLayout list) {
            LinearLayout box=line(false);
            pad(box,12,10);
            box.setBackground(bg(BG,8));
            box.addView(text("Local workers  ·  Last 30 minutes",14,INK,true));
            box.addView(text("Oldest → newest  ·  Dashed line = mean",12,SOFT,false));
            double shared=0;
            for(String key:new String[]{"5080","4060"}){
                EchoClient.Worker w=snapshot.workers.get(key);
                if(w!=null)shared=Math.max(shared,Math.max(w.bins.peak,w.avg));
            }
            for(String key:new String[]{"total","5080","4060"}){
                EchoClient.Worker w=snapshot.workers.get(key);
                if(w==null)continue;
                boolean total=key.equals("total");
                plot(box,total?"Combined":key,total?MINT:key.equals("5080")?0xff8abff8:ACCENT,
                    w.bins,total?Math.max(w.bins.peak,w.avg):shared,false,w);
            }
            if(box.getChildCount()==2)return;
            box.addView(text("Combined counts completed tokens per elapsed second. GPU charts share a scale and show generation speed.",12,SOFT,false));
            list.addView(box,-1,-2);
            list.addView(gap(10));
        }
        void trends(LinearLayout list, List<EchoClient.Stat> rows, boolean tasks) {
            List<EchoClient.Stat> sorted=new ArrayList<>(rows);
            Collections.sort(sorted,(a,b)->Long.compare(a.at,b.at));
            int n=sorted.size();
            double[] speed=new double[n], first=new double[n], second=new double[n];
            for(int i=0;i<n;i++){
                EchoClient.Stat row=sorted.get(i);
                speed[i]=row.rate;
                first[i]=tasks?row.gpu5080:row.generation;
                second[i]=tasks?row.gpu4060:row.ttft;
            }
            SpeedSeries total=new SpeedSeries(speed), a=new SpeedSeries(first), b=new SpeedSeries(second);
            if(total.count+a.count+b.count==0)return;
            LinearLayout box=line(false);
            pad(box,12,10);
            box.setBackground(bg(BG,8));
            box.addView(text("Oldest → newest  ·  Dashed line = mean",12,SOFT,false));
            plot(box,tasks?"Task speed":"Step speed",MINT,total,total.peak,false);
            double shared=Math.max(a.peak,b.peak);
            plot(box,tasks?"5080 drafts":"Generation",0xff8abff8,a,tasks?shared:a.peak,false);
            plot(box,tasks?"4060 drafts":"First token",ACCENT,b,tasks?shared:b.peak,!tasks);
            if(tasks && a.count>0 && b.count>0)
                box.addView(text("Both GPUs use the same scale.",12,SOFT,false));
            list.addView(gap(8));
            list.addView(box,-1,-2);
        }
        void render(boolean failed) {
            LinearLayout list=line(false);
            pad(list,14,8);
            pane.removeAllViews();pane.addView(list);pane.scrollTo(0,0);
            boolean tasks=selected==1;
            LinearLayout head=line(true);
            head.addView(text(tasks?"Swarm tasks":"Chat steps",16,INK,true),weight());
            Button refresh=button(loading?"Loading…":"Refresh",BG,this::fetch);
            refresh.setEnabled(!loading);
            head.addView(refresh);
            list.addView(head,-1,-2);
            historySpeed=text(liveSummary(),12,MINT,true);
            pad(historySpeed,0,6);
            list.addView(historySpeed,-1,-2);
            if(failed)list.addView(text(snapshot==null?
                "History unavailable. Check the connection and the PC's Stats extension.":
                "Refresh failed. Showing the last snapshot.",13,AMBER,false));
            if(snapshot==null)return;
            List<EchoClient.Stat> rows=tasks?snapshot.tasks:snapshot.chats;
            if(tasks && !snapshot.workers.isEmpty())workers(list);
            if(rows.isEmpty()){
                list.addView(text(tasks?"No recorded tasks yet.":"No recorded chat steps yet.",14,SOFT,false));
                return;
            }
            long tokens=0;double seconds=0;int ok=0;
            for(EchoClient.Stat row:rows){
                if(row.ok)ok++;
                if(row.seconds>0 && row.tokens>0 && Double.isFinite(row.rate)){
                    tokens+=row.tokens;seconds+=row.seconds;
                }
            }
            list.addView(text(ok+" / "+rows.size()+" successful   ·   "+
                number(seconds>0?tokens/seconds:Double.NaN)+" tok/s overall",14,MINT,true));
            trends(list,rows,tasks);
            list.addView(text(tasks?"Task speed includes loading and checks. Local averages include verification. GPU speeds show fresh drafts only.":
                "Each step is one model response, including calls to tools.",12,SOFT,false));
            java.text.SimpleDateFormat stamp=new java.text.SimpleDateFormat("MMM d, HH:mm",Locale.getDefault());
            for(EchoClient.Stat row:rows){
                list.addView(gap(10));
                LinearLayout card=line(false);pad(card,12,12);card.setBackground(bg(BG,8));
                card.addView(text((tasks?"#"+row.task+"  ":"")+row.title,14,INK,true));
                card.addView(text(stamp.format(new Date(row.at*1000L))+"  ·  "+row.stage+
                    (row.ok?"":"  ·  Incomplete"),12,row.ok?SOFT:AMBER,false));
                card.addView(gap(6));
                card.addView(text(number(row.rate)+" tok/s  ·  "+Desktop.duration(row.seconds)+"  ·  "+
                    row.tokens+" tokens",13,MINT,true));
                if(tasks){
                    card.addView(text("Local average  "+number(row.localRate)+" tok/s"+
                        (row.cloud?"  + cloud":""),13,INK,false));
                    card.addView(text("5080  "+number(row.gpu5080)+"   4060  "+number(row.gpu4060)+" tok/s",12,SOFT,false));
                    card.addView(text(row.passed+" checks passed  ·  "+Desktop.duration(row.checkSeconds),12,SOFT,false));
                }else{
                    card.addView(text("First token  "+Desktop.duration(row.ttft),12,SOFT,false));
                    card.addView(text("Generation  "+number(row.generation)+" tok/s",12,SOFT,false));
                }
                list.addView(card,-1,-2);
            }
        }
    }
    private boolean privateScreen() { return getPreferences(0).getBoolean("privateScreen",false); }
    private void protect(Window window) {
        if(privateScreen()) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        else window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
    }

    private void pickModel() {
        if(current==null || sending || creating || !visible)return;
        final EchoClient.Chat target=current;
        state("Loading models…",MINT);
        io.execute(()->{
            try {
                List<EchoClient.Choice> choices=api.choices(target);
                main.post(()->{
                    if(current!=target||!visible||sending)return;
                    if(choices.isEmpty()){hint("No enabled chat models found on the PC.");return;}
                    String[] labels=new String[choices.size()];
                    for(int i=0;i<labels.length;i++){
                        EchoClient.Choice choice=choices.get(i);
                        labels[i]=(choice.provider.equals(target.provider)&&choice.id.equals(target.model)?"✓ ":"")+choice.label();
                    }
                    AlertDialog picker=new AlertDialog.Builder(this).setTitle("Model for this chat")
                        .setNegativeButton("Cancel",null).setItems(labels,(d,index)->{
                            if(current!=target||!visible)return;
                            EchoClient.Choice next=choices.get(index);
                            if(next.provider.equals(target.provider)&&next.id.equals(target.model))return;
                            Runnable apply=()->{
                                if(current!=target||!visible)return;
                                final EchoClient.Chat[] result=new EchoClient.Chat[1];
                                commit(()->result[0]=api.switchModel(target,next),()->{
                                    current=result[0];detail.setText(current.destination());
                                    capacity=used=-1;pc=null;updateStats();pcSoon(0);
                                });
                            };
                            if(next.local){apply.run();return;}
                            AlertDialog confirm=new AlertDialog.Builder(this).setTitle("Change this chat on both devices?")
                                .setMessage(next.label()+" may send this chat history to an external service and incur charges on future turns.")
                                .setNegativeButton("Cancel",null).setPositiveButton("Switch model",(a,b)->apply.run()).create();
                            protect(confirm.getWindow());confirm.show();
                        }).create();
                    protect(picker.getWindow());picker.show();
                });
            }catch(IOException e){main.post(()->{if(current==target&&visible)hint(e.getMessage());});}
        });
    }

    private void newLocalChat() {
        if(current==null || !current.canTemplate() || sending || creating)return;
        if(input.length()>0){hint("Send or clear your draft first.");return;}
        final EchoClient.Chat template=current;
        final int token=screen;
        creating=true;state("Starting a local chat…",MINT);
        io.execute(()->{
            try {
                EchoClient.Chat opened=api.newChat(template);
                main.post(()->{
                    creating=false;
                    if(token==screen && visible && input.length()==0 && !sending){following=false;chat(opened);}
                });
            }catch(IOException e){main.post(()->{creating=false;if(token==screen)hint(e.getMessage());});}
        });
    }

    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }
    private void pad(View v,int x,int y) { v.setPadding(dp(x),dp(y),dp(x),dp(y)); }
    private GradientDrawable bg(int color,int radius) {
        GradientDrawable d=new GradientDrawable(); d.setColor(color); d.setCornerRadius(dp(radius)); return d;
    }
    private LinearLayout line(boolean horizontal) {
        LinearLayout l=new LinearLayout(this); l.setOrientation(horizontal?0:1);
        if(horizontal)l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }
    private LinearLayout.LayoutParams weight() { return new LinearLayout.LayoutParams(0,-2,1); }
    private TextView text(String s,int size,int color,boolean bold) {
        TextView t=new TextView(this);t.setText(s);t.setTextColor(color);t.setTextSize(size);
        t.setTypeface(Typeface.MONOSPACE,bold?Typeface.BOLD:Typeface.NORMAL);
        t.setLineSpacing(dp(2),1);return t;
    }
    private Button button(String s,int color,Runnable action) {
        Button b=new Button(this); b.setAllCaps(false); b.setText(s);
        b.setTextSize(14); b.setTypeface(Typeface.DEFAULT_BOLD); b.setMinWidth(0); b.setMinimumWidth(0);
        b.setTextColor(color==BG||color==SURFACE?INK:BG); b.setBackground(bg(color,5));
        b.setMinHeight(dp(48));pad(b,13,8); b.setOnClickListener(v->action.run());return b;
    }
    private View gap(int n) { View v=new Space(this);v.setMinimumHeight(dp(n));v.setMinimumWidth(dp(n));return v; }
    private void hint(String s) { if(visible) Toast.makeText(this,s,Toast.LENGTH_LONG).show(); }
    private void state(String s,int color) { status.setText(s);status.setTextColor(color); }
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        readNew=getPreferences(0).getBoolean("readNew",false);
        quiet=getPreferences(0).getBoolean("quiet",false);
        if(Build.VERSION.SDK_INT<31)getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(BG));
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        api=new EchoClient(getApplicationContext());
        voice=new Voice(this, api, transcript->{
            if(visible && current!=null && current.id.equals(spokenSession) && !reviewing && !sending) {
                spokenSession=null;
                voiceBar(null);listenFollow(transcript);
            }
        },message->{
            if(visible && current!=null) {
                if(message.startsWith("Listening") || message.startsWith("Transcribing") || message.startsWith("Speaking") || message.startsWith("Preparing")) voiceBar(message);
                else {voiceBar(null);spokenSession=null;state(message,SOFT);}
            }
        });
        voice.afterSpeech=this::finishedSpeaking;
        root=line(false);root.setBackgroundColor(BG);
        if(Build.VERSION.SDK_INT>=30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((v,insets)->{
                Insets i=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.ime()|WindowInsets.Type.displayCutout());
                v.setPadding(i.left,i.top,i.right,i.bottom);
                return insets;
            });
        }
        setContentView(root);
        if(api.paired()) home(); else pairing("");
    }
    @Override protected void onResume() {
        super.onResume(); visible=true; if(api.paired()){schedule(0);pcSoon(0);}
    }
    @Override protected void onPause() {
        Updates.pause(this);
        visible=false;main.removeCallbacks(expireRates);expireRates.run();main.removeCallbacks(refresh);main.removeCallbacks(pollPC);silence();
        if(scanner!=null){ scanner.close();scanner=null; }
        waitingFor=null;
        super.onPause();
    }
    @Override protected void onDestroy() {
        screen++;io.shutdownNow();side.shutdownNow();approvals.shutdownNow();main.removeCallbacksAndMessages(null);voice.close();super.onDestroy();
    }
    private void reset() {
        main.removeCallbacks(refresh);screen++;updating=false;sending=false;reviewing=false;
        waitingFor=null;dictated=false;silence();current=null;pending=null;lastRendered="";
        nextChildren=0;childCursor="";
        pageRequest++;expanded.clear();pageStack.clear();latestPage=null;fetchingPage=false;
        root.removeAllViews();nextRefresh=0;used=-1;capacity=-1;usage=null;
    }
    private void header() {
        LinearLayout bar=line(true);pad(bar,12,6);
        bar.addView(new TerminalLogo(this),new LinearLayout.LayoutParams(0,dp(28),1));bar.addView(gap(8),dp(8),1);
        if(api.paired()){
            if(current!=null)bar.addView(button("Chats",SURFACE,this::leaveChat));
            bar.addView(button("PC",BG,this::openPC));
            Button more=button("•••",BG,()->{});more.setContentDescription("Nightfall Cortex settings");more.setOnClickListener(this::menu);bar.addView(more);
        }
        root.addView(bar);
        status=text("",12,SOFT,false);pad(status,16,5);root.addView(status);
    }
    private void menu(View anchor) {
        PopupMenu menu=new PopupMenu(this,anchor);
        menu.getMenu().add("Stats").setOnMenuItemClickListener(i->{openPC(true);return true;});
        if(current!=null && pc!=null && pc.requests)menu.getMenu().add("Send to Swarm").setOnMenuItemClickListener(i->{queueDraft();return true;});
        menu.getMenu().add("Check for updates").setOnMenuItemClickListener(i->{Updates.check(this);return true;});
        if(current!=null)menu.getMenu().add("Switch model").setOnMenuItemClickListener(i->{pickModel();return true;});
        menu.getMenu().add(privateScreen()?"Allow screenshots":"Protect screenshots").setOnMenuItemClickListener(i->{
            getPreferences(0).edit().putBoolean("privateScreen",!privateScreen()).apply();
            protect(getWindow());return true;
        });
        if(current!=null && current.canTemplate())menu.getMenu().add("New local chat").setOnMenuItemClickListener(i->{newLocalChat();return true;});
        if(current!=null || !following)menu.getMenu().add(following?"Stay on this chat":"Follow PC chat").setOnMenuItemClickListener(i->{
            following=!following;
            if(following){if(archivedList)home();else {if(current!=null)input.clearFocus();pcSoon(0);}}
            return true;
        });
        menu.getMenu().add("Refresh").setOnMenuItemClickListener(i->{nextChildren=0;schedule(0);return true;});
        menu.getMenu().add(readNew?"Turn off spoken replies":"Read new replies aloud").setOnMenuItemClickListener(i->{
            readNew=!readNew;quiet=false;getPreferences(0).edit().putBoolean("readNew",readNew).putBoolean("quiet",false).apply();if(!readNew)silence();hint(readNew?"New replies will play while this chat is open.":"Spoken replies off.");return true;
        });
        menu.getMenu().add(quiet?"Speak replies to dictation":"Mute automatic speech").setOnMenuItemClickListener(i->{
            quiet=!quiet;if(quiet){silence();readNew=false;}
            getPreferences(0).edit().putBoolean("quiet",quiet).putBoolean("readNew",readNew).apply();return true;
        });
        if(pc!=null && pc.heart) menu.getMenu().add(voice.preferHeart?"Use Android voice":"Use Heart from PC").setOnMenuItemClickListener(i->{
            silence();
            voice.preferHeart=!voice.preferHeart;
            getPreferences(0).edit().putBoolean("heart",voice.preferHeart).apply();
            hint(voice.preferHeart?"Your PC makes the voice. Audio plays here.":"Using this phone’s offline voice.");
            return true;
        });
        menu.getMenu().add("Stop audio").setOnMenuItemClickListener(i->{silence();return true;});
        menu.getMenu().add("Connection").setOnMenuItemClickListener(i->{
            new AlertDialog.Builder(this).setTitle("Paired PC").setMessage(api.host()+
                "\n\nForgetting this PC removes the saved sign-in from this phone. Use the PC to revoke all sessions.")
                .setNegativeButton("Close",null).setPositiveButton("Forget PC",(d,w)->{
                    readNew=false;api.clear(); pairing("");
                }).show();return true;
        });
        try {
            String version=getPackageManager().getPackageInfo(getPackageName(),0).versionName;
            menu.getMenu().add("Nightfall Cortex v"+version+" · Experimental").setEnabled(false);
        } catch (PackageManager.NameNotFoundException ignored) {}
        menu.show();
    }
    private void pairing(String note) {
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        reset();main.removeCallbacks(pollPC);pc=null;voice.preferHeart=false;following=true;header();state(note.isEmpty()?"ANDROID   /   CONNECT":note,note.isEmpty()?SOFT:AMBER);
        LinearLayout body=line(false);pad(body,22,12);
        ScrollView pane=new ScrollView(this);pane.addView(body);root.addView(pane,-1,-1);
        body.addView(gap(20));
        body.addView(text("❯  echo connect",15,MINT,false));
        body.addView(gap(14));body.addView(text("Pair your PC",25,INK,true));body.addView(gap(12));
        body.addView(text("Pick up your chats, give Nightfall a task and review requests from your phone.",15,SOFT,false));
        body.addView(gap(26));
        LinearLayout help=line(false);help.setBackground(bg(SURFACE,15));pad(help,17,16);
        help.addView(text("01   On your PC",14,ACCENT,true));help.addView(gap(7));
        help.addView(text("Open Nightfall Cortex’s pairing QR. If you use Tailscale, open the private QR and keep Tailscale connected.",14,INK,false));
        help.addView(gap(16));help.addView(text("02   On this phone",14,ACCENT,true));help.addView(gap(7));
        help.addView(text("Scan here within five minutes. Each code works once.",14,INK,false));
        body.addView(help);body.addView(gap(22));body.addView(button("Scan pairing QR",MINT,()->permission(true)),-1,-2);
        body.addView(gap(8));body.addView(button("Enter pairing link",SURFACE,this::manual),-1,-2);
        body.addView(gap(16));body.addView(text("Only scan a code from your own PC. A paired phone can run tasks there.",12,SOFT,false));
    }
    private void manual() {
        EditText field=new EditText(this);field.setSingleLine(true);field.setHint("HTTPS pairing link");
        field.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        field.setImeOptions(android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        AlertDialog d=new AlertDialog.Builder(this).setTitle("Pair with a link").setView(field)
            .setNegativeButton("Cancel",null).setPositiveButton("Continue",(v,w)->verify(field.getText().toString())).create();
        d.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);d.show();
    }
    private void verify(String raw) {
        if(!visible||confirming||api.paired())return;
        try {
            String host=EchoClient.pairingUri(raw).getAuthority();
            new AlertDialog.Builder(this).setTitle("Connect to this PC?").setMessage(host+"\n\nOnly connect if this is your Nightfall Cortex server.")
                .setNegativeButton("Cancel",null).setPositiveButton("Pair",(d,w)->pair(raw)).show();
        }catch(IOException e){state("Use a fresh Nightfall Cortex HTTPS pairing QR.",AMBER);}
    }
    private void pair(String raw) {
        if(confirming || api.paired())return;
        confirming=true;state("Connecting securely…",MINT);
        io.execute(()->{
            try {
                api.pair(raw);main.post(()->{if(!isDestroyed()){confirming=false;home();}});
            }catch(IOException e){main.post(()->{confirming=false;state(e.getMessage(),AMBER);});}
        });
    }
    private void permission(boolean camera) {
        if(confirming||sending||reviewing)return;
        String permission=camera?Manifest.permission.CAMERA:Manifest.permission.RECORD_AUDIO;
        if(checkSelfPermission(permission)!=PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{permission},camera?11:12);return;
        }
        if(camera && !api.paired())scanner=new QrScanner(this,this::verify);
        if(!camera && current!=null){
            spokenSession=current.id;voiceBar("Listening…");voice.listen();
        }
    }
    @Override public void onRequestPermissionsResult(int code,String[] names,int[] grants) {
        super.onRequestPermissionsResult(code,names,grants);
        if(grants.length>0 && grants[0]==PackageManager.PERMISSION_GRANTED)
            main.post(()->{if(!isDestroyed())permission(code==11);});
        else hint(code==11?"You can still enter the pairing link.":"You can still type.");
    }
    private void home() { showList(false); }
    private void showList(boolean archived) {
        archivedList=archived;
        if(archived)following=false;
        reset(); header();protect(getWindow());state("Checking PC…",SOFT);
        LinearLayout tabs=line(true);pad(tabs,12,6);
        TextView label=text(archived?"Archived chats":"Recent chats",18,INK,true);
        tabs.addView(label,weight());
        tabs.addView(button(archived?"Recent":"Archived",SURFACE,()->showList(!archived)));
        root.addView(tabs);
        TextView scope=text("All projects · Synced with PC",12,SOFT,false);
        pad(scope,16,2);root.addView(scope);
        content();schedule(0);pcSoon(0);
    }
    private void content() {
        scroll=new ScrollView(this);scroll.setFillViewport(true);
        feed=line(false);pad(feed,14,8);scroll.addView(feed);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
    }
    private void sessions(List<EchoClient.Chat> items) {
        if(current!=null)return;
        state("● Connected   ·   "+items.size()+(items.size()==1?" chat":" chats"),MINT);
        StringBuilder key=new StringBuilder("list");
        for(EchoClient.Chat c:items)key.append(c.id).append(c.title).append(c.updated).append(c.destination()).append(c.directory);
        if(key.toString().equals(lastRendered))return;
        lastRendered=key.toString();feed.removeAllViews();
        if(items.isEmpty())feed.addView(text(archivedList?"No archived chats.":"Start a chat in Nightfall Cortex on the PC. It will appear here.",15,SOFT,false));
        for(EchoClient.Chat c:items) {
            LinearLayout row=line(false);pad(row,15,13);row.setBackground(bg(SURFACE,3));
            TextView title=text(c.title,16,INK,true);title.setMaxLines(2);title.setEllipsize(TextUtils.TruncateAt.END);
            row.addView(title);row.addView(gap(6));
            TextView sub=text(c.destination(),12,MINT,false);sub.setSingleLine(true);row.addView(sub);
            String dir=c.directory.substring(Math.max(c.directory.lastIndexOf('/'),c.directory.lastIndexOf('\\'))+1);
            TextView path=text(dir+"   ·   "+android.text.format.DateUtils.getRelativeTimeSpanString(c.updated),12,SOFT,false);
            path.setSingleLine(true);path.setEllipsize(TextUtils.TruncateAt.END);row.addView(path);
            LinearLayout card=line(true);card.setBackground(bg(SURFACE,4));
            if(!archivedList)row.setOnClickListener(v->{following=false;chat(c);});
            card.addView(row,weight());
            Button action=button(archivedList?"Restore":"Archive",SURFACE,()->archivePrompt(c));
            action.setTextColor(archivedList?MINT:ACCENT);
            action.setContentDescription((archivedList?"Restore ":"Archive ")+c.title);
            card.addView(action);
            feed.addView(card,-1,-2);feed.addView(gap(9));
        }
    }
    private void archivePrompt(EchoClient.Chat c) {
        if(changingArchive || current!=null || !api.attached(c) || c.archived!=archivedList)return;
        final int token=screen;
        final boolean archive=!archivedList;
        following=false;
        String action=archive?"Archive":"Restore";
        String explanation=archive?"Hide this chat on your phone and PC? You can restore it from Archived."
                                  :"Return this chat to Recent on your phone and PC?";
        new AlertDialog.Builder(this).setTitle(action+" chat?")
            .setMessage(EchoClient.visible(c.title)+"\n"+EchoClient.visible(c.directory)+"\n\n"+explanation)
            .setNegativeButton("Cancel",null)
            .setPositiveButton(action,(dialog,which)->{
                if(!visible || token!=screen || changingArchive || !api.attached(c))return;
                changingArchive=true;
                state(archive?"Archiving…":"Restoring…",SOFT);
                io.execute(()->{
                    String result=archive?"Chat archived on both devices.":"Chat restored on both devices.";
                    try {api.setArchived(c,archive);}
                    catch(IOException error){result="Could not confirm the change. "+error.getMessage();}
                    String notice=result;
                    main.post(()->{
                        changingArchive=false;
                        if(isDestroyed() || !api.attached(c))return;
                        hint(notice);
                        if(current==null && visible)schedule(0);
                    });
                });
            }).show();
    }
    private void leaveChat() {
        if(sending){hint("Finishing the last request…");return;}
        if(input.length()>0)new AlertDialog.Builder(this).setTitle("Discard this draft?")
            .setNegativeButton("Keep writing",null).setPositiveButton("Discard",(d,w)->{following=false;home();}).show();
        else {following=false;home();}
    }
    @Override public void onBackPressed() { if(current!=null)leaveChat();else if(archivedList)home();else super.onBackPressed(); }
    private void chat(EchoClient.Chat c) {
        reset();current=c;header();
        protect(getWindow());
        state("Loading conversation…",SOFT);
        TextView title=text(c.title,17,INK,true);pad(title,16,3);title.setMaxLines(2);title.setEllipsize(TextUtils.TruncateAt.END);root.addView(title);
        detail=text(c.destination(),12,ACCENT,false);detail.setMaxLines(2);detail.setOnClickListener(v->pickModel());pad(detail,16,2);root.addView(detail);
        usage=text("",11,MINT,false);usage.setMaxLines(5);usage.setEllipsize(android.text.TextUtils.TruncateAt.END);pad(usage,16,2);usage.setOnClickListener(v->openPC());root.addView(usage);
        updateStats();pcSoon(0);
        content();
        review=button("Review permission",AMBER,this::review);review.setVisibility(View.GONE);root.addView(review,-1,-2);
        voiceLine=line(true);pad(voiceLine,12,0);voiceLine.setBackgroundColor(SURFACE);
        voiceHint=text("",13,MINT,false);voiceLine.addView(voiceHint,weight());
        Button done=button("Done",SURFACE,()->{silence();state("Ready",MINT);});
        done.setTextColor(ACCENT);voiceLine.addView(done);
        root.addView(voiceLine,-1,-2);voiceBar(null);
        LinearLayout box=line(false);pad(box,10,6);box.setBackgroundColor(SURFACE);
        input=new EditText(this);input.setHint("Ask anything…");input.setTypeface(Typeface.MONOSPACE);input.setHintTextColor(SOFT);input.setTextColor(INK);input.setTextSize(16);
        input.setMaxLines(3);input.setGravity(Gravity.TOP);input.setBackgroundColor(SURFACE);pad(input,6,8);input.setSaveEnabled(false);
        box.addView(input);LinearLayout buttons=line(true);
        listen=button("Mic",BG,()->permission(false));listen.setContentDescription("Dictate a message");buttons.addView(listen);
        buttons.addView(gap(7),dp(7),1);stop=button("Stop",BG,this::interrupt);stop.setVisibility(View.GONE);buttons.addView(stop);
        buttons.addView(new Space(this),new LinearLayout.LayoutParams(0,1,1));send=button("Send  ↑",ACCENT,this::send);buttons.addView(send);
        box.addView(buttons);
        LinearLayout prompt=line(true);
        View edge=new View(this);edge.setBackgroundColor(ACCENT);prompt.addView(edge,dp(3),-1);
        prompt.addView(box,weight());root.addView(prompt,-1,-2);schedule(0);
    }
    private void schedule(long ms) {
        main.removeCallbacks(refresh);
        if(visible && api.paired() && !sending) main.postDelayed(refresh,ms);
    }
    private void refresh() {
        if(!visible||updating||sending||!api.paired())return;
        updating=true;
        final int token=screen;
        final EchoClient.Chat chat=current;
        final boolean archived=archivedList;
        io.execute(()->{
            try {
                if(chat==null) {
                    List<EchoClient.Chat> result=api.sessions(archived);
                    main.post(()->{
                        if(screen!=token)return;
                        updating=false;nextRefresh=0;
                        if(visible){sessions(result);if(current==null)schedule(8000);}
                    });
                } else {
                    List<EchoClient.Permission> p=api.permissions(chat);
                    Boolean active=api.activity(chat);
                    EchoClient.MessagePage fetched=null;
                    try { fetched=api.messagePage(chat.id,""); }
                    catch(IOException e) {
                        if(!api.paired())throw e;
                        // Keep independently verified Stop and Review available if history is too large.
                    }
                    final EchoClient.MessagePage page=fetched;
                    final List<EchoClient.Message> messages=page==null?null:page.messages;
                    main.post(()->{
                        if(screen!=token)return;
                        updating=false;nextRefresh=0;
                        if(!api.paired()){pairing("Please pair again.");return;}
                        if(visible&&!sending&&current==chat&&api.attached(chat)) {
                            if(messages!=null){latestPage=page;used=EchoClient.contextTokens(chat,messages);updateStats();}
                            render(messages,p,active);
                            checkChildren(chat,Boolean.TRUE.equals(active));
                            schedule(messages==null?10000:pending!=null?5000:!Boolean.FALSE.equals(active)||waitingFor!=null?2000:10000);
                        } else if(visible&&!sending) {
                            schedule(0);
                        }
                    });
                }
            } catch(IOException e) {
                main.post(()->{
                    if(screen!=token)return;
                    updating=false;
                    if(!api.paired()) { pairing(e.getMessage());return; }
                    state(e.getMessage(),AMBER);
                    if(current!=null){pending=null;review.setVisibility(View.GONE);stop.setVisibility(View.GONE);}
                    nextRefresh=nextRefresh==0?3000:Math.min(30000,nextRefresh*2);
                    schedule(nextRefresh);
                });
            }
        });
    }
    // Never queue child lookups ahead of the selected chat's Stop, messages or decisions.
    private void checkChildren(EchoClient.Chat chat,boolean busy) {
        long now=SystemClock.elapsedRealtime();
        if(checkingChildren || now<nextChildren || (pending!=null && !pending.child()))return;
        checkingChildren=true;
        nextChildren=now+(busy || pending!=null || !childCursor.isEmpty() ? 5000 : 15000);
        final int token=screen;
        final String cursor=childCursor;
        final EchoClient.Permission previous=pending;
        approvals.execute(()->{
            EchoClient.ChildPage result=null;
            try { result=api.childPermissions(chat,cursor); }catch(IOException ignored){}
            final EchoClient.ChildPage page=result;
            main.post(()->{
                checkingChildren=false;
                if(screen!=token || current!=chat || !visible || sending || pending!=previous)return;
                if(!api.paired()){pairing("Please pair again.");return;}
                if(!api.attached(chat))return;
                childCursor=page==null?"":page.next;
                pending=page==null||page.requests.isEmpty()?null:page.requests.get(0);
                review.setVisibility(pending==null?View.GONE:View.VISIBLE);
                if(pending!=null)state("Child session needs review",AMBER);
                else if(previous!=null)schedule(0);
            });
        });
    }

    private void render(List<EchoClient.Message> messages,List<EchoClient.Permission> p,Boolean busy) {
        if(!p.isEmpty())pending=p.get(0);
        else if(pending!=null && !pending.child())pending=null;
        review.setVisibility(pending==null?View.GONE:View.VISIBLE);
        stop.setVisibility(Boolean.TRUE.equals(busy)?View.VISIBLE:View.GONE);
        if(pending!=null)state(pending.child()?"Child session needs review":"Review needed   ·   "+p.size()+" pending",AMBER);
        else if(busy==null)state("Activity unavailable. Refresh to check.",AMBER);
        else if(busy)state("● Nightfall is working…",MINT);
        else if(spokenSession==null)state("● Connected   ·   ready",MINT);
        if(messages==null) {
            waitingFor=null;
            if(pending==null)state("History unavailable. Check the PC or refresh.",AMBER);
            return;
        }
        String lastUser="";
        for(EchoClient.Message m:messages){
            if(m.role.equals("user"))lastUser=m.id;
        }
        if(speakingFor!=null && !lastUser.isEmpty() && !speakingFor.equals(lastUser) && waitingFor==null) silence();
        if(waitingFor!=null && Boolean.FALSE.equals(busy) && pending==null) {
            EchoClient.Message last=messages.isEmpty()?null:messages.get(messages.size()-1);
            if(waitingFor.equals(lastUser) && last!=null && "assistant".equals(last.role)) {
                waitingFor=null;
                if(speakingFor!=null && speakingFor.equals(lastUser) && !reviewing && spokenSession==null) speakOverview(last.text);
            } else if(++idleChecks>=3) waitingFor=null;
        }
        if(pageStack.isEmpty()) displayPage(latestPage,false);
    }

    // Keep a single historical page plus the live tail. Polling, Stop and approvals stay live.
    private void latest() {
        pageRequest++;fetchingPage=false;pageStack.clear();
        if (latestPage!=null) displayPage(latestPage,true);
    }
    private void turnPage(String cursor, boolean back) {
        if(fetchingPage || current==null || !visible)return;
        if(cursor.isEmpty()){latest();return;}
        fetchingPage=true;
        final int request=++pageRequest;
        final EchoClient.Chat chat=current;
        hint("Loading history…");
        side.execute(()->{
            EchoClient.MessagePage result=null;
            try {result=api.messagePage(chat.id,cursor);}catch(IOException ignored){}
            final EchoClient.MessagePage page=result;
            main.post(()->{
                if(request!=pageRequest)return;
                fetchingPage=false;
                if(!visible || current!=chat || !api.attached(chat))return;
                if(page==null){hint("Could not load this page. Tap again to retry.");return;}
                if(back)pageStack.pop();else pageStack.push(cursor);
                displayPage(page,true);
            });
        });
    }
    private LinearLayout navigation(EchoClient.MessagePage page) {
        LinearLayout bar=line(true);
        if(!page.next.isEmpty() && !pageStack.contains(page.next))
            bar.addView(button("↑ Older",SURFACE,()->turnPage(page.next,false)),weight());
        if(!pageStack.isEmpty()){
            Iterator<String> pages=pageStack.iterator();
            pages.next();
            if(pages.hasNext()){
                String cursor=pages.next();
                bar.addView(button("Newer",SURFACE,()->turnPage(cursor,true)),weight());
            }
            bar.addView(button("Latest ↓",MINT,this::latest),weight());
        }
        return bar;
    }
    private View activityRow(EchoClient.Message m) {
        boolean thought="thought".equals(m.role);
        String key=m.id+"/"+m.role;
        int tint=thought?0xffc5a5fa:m.text.contains(" · failed")?0xffff8787:
                m.text.contains(" · running")?AMBER:0xff91caff;
        LinearLayout section=line(false);
        TextView header=text("",14,tint,true);
        header.setMinHeight(dp(48));header.setGravity(Gravity.CENTER_VERTICAL);pad(header,12,5);
        LinearLayout content=line(false);
        content.setBackground(bg(0xff14151a,5));pad(content,14,9);
        String title=thought?"Thoughts":m.text.split("\n",2)[0];
        if(!thought && m.text.contains("\n")) title+="  …";
        String label=title;
        header.setMaxLines(2);header.setEllipsize(TextUtils.TruncateAt.END);
        Runnable render=()->{
            boolean open=expanded.contains(key);
            header.setText((open?"−  ":"+  ")+label);
            header.setContentDescription((open?"Collapse ":"Expand ")+label);
            content.setVisibility(open?View.VISIBLE:View.GONE);
            if(!open || content.getChildCount()>0)return;
            if(thought){
                TextView body=text("",14,0xffcec3df,false);
                body.setText(Markdown.render(m.text));body.setTextIsSelectable(true);
                content.addView(body);
            } else for(String part:m.text.split("\n")){
                int color=part.contains(" · failed")?0xffff8787:part.contains(" · done")?MINT:
                        part.contains(" · running")?AMBER:INK;
                TextView detail=text(part,13,color,false);
                detail.setTextIsSelectable(true);pad(detail,0,3);content.addView(detail);
            }
        };
        header.setOnClickListener(v->{if(!expanded.add(key))expanded.remove(key);render.run();});
        render.run();section.addView(header,-1,-2);section.addView(content,-1,-2);
        return section;
    }
    private void displayPage(EchoClient.MessagePage page,boolean jump) {
        List<EchoClient.Message> messages=page.messages;
        StringBuilder key=new StringBuilder("chat").append(page.next);
        for(EchoClient.Message m:messages)key.append(m.id).append(m.role).append(m.text.length()).append(m.text);
        if(!jump && lastRendered.equals(key.toString()))return;
        boolean follow=lastRendered.isEmpty() || feed.getHeight()-scroll.getHeight()-scroll.getScrollY()<dp(100);
        lastRendered=key.toString();feed.removeAllViews();
        if(!page.next.isEmpty() || !pageStack.isEmpty())feed.addView(navigation(page),-1,-2);
        if(!pageStack.isEmpty())feed.addView(text("History · page "+(pageStack.size()+1)+" · sends go to the live chat",12,ACCENT,false));
        if(messages.isEmpty())feed.addView(text(pageStack.isEmpty() && page.next.isEmpty() ?
                "Send a task to start this conversation." : "No displayable messages on this page.",15,SOFT,false));
        for(EchoClient.Message m:messages) {
            boolean user="user".equals(m.role);
            if("thought".equals(m.role)||"tool".equals(m.role)){
                feed.addView(activityRow(m),-1,-2);continue;
            }
            if(!user && !"assistant".equals(m.role)){
                TextView step=text("· "+m.text,13,m.text.contains("failed")?0xffff8787:SOFT,false);
                pad(step,12,6);feed.addView(step);continue;
            }
            LinearLayout block=line(false);pad(block,12,10);
            if(user)block.setBackground(bg(SURFACE,3));
            TextView label=text(user?"❯ YOU":"◆ NIGHTFALL",12,user?ACCENT:MINT,true);
            block.addView(label);if(!user&&!m.metrics.isEmpty())block.addView(text(m.metrics,11,SOFT,false));block.addView(gap(6));
            TextView body=text(m.text,15,INK,false);
            if(!user){
                body.setTypeface(Typeface.MONOSPACE);
                body.setTextSize(16);
                body.setLineSpacing(dp(3),1);
                body.setText(Markdown.render(m.text));
            }
            body.setTextIsSelectable(true);block.addView(body);
            if(!user){
                Button read=button("Quick overview",BG,()->speakOverview(m.text));
                read.setTextSize(12);read.setTextColor(SOFT);pad(read,1,3);
                LinearLayout actions=line(true);actions.addView(read,-2,-2);
                if(Brief.longReply(m.text)){
                    Button more=button("More detail",BG,()->{detailOffer=null;voiceBar("Speaking…");voice.speak(Brief.detail(m.text));});
                    more.setTextSize(12);more.setTextColor(ACCENT);actions.addView(more,-2,-2);
                }
                block.addView(actions,-1,-2);
            }
            feed.addView(block);feed.addView(gap(10));
        }
        if(!pageStack.isEmpty())feed.addView(navigation(page),-1,-2);
        final ScrollView pane=scroll;
        final LinearLayout list=feed;
        if(follow || jump)pane.post(()->pane.scrollTo(0,list.getHeight()));
    }
    private interface Action {void run() throws IOException;}
    private void commit(Action action, Runnable success) {
        if(sending || creating || current==null || !visible)return;
        final int token=screen;
        sending=true;spokenSession=null;detailOffer=null;voice.stop();voiceBar(null);main.removeCallbacks(refresh);
        input.setEnabled(false);listen.setEnabled(false);send.setEnabled(false);
        review.setEnabled(false);stop.setEnabled(false);state("Sending…",MINT);
        io.execute(()->{
            IOException failure=null;
            try{ action.run(); }catch(IOException e){failure=e;}
            final IOException error=failure;
            final String problem=error==null?null:error.getMessage();
            main.post(()->{
                if(screen!=token)return;
                sending=false;input.setEnabled(true);listen.setEnabled(true);send.setEnabled(true);
                review.setEnabled(true);stop.setEnabled(true);
                if(!api.paired()){pairing(problem==null?"Please pair again.":problem);return;}
                if(problem==null){success.run();state("Sent to PC",MINT);}
                else if(error instanceof EchoClient.TargetChanged && visible) {
                    EchoClient.Chat next=((EchoClient.TargetChanged)error).latest;
                    state(problem,AMBER);
                    new AlertDialog.Builder(this).setTitle("Chat destination changed")
                        .setMessage("Your draft was not sent.\n\n"+next.destination()+"\n"+EchoClient.visible(next.directory)+
                                    "\n\nReview the new destination, then tap Send again.")
                        .setNegativeButton("Cancel",null).setPositiveButton("Use this destination",(d,w)->{
                            if(screen==token) {
                                current=next;detail.setText(next.destination());
                                pending=null;nextChildren=0;childCursor="";
                                review.setVisibility(View.GONE);schedule(0);
                            }
                        }).show();
                } else{state(problem,AMBER);hint(problem);}
                schedule(problem==null?200:3500);
            });
        });
    }
    // Reuse the request ID after an uncertain reply. Never send the same draft to chat automatically.
    private String queueId, queueText;
    private void queueDraft() {
        if(current==null || sending || creating || !visible)return;
        final String draft=input.getText().toString().trim();
        if(draft.isEmpty()){hint("Type or dictate a Nightfall Cortex improvement first.");return;}
        if(draft.codePointCount(0,draft.length())>1500){hint("Keep project requests under 1,501 characters.");return;}
        final int token=screen;
        new AlertDialog.Builder(this).setTitle("Send to Swarm?")
            .setMessage("Queue this draft for the Nightfall Cortex project on your PC. The project team, including Codex when active, can read it. Leave out secrets. Your other chat messages stay separate.")
            .setNegativeButton("Cancel",null).setPositiveButton("Queue",(d,w)->{
                if(screen!=token || current==null || !draft.equals(input.getText().toString().trim()))return;
                if(!draft.equals(queueText)){queueId=UUID.randomUUID().toString();queueText=draft;}
                final String id=queueId;
                commit(()->api.queueRequest(draft,id),()->{
                    if(draft.equals(input.getText().toString().trim())){
                        input.setText("");input.clearFocus();dictated=false;
                    }
                    queueId=queueText=null;
                    hint("Queued for Swarm review on your PC.");
                });
            }).show();
    }
    private void send() {
        final String s=input.getText().toString().trim();
        if(s.isEmpty()){hint("Type a task or tap Mic.");return;}
        if(pending!=null){review();return;}
        final EchoClient.Chat shown=current;
        final boolean shouldSpeak=!quiet && (readNew || dictated);
        final String messageID="msg_"+UUID.randomUUID();
        commit(()->api.send(shown,s,messageID),()->{
            latest();
            input.setText("");input.clearFocus();dictated=false;
            ((android.view.inputmethod.InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(input.getWindowToken(),0);
            waitingFor=visible?messageID:null;speakingFor=shouldSpeak&&visible?messageID:null;idleChecks=0;
            scroll.scrollTo(0,feed.getHeight());
        });
    }
    private void interrupt() {
        final String id=current.id;
        new AlertDialog.Builder(this).setTitle("Stop this task on the PC?").setMessage(current.title)
            .setNegativeButton("Keep running",null).setPositiveButton("Stop task",(d,w)->{
                if(current!=null && current.id.equals(id)) commit(()->api.interrupt(id),()->waitingFor=null);
            }).show();
    }
    private void review() {
        if(reviewing||pending==null||sending)return;
        silence();reviewing=true;
        final String sid=current.id;
        final EchoClient.Permission snapshot=pending;
        ScrollView details=new ScrollView(this);TextView t=text(snapshot.detail,14,INK,false);pad(t,20,12);details.addView(t);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Permission on your PC")
            .setView(details).setNeutralButton("Later",null)
            .setNegativeButton("Reject",(d,w)->decide(sid,snapshot,EchoClient.Decision.REJECT))
            .setPositiveButton("Allow once",(d,w)->decide(sid,snapshot,EchoClient.Decision.ONCE)).create();
        if(snapshot.savedRule!=null){
            LinearLayout box=line(false);
            details.removeView(t);
            box.addView(t);
            box.addView(button("Always allow…",AMBER,()->{
                dialog.setOnDismissListener(null);
                dialog.dismiss();
                confirmRule(sid,snapshot);
            }));
            details.addView(box);
        }
        showReview(dialog);
    }
    private void confirmRule(String sid,EchoClient.Permission snapshot) {
        AlertDialog confirm=new AlertDialog.Builder(this).setTitle("Always allow in this project?")
            .setMessage("Action and saved patterns\n"+snapshot.savedRule+
                "\n\n* can match many resources. Matching pending and future requests can proceed without asking, even in other chats in this project.")
            .setNegativeButton("Cancel",null)
            .setPositiveButton("Always allow",(d,w)->decide(sid,snapshot,EchoClient.Decision.ALWAYS)).create();
        showReview(confirm);
    }
    private void showReview(AlertDialog dialog) {
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.setOnDismissListener(d->reviewing=false);dialog.show();
    }
    private void decide(String id,EchoClient.Permission request,EchoClient.Decision allow) {
        if(current==null||!current.id.equals(id)||!request.matches(pending)){
            hint("The request changed. Refresh and check again.");return;
        }
        final EchoClient.Chat chat=current;
        commit(()->api.decide(chat,request,allow),()->{pending=null;nextChildren=0;review.setVisibility(View.GONE);});
    }
}
