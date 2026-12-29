package org.json;

import java.util.Arrays;

public final class JSONArray {
    private final Object[] items;
    public JSONArray(Object... entries) { items = entries; }
    public int length() { return items.length; }
    public Object opt(int i) { return items[i]; }
    public boolean isNull(int i) { return items[i] == null; }
    public JSONObject optJSONObject(int i) { return (JSONObject) items[i]; }
    public String optString(int i) { return String.valueOf(items[i]); }
    public String toString() { return Arrays.toString(items); }
}
