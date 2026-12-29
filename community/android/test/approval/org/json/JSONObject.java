package org.json;

import java.util.LinkedHashMap;

/** Test double for the Android SDK stub. Bodies are in-memory objects, never parsed from the network. */
public final class JSONObject {
    public static JSONObject reply;
    private final LinkedHashMap<String,Object> fields = new LinkedHashMap<>();
    public JSONObject() {}
    public JSONObject(String marker) {
        if (!"fixture".equals(marker) || reply == null) throw new AssertionError("Unexpected body");
        fields.putAll(reply.fields);
        reply = null;
    }
    public JSONObject put(String k,Object v) { fields.put(k,v);return this; }
    public boolean has(String k) { return fields.containsKey(k); }
    public boolean isNull(String k) { return opt(k)==null; }
    public Object opt(String k) { return fields.get(k); }
    public String optString(String k) { return optString(k,""); }
    public String optString(String k,String fallback) { return has(k) ? String.valueOf(opt(k)) : fallback; }
    public boolean optBoolean(String k) {return Boolean.TRUE.equals(opt(k));}
    public int optInt(String k) { return opt(k) instanceof Number ? ((Number)opt(k)).intValue() : 0; }
    public double optDouble(String k,double fallback) { return opt(k) instanceof Number ? ((Number)opt(k)).doubleValue() : fallback; }
    public long optLong(String k) { return has(k) ? ((Number)opt(k)).longValue() : 0; }
    public JSONObject optJSONObject(String k) { return (JSONObject) opt(k); }
    public JSONArray optJSONArray(String k) { return (JSONArray) opt(k); }
    public String toString() { return fields.toString(); }
    public String toString(int indent) { return toString(); }
    public static String quote(String s) { return "\"" + s + "\""; }
}
