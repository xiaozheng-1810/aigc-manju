package com.huanmu.control.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.huanmu.control.engine.WorkflowEngine;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** R3 分镜接口：编译 / 定向修订 / 违规明细（规格 #7/#8/#9）。 */
@RestController
@RequestMapping("/api/storyboards")
public class StoryboardController {

    private final WorkflowEngine engine;
    private final JdbcTemplate jdbc;
    private final AccessGuard access;
    private final ObjectMapper om = new ObjectMapper();

    public StoryboardController(WorkflowEngine engine, JdbcTemplate jdbc, AccessGuard access) {
        this.engine = engine;
        this.jdbc = jdbc;
        this.access = access;
    }

    /** 编译：runNo 指向上游运行（用于解析项目），创建 BOARD run 同步驱动到门，返回分镜稿。 */
    @PostMapping("/compile")
    public Map<String, Object> compile(@RequestBody Map<String, Object> body, jakarta.servlet.http.HttpServletRequest request) {
        String runNo = (String) body.get("runNo");
        access.requireRun(runNo, request);
        Long projectId = jdbc.queryForObject("SELECT project_id FROM wf_run WHERE run_no=?", Long.class, runNo);
        if (body.get("targetSec") instanceof Number n) {
            jdbc.update("UPDATE project SET target_sec=? WHERE id=?", n.doubleValue(), projectId);
        }
        Map<String, Object> run = engine.createRun(projectId, "BOARD", null);
        String boardRunNo = (String) run.get("runNo");
        List<Map<String, Object>> sbs = jdbc.queryForList(
            "SELECT * FROM storyboard WHERE run_id=(SELECT id FROM wf_run WHERE run_no=?) ORDER BY id DESC LIMIT 1", boardRunNo);
        if (sbs.isEmpty()) throw new IllegalStateException("BOARD 运行未产出分镜稿（判据拦截或上游缺失）: " + boardRunNo);
        long sbId = ((Number) sbs.get(0).get("id")).longValue();
        return ApiResponse.ok(view(sbId));
    }

    @PostMapping("/{storyboardId}/revise")
    public Map<String, Object> revise(@PathVariable long storyboardId, @RequestBody(required = false) Map<String, Object> body,
                                      jakarta.servlet.http.HttpServletRequest request) {
        access.requireStoryboard(storyboardId, request);
        List<Integer> shotNos = null;
        if (body != null && body.get("shotNos") instanceof List<?> l) {
            shotNos = new ArrayList<>();
            for (Object o : l) shotNos.add(((Number) o).intValue());
        }
        String comment = body == null ? null : (String) body.get("humanComment");
        return ApiResponse.ok(engine.reviseStoryboard(storyboardId, shotNos, comment));
    }

    @GetMapping("/{storyboardId}/violations")
    public Map<String, Object> violations(@PathVariable long storyboardId,
                                          @RequestParam(required = false) String scope,
                                          jakarta.servlet.http.HttpServletRequest request) {
        access.requireStoryboard(storyboardId, request);
        String sql = "SELECT ss.shot_no AS shotNo, r.rule_code AS rule, r.scope, r.severity, jr.detail " +
            "FROM judge_result jr JOIN judge_rule r ON r.id=jr.rule_id LEFT JOIN shot_spec ss ON ss.id=jr.shot_id " +
            "WHERE jr.storyboard_id=? AND jr.passed=0" + (scope != null ? " AND r.scope=?" : "") + " ORDER BY ss.shot_no, r.id";
        List<Map<String, Object>> rows = scope != null
            ? jdbc.queryForList(sql, storyboardId, scope)
            : jdbc.queryForList(sql, storyboardId);
        return ApiResponse.ok(Map.of("items", rows));
    }

    /** R4-6：道具三态账本 + 断点定位（持有者变化未声明转移 / 出账未声明）。P11：propAnchor 按道具锚过滤。 */
    @GetMapping("/{storyboardId}/props")
    public Map<String, Object> props(@PathVariable long storyboardId,
                                     @RequestParam(required = false) String propAnchor,
                                     jakarta.servlet.http.HttpServletRequest request) {
        access.requireStoryboard(storyboardId, request);
        String filter = (propAnchor == null || propAnchor.isBlank()) ? null : propAnchor.trim();
        List<Map<String, Object>> ledger = jdbc.queryForList(
            "SELECT pl.shot_no AS shotNo, pa.anchor_code AS prop, pl.init_pos AS initPos, " +
            "ha.anchor_code AS holder, pl.end_state AS endState " +
            "FROM prop_ledger pl JOIN asset_anchor pa ON pa.id=pl.prop_anchor_id " +
            "LEFT JOIN asset_anchor ha ON ha.id=pl.holder_anchor_id " +
            "WHERE pl.storyboard_id=? AND pl.is_deleted=0" + (filter != null ? " AND pa.anchor_code=?" : "") +
            " ORDER BY pa.anchor_code, pl.shot_no",
            filter != null ? new Object[]{storyboardId, filter} : new Object[]{storyboardId});
        String content = jdbc.queryForObject(
            "SELECT av.content_json FROM artifact_version av JOIN storyboard sb ON sb.run_id=av.run_id " +
            "WHERE sb.id=? AND av.artifact_type='storyboard' ORDER BY av.id DESC LIMIT 1", String.class, storyboardId);
        List<Map<String, Object>> breaks = new ArrayList<>();
        try {
            JsonNode shots = om.readTree(content).path("shots");
            Map<String, String> carry = new LinkedHashMap<>();
            for (JsonNode s : shots) {
                int no = s.path("shotNo").asInt();
                String action = s.path("action").asText();
                JsonNode holders = s.path("propHolder");
                var fields = holders.fields();
                java.util.Set<String> seen = new java.util.HashSet<>();
                while (fields.hasNext()) {
                    var e = fields.next();
                    String prop = e.getKey(), holder = e.getValue().asText();
                    if (filter != null && !filter.equals(prop)) continue;
                    seen.add(prop);
                    String old = carry.get(prop);
                    if (old != null && !old.equals(holder)) {
                        String name = prop.replace("@PRP_", "");
                        boolean declared = action.contains(name) && java.util.stream.Stream.of("夺", "交", "归", "落", "接", "握", "还")
                            .anyMatch(action::contains);
                        boolean targetOk = !holder.startsWith("@") || action.contains(holder.replace("@CHR_", ""));
                        if (!declared || !targetOk) {
                            breaks.add(Map.of("shotNo", no, "prop", prop, "from", old, "to", holder,
                                "reason", "持有者变化未在本镜动作声明转移"));
                        }
                    }
                    carry.put(prop, holder);
                }
                for (String prop : new ArrayList<>(carry.keySet())) {
                    if (!seen.contains(prop)) {
                        breaks.add(Map.of("shotNo", no, "prop", prop, "reason", "出账未声明"));
                        carry.remove(prop);
                    }
                }
            }
        } catch (Exception e) {
            throw new IllegalStateException("分镜产物解析失败", e);
        }
        return ApiResponse.ok(Map.of("ledger", ledger, "breaks", breaks));
    }

    private Map<String, Object> view(long sbId) {
        Map<String, Object> sb = jdbc.queryForMap("SELECT * FROM storyboard WHERE id=?", sbId);
        String content = jdbc.queryForObject(
            "SELECT content_json FROM artifact_version WHERE run_id=? AND artifact_type='storyboard' ORDER BY id DESC LIMIT 1",
            String.class, sb.get("run_id"));
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("storyboardId", sbId);
        out.put("runNo", jdbc.queryForObject("SELECT run_no FROM wf_run WHERE id=?", String.class, sb.get("run_id")));
        out.put("status", sb.get("status"));
        out.put("revisionNo", sb.get("revision_no"));
        try {
            JsonNode c = om.readTree(content);
            out.put("totalSec", c.path("totalSec").asDouble());
            out.put("mode", c.path("mode").asText());
            List<Map<String, Object>> shots = om.convertValue(c.path("shots"), List.class);
            Map<Integer, Long> shotIds = new LinkedHashMap<>();
            for (Map<String, Object> r : jdbc.queryForList("SELECT id, shot_no FROM shot_spec WHERE storyboard_id=?", sbId)) {
                shotIds.put(((Number) r.get("shot_no")).intValue(), ((Number) r.get("id")).longValue());
            }
            for (Map<String, Object> s : shots) s.put("shotId", shotIds.get(((Number) s.get("shotNo")).intValue()));
            out.put("shots", shots);
        } catch (Exception e) {
            throw new IllegalStateException("分镜产物解析失败", e);
        }
        List<Integer> failed = jdbc.queryForList(
            "SELECT DISTINCT ss.shot_no FROM judge_result jr JOIN judge_rule r ON r.id=jr.rule_id JOIN shot_spec ss ON ss.id=jr.shot_id " +
            "WHERE jr.storyboard_id=? AND jr.passed=0 AND r.severity='BLOCK' ORDER BY ss.shot_no", Integer.class, sbId);
        Integer total = jdbc.queryForObject("SELECT COUNT(*) FROM judge_result WHERE storyboard_id=?", Integer.class, sbId);
        Integer failedAll = jdbc.queryForObject("SELECT COUNT(*) FROM judge_result WHERE storyboard_id=? AND passed=0", Integer.class, sbId);
        out.put("judge", Map.of("total", total == null ? 0 : total, "failed", failedAll == null ? 0 : failedAll, "failedShots", failed));
        return out;
    }
}