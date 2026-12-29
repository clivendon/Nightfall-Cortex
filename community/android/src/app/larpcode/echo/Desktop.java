package app.larpcode.echo;

import org.json.*;
import java.util.Locale;
import java.util.function.Function;

/** Optional read-only terminal summary. A missing extension must never disable normal chat. */
final class Desktop {
    final String session;
    final boolean live, heart, requests;
    final long tokens,limit;
    final double rate;
    final String summary,details,swarm,local;
    final boolean generating;

    static String duration(double seconds) {
        if (!Double.isFinite(seconds) || seconds < 0) return "—";
        if (seconds > 0 && seconds < 0.001) return "<1 ms";
        if (seconds < 1) return Math.round(seconds * 1000) + " ms";
        return String.format(Locale.US, "%.1f s", seconds);
    }

    /** Only current, distinct local workers contribute. Never add past or chat rates. */
    static final class LocalRates {
        private final java.util.Set<String> seen=new java.util.HashSet<>();
        private final java.util.Set<String> measuredSet=new java.util.HashSet<>();
        private int active, measured;
        private double total;
        void add(String gpu,String state,double speed) {
            if(!gpu.matches("[0-9]{3,5}") || !"reviewing".equals(state))return;
            if(seen.add(gpu)){active++;}
            if(speed>0 && speed<1000000 && measuredSet.add(gpu)){measured++;total+=speed;}
        }
        String line(String last){
            if(active==0)return "Local total · idle"+(last.isEmpty()?"":"  ·  Last "+last);
            if(measured==0)return "Local · "+active+(active==1?" worker":" workers")+" · waiting for tokens";
            return String.format(Locale.US,"Local total ≈ %.1f tok/s",total)
                +(measured<active?"  ·  "+measured+"/"+active+" reporting":"");
        }
    }
    private static int integer(Object raw,int max) {
        if(!(raw instanceof Number))return -1;
        double value=((Number)raw).doubleValue();
        return value>=0 && value<=max && value==Math.floor(value)?(int)value:-1;
    }
    /** The bridge may omit individual sensors. Zero is a valid reading. */
    static final class Readings {
        final int load, temp, used, total;
        Readings(Object load,Object temp,Object used,Object total) {
            this.load=integer(load,100);
            this.temp=integer(temp,125);
            this.total=integer(total,Integer.MAX_VALUE);
            this.used=this.total>0?integer(used,this.total):-1;
        }
        String summary(String gpu,String state,String rate) {
            String line=gpu;
            if(load>=0)line+=" "+load+"%";
            if(temp>=0)line+=" "+temp+"°C";
            if(used>=0)line+=String.format(Locale.US,"  %.1f GiB",used/1024.);
            if(!rate.isEmpty())line+="  "+rate;
            else if(load<0 && !state.isEmpty())line+="  "+state;
            return line;
        }
        String workerLine(String gpu,String state,String rate,String task) {
            String sensors=summary(gpu,state,rate);
            if(!"reviewing".equals(state) || task.isEmpty())return sensors;
            String name=task.replaceAll("\\s+"," ").trim();
            if(name.isEmpty())return sensors;
            if(name.codePointCount(0,name.length())>22)
                name=name.substring(0,name.offsetByCodePoints(0,21))+"…";
            return sensors+"  ·  "+name;
        }
        String details() {
            String line=load>=0?load+"% load":"";
            if(temp>=0)line+=(line.isEmpty()?"":"  ·  ")+temp+"°C";
            if(!line.isEmpty())line+="\n";
            if(used>=0)line+=String.format(Locale.US,"%.1f / %.1f GiB VRAM\n",used/1024.,total/1024.);
            return line;
        }
    }

    static final class Event {
        final String gpu,name,phase,text;
        final long at;
        Event(JSONObject item){
            gpu=label(item,"gpu");
            name=label(item,"name");
            phase=label(item,"phase");
            at=item.optLong("at");
            String body=item.optString("text","");
            text=body.length()<=3000 && body.codePointCount(0,body.length())<=1500
                ?EchoClient.visible(body):"";
        }
    }
    final java.util.List<Event> stream=new java.util.ArrayList<>();
    static java.util.List<Event> events(JSONArray items) {
        java.util.List<Event> result=new java.util.ArrayList<>();
        for(int i=items==null?-1:Math.min(12,items.length())-1;i>=0;i--){
            if(!(items.opt(i) instanceof JSONObject))continue;
            Event e=new Event(items.optJSONObject(i));
            if(e.gpu.matches("[0-9]{3,5}") && e.phase.matches("writing|finished|interrupted")
                && !e.name.isEmpty() && e.at>0 && e.at<=253402300799L)result.add(e);
        }
        return result;
    }

    Desktop(JSONObject raw) {
        if(raw == null || raw.optInt("version") != 1) throw new IllegalArgumentException();
        stream.addAll(events(raw.optJSONArray("stream")));
        heart="heart".equals(raw.optString("speech"));
        requests=Boolean.TRUE.equals(raw.opt("requests"));
        JSONObject selected=raw.optJSONObject("selected");
        String id=selected==null?"":selected.optString("id");
        session=id.matches("ses_[a-zA-Z0-9_-]{5,140}")?id:"";
        live=selected!=null && selected.optBoolean("live");
        rate=selected==null?-1:selected.optDouble("tps",-1);
        tokens=selected==null?-1:selected.optLong("tokens",-1);
        limit=selected==null?-1:selected.optLong("context",-1);
        StringBuilder brief=new StringBuilder(), body=new StringBuilder();
        JSONObject team=raw.optJSONObject("team");
        swarm=team==null?"":describeTeam(team,body);
        LocalRates rates=new LocalRates();
        String last="";
        JSONArray cards=raw.optJSONArray("cards"),recent=raw.optJSONArray("recent");
        for(int n=0;cards!=null && n<Math.min(4,cards.length());n++) {
            JSONObject row=cards.optJSONObject(n); if(row==null)continue;
            String gpu=label(row,"gpu"), model=label(row,"model"), task=label(row,"task");
            String state=label(row,"state");
            rates.add(gpu,state,row.optDouble("tps",-1));
            String rate="reviewing".equals(state)?rate(row):"";
            if(gpu.isEmpty())continue;
            Readings readings=new Readings(row.opt("load"),row.opt("temp"),row.opt("used"),row.opt("total"));
            if(brief.length()>0)brief.append("\n");
            brief.append(readings.workerLine(gpu,state,rate,task));
            body.append("## GPU ").append(gpu).append("   ").append(state).append("\n");
            body.append(readings.details());
            if(!model.isEmpty())body.append(model).append("\n");
            if(!task.isEmpty() || !rate.isEmpty())body.append((task+"  "+rate).trim()).append("\n");
            body.append("\n");
        }
        summary=brief.toString();
        if(recent!=null && recent.length()>0)body.append("## Recent work\n");
        for(int n=0;recent!=null && n<Math.min(5,recent.length());n++) {
            JSONObject item=recent.optJSONObject(n);if(item==null)continue;
            if(last.isEmpty() && item.optBoolean("ok") && !rate(item).isEmpty() && label(item,"gpu").matches("[0-9]{3,5}"))
                last=label(item,"gpu")+" "+rate(item);
            body.append("\n").append(label(item,"gpu")).append("  ").append(label(item,"task")).append("\n");
            Object ok=item.opt("ok");
            body.append(Boolean.TRUE.equals(ok)?"Completed":Boolean.FALSE.equals(ok)?"Stopped":"Status unknown");
            int seconds=integer(item.opt("seconds"),604800);
            if(seconds>=0)body.append("   ").append(seconds).append("s");
            int generated=integer(item.opt("tokens"),Integer.MAX_VALUE);
            if(generated>0)body.append("   ").append(generated).append(" tokens");
            if(!rate(item).isEmpty())body.append("   ").append(rate(item));
            body.append("\n");
            String outcome=label(item,"outcome");if(!outcome.isEmpty())body.append(outcome).append("\n");
        }
        generating=rates.active>0;
        local=rates.line(last);
        details=body.toString().trim();
    }
    static String swarmProgress(int processed,Function<String,Object> focus,String state,String speed,StringBuilder body) {
        if(processed==80 && focus!=null) {
            int total=integer(focus.apply("total"),10000);
            int reviewed=integer(focus.apply("reviewed"),total), applied=integer(focus.apply("applied"),total);
            int held=integer(focus.apply("held"),total), retry=integer(focus.apply("retry"),total);
            int blocked=integer(focus.apply("blocked"),total), pending=integer(focus.apply("pending"),total);
            int completed=reviewed+applied+held;
            if(total>0 && reviewed>=0 && applied>=0 && held>=0 && retry>=0 && blocked>=0 && pending>=0
                    && completed+retry+blocked+pending==total) {
                String progress="Follow-up "+completed+"/"+total;
                body.append("## Nightfall Swarm  ·  Primary 80/80\n").append(progress)
                    .append("\nReviewed ").append(reviewed).append(" · Applied ").append(applied).append(" · Held ").append(held)
                    .append("\nPending ").append(pending).append(" · Retries ").append(retry).append(" · Blocked ").append(blocked).append("\n");
                return "Swarm · "+progress+" · "+state;
            }
        }
        String progress=processed+"/80";
        body.append("## Nightfall Swarm  ·  ").append(progress).append("\n");
        return "Swarm "+progress+"  ·  "+state+(speed.isEmpty()?"":"  ·  Last "+speed);
    }
    static final class Run {
        final String speed,average,mode;
        Run(boolean localOnly,boolean cloud,int metered,double avg) {
            int stages=localOnly?3:4;
            mode=localOnly?"Local only":"Cloud  "+(cloud?"done":"incomplete");
            boolean partial=metered<stages;
            speed=metered>0 && metered<=stages && avg>0 && avg<1000000?
                    String.format(Locale.US,"%.1f tok/s",avg)+(partial?" partial":""):"";
            average=speed.isEmpty()?"":(partial?"Measured average  ":"Total average  ")+speed
                    +"  ("+metered+"/"+stages+" stages)\n";
        }
    }
    private static String describeTeam(JSONObject team,StringBuilder body) {
        int processed=team.optInt("processed",-1), metered=team.optInt("metered",-1);
        long time=team.optLong("timestamp",0);
        double avg=team.optDouble("average",-1);
        String state=label(team,"state"), latest=label(team,"latest"), current=label(team,"current");
        if(processed<0 || processed>80 || time<=0 || time>System.currentTimeMillis()/1000+60 ||
                !state.matches("[a-z -]{1,30}") || latest.isEmpty() || latest.contains("\n"))return "";
        Run run=new Run(Boolean.TRUE.equals(team.opt("localOnly")),team.optBoolean("cloud"),metered,avg);
        JSONObject focus=team.optJSONObject("focus");
        String chat=swarmProgress(processed,focus==null?null:focus::opt,state,run.speed,body);
        body.append(state);
        if(!current.isEmpty() && !current.contains("\n") && !"queue drained".equals(state))
            body.append("  ·  ").append(current);
        body.append("\nLast run  ·  ").append(latest).append("  ·  ")
            .append(new java.text.SimpleDateFormat("MMM d, HH:mm",Locale.getDefault()).format(new java.util.Date(time*1000))).append("\n");
        body.append(run.average);
        int passed=team.optInt("passed",-1);
        if(passed>=0)body.append(passed).append(" checks passed").append(team.optBoolean("checks")?"":"  ·  incomplete").append("\n");
        body.append(run.mode)
            .append("    Cross-check  ").append(team.optBoolean("verify")?"done":"incomplete").append("\n\n");
        return chat;
    }
    private static String label(JSONObject row,String key) {
        String value=row.optString(key,"");
        return value.length()<=120?EchoClient.visible(value):"";
    }
    private static String rate(JSONObject row) {
        double rate=row.optDouble("tps",-1);
        return rate>0&&rate<1000000?String.format(Locale.US,"%.1f tok/s",rate):"";
    }
}
