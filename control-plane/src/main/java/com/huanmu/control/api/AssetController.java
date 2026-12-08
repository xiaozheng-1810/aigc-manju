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

    public AssetController(JdbcTemplate jdbc, MediaClient gateway) {
        this.jdbc = jdbc;
        this.gateway = gateway;
    }

    /** 角色登记：锚点 + 三视图 + 身份锁。 */
    @PostMapping("/characters")
    public Map<String, Object> character(@RequestBody Map<String, Object> body) {
        long projectId = ((Number) body.get("projectId")).longValue();
        String name = (String) body.get("name");
        String code = body.get("anchorCode") != null ? (String) body.get("anchorCode") : "@CHR_" + name;
        String spec = body.get("specText") != null ? (String) body.get("specText") : name + "（登记于 R4）";
        int lock = Boolean.FALSE.equals(body.get("lockEnabled")) ? 0 : 1;
        long anchorId = upsertAnchor(projectId, code, "CHR", spec, lock);

        ObjectNode req = NF.objectNode();
        req.put("runNo", "assets");
        req.put("key", "a" + anchorId);
        req.put("anchorCode", code);
        req.put("label", name);
        JsonNode resp = gateway.post("/media/views", req);
        String dir = resp.path("dir").asText();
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

    /** 场景 / 道具登记（无三视图）。 */
    @PostMapping("/anchors")
    public Map<String, Object> anchor(@RequestBody Map<String, Object> body) {
        long projectId = ((Number) body.get("projectId")).longValue();
        String code = (String) body.get("anchorCode");
        String type = (String) body.getOrDefault("anchorType", code.startsWith("@SCN_") ? "SCN" : "PRP");
        String spec = body.get("specText") != null ? (String) body.get("specText") : code;
        long id = upsertAnchor(projectId, code, type, spec, 1);
        return ApiResponse.ok(Map.of("anchorId", id, "anchorCode", code, "anchorType", type));
    }

    @GetMapping
    public Map<String, Object> list(@RequestParam long projectId) {
        List<Map<String, Object>> anchors = jdbc.queryForList(
            "SELECT id, anchor_code AS anchorCode, anchor_type AS anchorType, lock_enabled AS lockEnabled, spec_text AS specText " +
            "FROM asset_anchor WHERE project_id=? AND is_deleted=0 ORDER BY id", projectId);
        for (Map<String, Object> a : anchors) {
            a.put("views", jdbc.queryForList(
                "SELECT view, image_ref AS imageRef FROM asset_ref_image WHERE anchor_id=? AND is_deleted=0 ORDER BY view", a.get("id")));
        }
        return ApiResponse.ok(Map.of("items", anchors));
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