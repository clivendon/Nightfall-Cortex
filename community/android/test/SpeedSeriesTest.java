package app.larpcode.echo;

import org.json.JSONObject;
import org.json.JSONArray;

public class SpeedSeriesTest {
    public static void main(String[] args) throws Exception {
        SpeedSeries missing = new SpeedSeries(Double.NaN, Double.POSITIVE_INFINITY, -1);
        if (missing.count != 0 || !Double.isNaN(missing.mean)) throw new AssertionError();
        SpeedSeries samples = new SpeedSeries(12, Double.NaN, 0, 18);
        if (samples.count != 3 || samples.mean != 10 || samples.peak != 18 ||
                !Double.isNaN(samples.samples[1])) throw new AssertionError();
        if (new SpeedSeries(1.25).mean != 1.25) throw new AssertionError();
        JSONObject data=new JSONObject().put("tasks", new JSONArray()).put("chats", new JSONArray());
        assert new EchoClient.Stats(data).workers.isEmpty();
        Object[] values=new Object[30];
        values[29]=50;
        JSONObject card=new JSONObject().put("calls",2).put("tokens",1200).put("avg",45)
            .put("peak",55).put("bins",new JSONArray(values));
        data.put("workers",new JSONObject().put("5080",card).put("4060",new JSONObject()));
        EchoClient.Stats history=new EchoClient.Stats(data);
        assert history.workers.size()==1;
        EchoClient.Worker w=history.workers.get("5080");
        assert w.bins.count==1 && w.bins.samples[29]==50 && w.avg==45 && w.tokens==1200;
        card.put("bins",new JSONArray(new Object[]{1,2}));
        assert new EchoClient.Stats(data).workers.isEmpty();
        JSONObject fresh=new JSONObject().put("gpu","5080").put("phase","writing")
            .put("at",2L).put("name","Current").put("text","line 1\nline 2");
        JSONObject old=new JSONObject().put("gpu","4060").put("phase","finished")
            .put("at",1L).put("name","Old").put("text","Done");
        java.util.List<Desktop.Event> events=Desktop.events(new JSONArray(new Object[]{fresh,new JSONObject(),old}));
        assert events.size()==2 && events.get(0).at==1 && events.get(1).text.equals("line 1\nline 2");
        assert Desktop.events(null).isEmpty();
        Object[] many=new Object[30];
        java.util.Arrays.fill(many,old);
        assert Desktop.events(new JSONArray(many)).size()==12;
        System.out.println("Speed history and stream passed");
    }
}
