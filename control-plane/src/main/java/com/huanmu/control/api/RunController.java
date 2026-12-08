package com.huanmu.control.api;

import com.huanmu.control.engine.WorkflowEngine;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class RunController {

    private final WorkflowEngine engine;
    private final JdbcTemplate jdbc;

    public RunController(WorkflowEngine engine, JdbcTemplate jdbc) {
        this.engine = engine;
        this.jdbc = jdbc;
    }

    // ---- 项目（R2-1 提前最小落地：runs 需要归属项目）----

    @PostMapping("/projects")
    public Map<String, Object> createProject(@RequestBody Map<String, Object> body) {
        String name = (String) body.getOrDefault("name", "未命名项目");
        String topic = (String) body.getOrDefault("topic", "");
        String genre = (String) body.getOrDefault("genre", "修仙");
        double targetSec = body.get("targetSec") instanceof Number n ? n.doubleValue() : 60;
        int budget = body.get("budgetCredit") instanceof Number n ? n.intValue() : 600;
        jdbc.update("INSERT INTO project (name, topic, genre, target_sec, budget_credit) VALUES (?,?,?,?,?)",
            name, topic, genre, targetSec, budget);
        Long id = jdbc.queryForObject("SELECT last_insert_rowid()", Long.class);
        // R2 mock 口径：新项目复制种子项目的标准锚点模板（真实锚点登记流程 R4 落地）
        jdbc.update("INSERT OR IGNORE INTO asset_anchor (project_id, anchor_code, anchor_type, identity_lock, lock_enabled, spec_text) " +
            "SELECT ?, anchor_code, anchor_type, identity_lock, lock_enabled, spec_text FROM asset_anchor " +
            "WHERE project_id=(SELECT MIN(project_id) FROM asset_anchor WHERE is_deleted=0) AND is_deleted=0", id);
        return ApiResponse.ok(Map.of("projectId", id, "name", name));
    }

    @GetMapping("/projects")
    public Map<String, Object> listProjects() {
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT id, name, topic, genre, target_sec AS targetSec, budget_credit AS budgetCredit FROM project WHERE is_deleted=0 ORDER BY id");
        return ApiResponse.ok(rows);
    }

    // ---- 运行 ----

    @PostMapping("/runs")
    public Map<String, Object> createRun(@RequestBody Map<String, Object> body) {
        long projectId = ((Number) body.get("projectId")).longValue();
        String stage = (String) body.get("stage");
        Integer budget = body.get("budgetCredit") instanceof Number n ? n.intValue() : null;
        return ApiResponse.ok(engine.createRun(projectId, stage, budget));
    }

    @GetMapping("/runs/{runNo}")
    public Map<String, Object> getRun(@PathVariable String runNo) {
        return ApiResponse.ok(engine.runView(runNo));
    }

    @GetMapping("/runs/{runNo}/timeline")
    public Map<String, Object> timeline(@PathVariable String runNo,
                                        @RequestParam(defaultValue = "0") long fromSeq) {
        return ApiResponse.ok(engine.timeline(runNo, fromSeq));
    }

    @PostMapping("/runs/{runNo}/gates/{stepKey}/decision")
    public Map<String, Object> gateDecision(@PathVariable String runNo, @PathVariable String stepKey,
                                            @RequestBody Map<String, Object> body) {
        String decision = (String) body.get("decision");
        String comment = (String) body.get("comment");
        return ApiResponse.ok(engine.gateDecision(runNo, stepKey, decision, comment));
    }

    @GetMapping("/runs/{runNo}/reconcile")
    public Map<String, Object> reconcile(@PathVariable String runNo) {
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT r.est_total AS estTotal, r.actual_total AS actualTotal, r.diff, r.diff_detail AS diffDetail " +
            "FROM reconcile_record r JOIN wf_run w ON w.id=r.run_id WHERE w.run_no=?", runNo);
        if (rows.isEmpty()) throw new IllegalArgumentException("该运行尚无对账记录: " + runNo);
        return ApiResponse.ok(rows.get(0));
    }
}