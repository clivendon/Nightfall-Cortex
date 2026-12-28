package app.larpcode.echo;

import org.json.*;
import java.util.Locale;

/** Optional read-only terminal summary. A missing extension must never disable normal chat. */
final class Desktop {
    final String session;
    final boolean live, heart;
    final long tokens,limit;
    final double rate;
    final String summary,details,swarm,local;
    final boolean generating;

    /** Only current, distinct local workers contribute. Never add past or chat rates. */
    static final class LocalRates {
        private final java.util.Set<String> seen=new java.util.HashSet<>();
        private int active, measured;
        private double total;
        void add(String gpu,String state,double speed) {
            if(!gpu.matches("[0-9]{3,5}") || !"reviewing".equals(state) || !seen.add(gpu))return;
            active++;
            if(speed>0 && speed<1000000){measured++;total+=speed;}
        }
        String line(String last){
            if(active==0)return "Local total · idle"+(last.isEmpty()?"":"  ·  Last "+last);
            if(measured==0)return "Local total · waiting for tokens";
            return String.format(Locale.US,"Local total ≈ %.1f tok/s",total)
                +(measured<active?"  ·  "+measured+"/"+active+" reporting":"");
        }
    }
    Desktop(JSONObject raw) {
        if(raw == null || raw.optInt("version") != 1) throw new IllegalArgumentException();
        heart="heart".equals(raw.optString("speech"));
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
            if(brief.length()>0)brief.append("    ");
            int load=row.optInt("load",-1);
            brief.append(gpu).append(" ").append(!rate.isEmpty()?rate:load<0?state:load+"%");
            body.append("## GPU ").append(gpu).append("   ").append(state).append("\n");
            if(!model.isEmpty())body.append(model).append("\n");
            if(!task.isEmpty())body.append(task).append("  ").append(rate).append("\n");
            int used=row.optInt("used",-1), total=row.optInt("total",-1);
            if(used>=0 && total>0)body.append(String.format(Locale.US,"%.1f / %.1f GiB VRAM\n",used/1024.,total/1024.));
            body.append("\n");
        }
        summary=brief.toString();
        if(recent!=null && recent.length()>0)body.append("## Recent work\n");
        for(int n=0;recent!=null && n<Math.min(5,recent.length());n++) {
            JSONObject item=recent.optJSONObject(n);if(item==null)continue;
            if(last.isEmpty() && item.optBoolean("ok") && !rate(item).isEmpty() && label(item,"gpu").matches("[0-9]{3,5}"))
                last=label(item,"gpu")+" "+rate(item);
            body.append("\n").append(label(item,"gpu")).append("  ").append(label(item,"task")).append("\n");
            body.append(item.optBoolean("ok")?"Done":"Stopped").append("   ").append(item.optInt("seconds")).append("s   ").append(rate(item)).append("\n");
            String outcome=label(item,"outcome");if(!outcome.isEmpty())body.append(outcome).append("\n");
        }
        generating=rates.active>0;
        local=rates.line(last);
        details=body.toString().trim();
    }
    private static String describeTeam(JSONObject team,StringBuilder body) {
        int processed=team.optInt("processed",-1), metered=team.optInt("metered",-1);
        long time=team.optLong("timestamp",0);
        double avg=team.optDouble("average",-1);
        String state=label(team,"state"), latest=label(team,"latest"), current=label(team,"current");
        if(processed<0 || processed>80 || time<=0 || time>System.currentTimeMillis()/1000+60 ||
                !state.matches("[a-z -]{1,30}") || latest.isEmpty() || latest.contains("\n"))return "";
        boolean partial=metered>0 && metered<4;
        String speed=metered>0 && metered<=4 && avg>0 && avg<1000000?
                String.format(Locale.US,"%.1f tok/s",avg)+(partial?" partial":""):"";
        String progress=processed+"/80";
        body.append("## Sable Swarm  ·  ").append(progress).append("\n").append(state);
        if(!current.isEmpty() && !current.contains("\n") && !"queue drained".equals(state))
            body.append("  ·  ").append(current);
        body.append("\nLast run  ·  ").append(latest).append("  ·  ")
            .append(new java.text.SimpleDateFormat("MMM d, HH:mm",Locale.getDefault()).format(new java.util.Date(time*1000))).append("\n");
        if(!speed.isEmpty())body.append(partial?"Measured average  ":"Total average  ").append(speed)
            .append("  (").append(metered).append("/4 stages)\n");
        int passed=team.optInt("passed",-1);
        if(passed>=0)body.append(passed).append(" checks passed").append(team.optBoolean("checks")?"":"  ·  incomplete").append("\n");
        body.append("Cloud  ").append(team.optBoolean("cloud")?"done":"incomplete")
            .append("    Cross-check  ").append(team.optBoolean("verify")?"done":"incomplete").append("\n\n");
        return "Swarm "+progress+"  ·  "+state+(speed.isEmpty()?"":"  ·  Last "+speed);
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
