package com.huanmu.control.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.JsonNodeFactory;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.huanmu.control.media.MediaClient;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * R4-1 锚点登记：@CHR/@SCN/@PRP 入库；角色另出三视图（FRONT 贴锚点脸）并登记 asset_ref_image。
 * 身份锁开关 lock_enabled 落 asset_anchor。
 */
@RestController
@RequestMapping("/api/assets")
public class AssetController {

    private static final JsonNodeFactory NF = JsonNodeFactory.instance;

    private final JdbcTemplate jdbc;
    private final MediaClient gateway;
    private final AccessGuard access;

    public AssetController(JdbcTemplate jdbc, MediaClient gateway, AccessGuard access) {
        this.jdbc = jdbc;
        this.gateway = gateway;
        this.access = access;
    }

    /** 角色登记：锚点 + 三视图 + 身份锁。P11：可选结构化 spec（spec 对象），序列化落 spec_text 并在 identity_lock 保留。 */
    @PostMapping("/characters")
    public Map<String, Object> character(@RequestBody Map<String, Object> body, jakarta.servlet.http.HttpServletRequest request) {
        long projectId = ((Number) body.get("projectId")).longValue();
        access.requireProject(projectId, request);
        String name = (String) body.get("name");
        String code = body.get("anchorCode") != null ? (String) body.get("anchorCode") : "@CHR_" + name;
        String spec = specText(body, name + "（登记于 R4）");
        int lock = Boolean.FALSE.equals(body.get("lockEnabled")) ? 0 : 1;
        long anchorId = upsertAnchor(projectId, code, "CHR", spec, lock);

        ObjectNode req = NF.objectNode();
        req.put("runNo", "assets");
        req.put("key", "a" + anchorId);
        req.put("anchorCode", code);
        req.put("label", name);
        JsonNode resp = gateway.post("/media/views", req);        String dir = resp.path("dir").asText();
        jdbc.update("DELETE FROM asset_ref_image WHERE anchor_id=?", anchorId);
        List<Map<String, Object>> views = new ArrayList<>();
        for (JsonNode v : resp.path("views")) {
            String ref = dir + "/" + v.path("ref").asText();
            jdbc.update("INSERT INTO asset_ref_image (anchor_id, view, image_ref) VALUES (?,?,?)",
                anchorId, v.path("view").asText(), ref);
            views.add(Map.of("view", v.path("view").asText(), "imageRef", ref));
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("anchorId", anchorId);
        out.put("anchorCode", code);
        out.put("lockEnabled", lock == 1);
        out.put("views", views);
        return ApiResponse.ok(out);
    }

    /** 场景 / 道具登记（无三视图）。P11：支持结构化 spec 对象。 */
    @PostMapping("/anchors")
    public Map<String, Object> anchor(@RequestBody Map<String, Object> body, jakarta.servlet.http.HttpServletRequest request) {
        long projectId = ((Number) body.get("projectId")).longValue();
        access.requireProject(projectId, request);
        String code = (String) body.get("anchorCode");
        String type = (String) body.getOrDefault("anchorType", code.startsWith("@SCN_") ? "SCN" : "PRP");
        String spec = specText(body, code);
        long id = upsertAnchor(projectId, code, type, spec, 1);
        return ApiResponse.ok(Map.of("anchorId", id, "anchorCode", code, "anchorType", type));
    }

    @GetMapping
    public Map<String, Object> list(@RequestParam long projectId, jakarta.servlet.http.HttpServletRequest request) {
        access.requireProject(projectId, request);
        List<Map<String, Object>> anchors = jdbc.queryForList(
            "SELECT id, anchor_code AS anchorCode, anchor_type AS anchorType, lock_enabled AS lockEnabled, spec_text AS specText " +
            "FROM asset_anchor WHERE project_id=? AND is_deleted=0 ORDER BY id", projectId);
        for (Map<String, Object> a : anchors) {
            a.put("views", jdbc.queryForList(
                "SELECT view, image_ref AS imageRef FROM asset_ref_image WHERE anchor_id=? AND is_deleted=0 ORDER BY view", a.get("id")));
            a.put("spec", structuredSpec(a.get("specText")));
        }
        return ApiResponse.ok(Map.of("items", anchors));
    }

    /** P11：specText 优先；custom 传结构化 spec 对象（序列化后入 spec_text 文本列，判据继续按文本读）。 */
    @SuppressWarnings("unchecked")
    private String specText(Map<String, Object> body, String fallback) {
        Object spec = body.get("spec");
        if (spec instanceof Map<?, ?> m) {
            try {
                return new com.fasterxml.jackson.databind.ObjectMapper().writeValueAsString(m);
            } catch (Exception e) {
                throw new IllegalArgumentException("spec 序列化失败: " + e.getMessage());
            }
        }
        Object st = body.get("specText");
        return st != null ? (String) st : fallback;
    }

    /** P11：读取时把 JSON 文本 spec 还原为结构化对象。 */
    private Object structuredSpec(Object specText) {
        if (specText instanceof String s && s.trim().startsWith("{")) {
            try {
                return new com.fasterxml.jackson.databind.ObjectMapper().readValue(s, Map.class);
            } catch (Exception ignored) {
                // 非 JSON 文本按原文返回
            }
        }
        return specText;
    }

    private long upsertAnchor(long projectId, String code, String type, String spec, int lock) {
        jdbc.update("INSERT INTO asset_anchor (project_id, anchor_code, anchor_type, identity_lock, lock_enabled, spec_text) " +
            "VALUES (?,?,?,?,?,?) ON CONFLICT(project_id, anchor_code) DO UPDATE SET spec_text=excluded.spec_text, " +
            "lock_enabled=excluded.lock_enabled, update_time=CURRENT_TIMESTAMP",
            projectId, code, type, spec, lock, spec);
        return jdbc.queryForObject("SELECT id FROM asset_anchor WHERE project_id=? AND anchor_code=?",
            Long.class, projectId, code);
    }
}