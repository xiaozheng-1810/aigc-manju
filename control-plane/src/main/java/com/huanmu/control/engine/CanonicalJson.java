package com.huanmu.control.engine;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/**
 * canonical JSON（跨语言指纹口径，见 contracts/artifact-ref.md）：
 * 键排序（递归）+ 紧凑分隔符 + 非 ASCII 原样 UTF-8。
 * 与 Python json.dumps(sort_keys=True, separators=(",",":"), ensure_ascii=False) 对齐。
 * 注意：Jackson 的 ORDER_MAP_ENTRIES_BY_KEYS 不保证作用于 ObjectNode，这里显式递归转 TreeMap。
 */
public final class CanonicalJson {

    private static final ObjectMapper MAPPER = new ObjectMapper()
        .configure(SerializationFeature.ORDER_MAP_ENTRIES_BY_KEYS, true);

    private CanonicalJson() {}

    public static String write(Object obj) {
        try {
            Object normalized = obj instanceof JsonNode node ? sortNode(node) : obj;
            return MAPPER.writeValueAsString(normalized);
        } catch (JsonProcessingException e) {
            throw new IllegalArgumentException("canonical 序列化失败", e);
        }
    }

    public static String fp(Object obj) {
        return IdempotencyKeys.sha256Hex(write(obj));
    }

    /** JsonNode -> 递归排序的 TreeMap / List / 标量，保证与 Python sort_keys 同序。 */
    private static Object sortNode(JsonNode node) {
        if (node == null || node.isNull()) return null;
        if (node.isObject()) {
            TreeMap<String, Object> map = new TreeMap<>();
            node.fields().forEachRemaining(e -> map.put(e.getKey(), sortNode(e.getValue())));
            return map;
        }
        if (node.isArray()) {
            List<Object> list = new ArrayList<>();
            node.forEach(item -> list.add(sortNode(item)));
            return list;
        }
        return MAPPER.convertValue(node, Object.class);
    }
}