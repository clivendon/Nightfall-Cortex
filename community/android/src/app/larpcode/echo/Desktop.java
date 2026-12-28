package app.larpcode.echo;

import org.json.*;
import java.util.Locale;

/** Optional read-only terminal summary. A missing extension must never disable normal chat. */
final class Desktop {
    final String session;
    final boolean live, heart;
    final long tokens,limit;
    final double rate;
    final String summary,details;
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
        JSONArray cards=raw.optJSONArray("cards"),recent=raw.optJSONArray("recent");
        for(int n=0;cards!=null && n<Math.min(4,cards.length());n++) {
            JSONObject row=cards.optJSONObject(n); if(row==null)continue;
            String gpu=label(row,"gpu"), model=label(row,"model"), task=label(row,"task");
            String rate=rate(row);
            if(gpu.isEmpty())continue;
            if(brief.length()>0)brief.append("    ");
            int load=row.optInt("load",-1);
            String state=label(row,"state");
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
            body.append("\n").append(label(item,"gpu")).append("  ").append(label(item,"task")).append("\n");
            body.append(item.optBoolean("ok")?"Done":"Stopped").append("   ").append(item.optInt("seconds")).append("s   ").append(rate(item)).append("\n");
            String outcome=label(item,"outcome");if(!outcome.isEmpty())body.append(outcome).append("\n");
        }
        details=body.toString().trim();
    }
    private static String label(JSONObject row,String key) {
        String value=row.optString(key,"");
        return value.length()<=120?EchoClient.visible(value):"";
    }
    private static String rate(JSONObject row) {
        double rate=row.optDouble("tps",-1);
        return rate>0&&rate<1000000?String.format(Locale.US,"%.1f t/s",rate):"";
    }
}
