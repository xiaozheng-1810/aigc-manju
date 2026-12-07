package com.huanmu.control.api;

import java.util.LinkedHashMap;
import java.util.Map;

/** 统一响应信封 {code, msg, data}，code=0 成功。 */
public final class ApiResponse {

    private ApiResponse() {}

    public static Map<String, Object> ok(Object data) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("code", 0);
        m.put("msg", "ok");
        m.put("data", data);
        return m;
    }

    public static Map<String, Object> error(int code, String msg) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("code", code);
        m.put("msg", msg);
        m.put("data", null);
        return m;
    }
}