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
    private final ObjectMapper om = new ObjectMapper();

    public StoryboardController(WorkflowEngine engine, JdbcTemplate jdbc) {
        this.engine = engine;
        this.jdbc = jdbc;
    }

    /** 编译：runNo 指向上游运行（用于解析项目），创建 BOARD run 同步驱动到门，返回分镜稿。 */
    @PostMapping("/compile")
    public Map<String, Object> compile(@RequestBody Map<String, Object> body) {
        String runNo = (String) body.get("runNo");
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
    public Map<String, Object> revise(@PathVariable long storyboardId, @RequestBody(required = false) Map<String, Object> body) {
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
                                          @RequestParam(required = false) String scope) {
        String sql = "SELECT ss.shot_no AS shotNo, r.rule_code AS rule, r.scope, r.severity, jr.detail " +
            "FROM judge_result jr JOIN judge_rule r ON r.id=jr.rule_id LEFT JOIN shot_spec ss ON ss.id=jr.shot_id " +
            "WHERE jr.storyboard_id=? AND jr.passed=0" + (scope != null ? " AND r.scope=?" : "") + " ORDER BY ss.shot_no, r.id";
        List<Map<String, Object>> rows = scope != null
            ? jdbc.queryForList(sql, storyboardId, scope)
            : jdbc.queryForList(sql, storyboardId);
        return ApiResponse.ok(Map.of("items", rows));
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
            out.put("shots", om.convertValue(c.path("shots"), List.class));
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