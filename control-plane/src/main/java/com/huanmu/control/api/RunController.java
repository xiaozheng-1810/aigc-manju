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
    private final com.huanmu.control.media.MediaService media;
    private final com.huanmu.control.eval.EvalService eval;
    private final AccessGuard access;

    public RunController(WorkflowEngine engine, JdbcTemplate jdbc, com.huanmu.control.media.MediaService media,
                         com.huanmu.control.eval.EvalService eval, AccessGuard access) {
        this.engine = engine;
        this.jdbc = jdbc;
        this.media = media;
        this.eval = eval;
        this.access = access;
    }

    // ---- 项目（R2-1 提前最小落地：runs 需要归属项目）----

    @PostMapping("/projects")
    public Map<String, Object> createProject(@RequestBody Map<String, Object> body, jakarta.servlet.http.HttpServletRequest request) {
        String name = (String) body.getOrDefault("name", "未命名项目");
        String topic = (String) body.getOrDefault("topic", "");
        String genre = (String) body.getOrDefault("genre", "修仙");
        double targetSec = body.get("targetSec") instanceof Number n ? n.doubleValue() : 60;
        int budget = body.get("budgetCredit") instanceof Number n ? n.intValue() : 600;
        Long owner = AuthFilter.currentUserId(request);
        jdbc.update("INSERT INTO project (name, topic, genre, target_sec, budget_credit, owner_id) VALUES (?,?,?,?,?,?)",
            name, topic, genre, targetSec, budget, owner);
        Long id = jdbc.queryForObject("SELECT last_insert_rowid()", Long.class);
        // R2 mock 口径：新项目复制种子项目的标准锚点模板（真实锚点登记流程 R4 落地）
        jdbc.update("INSERT OR IGNORE INTO asset_anchor (project_id, anchor_code, anchor_type, identity_lock, lock_enabled, spec_text) " +
            "SELECT ?, anchor_code, anchor_type, identity_lock, lock_enabled, spec_text FROM asset_anchor " +
            "WHERE project_id=(SELECT MIN(project_id) FROM asset_anchor WHERE is_deleted=0) AND is_deleted=0", id);
        return ApiResponse.ok(Map.of("projectId", id, "name", name));
    }

    @GetMapping("/projects")
    public Map<String, Object> listProjects(jakarta.servlet.http.HttpServletRequest request) {
        Long owner = AuthFilter.currentUserId(request);
        // P2：认证开启时只列本人项目；关闭时 owner 为 null → 全量（一期行为）
        List<Map<String, Object>> rows = owner == null
            ? jdbc.queryForList("SELECT id, name, topic, genre, target_sec AS targetSec, budget_credit AS budgetCredit FROM project WHERE is_deleted=0 ORDER BY id")
            : jdbc.queryForList("SELECT id, name, topic, genre, target_sec AS targetSec, budget_credit AS budgetCredit FROM project WHERE is_deleted=0 AND (owner_id=? OR owner_id IS NULL) ORDER BY id", owner);
        return ApiResponse.ok(rows);
    }

    // ---- 运行 ----

    @PostMapping("/runs")
    public Map<String, Object> createRun(@RequestBody Map<String, Object> body, jakarta.servlet.http.HttpServletRequest request) {
        long projectId = ((Number) body.get("projectId")).longValue();
        assertProjectAccess(projectId, request);
        String stage = (String) body.get("stage");
        Integer budget = body.get("budgetCredit") instanceof Number n ? n.intValue() : null;
        Map<String, Object> input = new java.util.LinkedHashMap<>();
        if (body.get("bestOf2Shots") instanceof List<?> l) input.put("bestOf2Shots", l);   // R5-4：同镜两候选取优
        if (body.get("crashPoint") instanceof String cp && !cp.isBlank()) input.put("crashPoint", cp);   // R6-8① 测试钩子
        String inputJson = null;
        if (!input.isEmpty()) {
            try {
                inputJson = new com.fasterxml.jackson.databind.ObjectMapper().writeValueAsString(input);
            } catch (Exception e) {
                throw new IllegalArgumentException("运行输入序列化失败", e);
            }
        }
        return ApiResponse.ok(engine.createRun(projectId, stage, budget, inputJson));
    }

    /** P2：认证开启时校验项目归属（owner_id 为空视为公共模板，任何人可访问）。 */
    private void assertProjectAccess(long projectId, jakarta.servlet.http.HttpServletRequest request) {
        Long uid = AuthFilter.currentUserId(request);
        if (uid == null) return;   // 认证未开启或未识别用户 → 一期行为（不拦）
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT owner_id FROM project WHERE id=? AND is_deleted=0", projectId);
        if (rows.isEmpty()) throw new IllegalArgumentException("项目不存在: " + projectId);
        Object owner = rows.get(0).get("owner_id");
        if (owner != null && ((Number) owner).longValue() != uid) {
            throw new IllegalArgumentException("无权访问该项目（归属其他用户）: " + projectId);
        }
    }

    /** R6-8①：崩溃恢复续跑（RUNNING 步经 RETRY 回 READY，按幂等键续跑不二次扣费）。 */
    @PostMapping("/runs/{runNo}/resume")
    public Map<String, Object> resume(@PathVariable String runNo, jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        return ApiResponse.ok(engine.resume(runNo));
    }

    /** R6-3：评测运行（机判优先 + NA mock judge + 基线回归门）。P2：认证开启时需 ADMIN。 */
    @PostMapping("/evals/runs")
    public Map<String, Object> evalRun(@RequestBody Map<String, Object> body, jakarta.servlet.http.HttpServletRequest request) {
        access.requireAdmin(request);
        String suite = (String) body.getOrDefault("suiteCode", "manju-core");
        String split = (String) body.getOrDefault("split", "ALL");
        Long baseline = body.get("baselineRunId") instanceof Number n ? n.longValue() : null;
        return ApiResponse.ok(eval.runSuite(suite, split, baseline));
    }

    /** R6-3：评测报告（逐条 diff + 回归清单）。 */
    @GetMapping("/evals/runs/{evalRunId}/report")
    public Map<String, Object> evalReport(@PathVariable long evalRunId) {
        return ApiResponse.ok(eval.report(evalRunId));
    }

    /** R5-7：预估（价表 + 余额校验）。 */
    @PostMapping("/runs/{runNo}/media/estimate")
    public Map<String, Object> mediaEstimate(@PathVariable String runNo, jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        return ApiResponse.ok(new com.fasterxml.jackson.databind.ObjectMapper()
            .convertValue(media.estimatePublic(runNo), Map.class));
    }

    /** R5-7：提交（SAMPLE/FULL；幂等账本保护）。 */
    @PostMapping("/runs/{runNo}/media/submit")
    public Map<String, Object> mediaSubmit(@PathVariable String runNo, @RequestBody Map<String, Object> body,
                                           jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        String mode = (String) body.getOrDefault("mode", "FULL");
        return ApiResponse.ok(new com.fasterxml.jackson.databind.ObjectMapper()
            .convertValue(media.submitPublic(runNo, mode), Map.class));
    }

    @GetMapping("/runs/{runNo}")
    public Map<String, Object> getRun(@PathVariable String runNo, jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        return ApiResponse.ok(engine.runView(runNo));
    }

    @GetMapping("/runs/{runNo}/timeline")
    public Map<String, Object> timeline(@PathVariable String runNo,
                                        @RequestParam(defaultValue = "0") long fromSeq,
                                        jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        return ApiResponse.ok(engine.timeline(runNo, fromSeq));
    }

    @PostMapping("/runs/{runNo}/gates/{stepKey}/decision")
    public Map<String, Object> gateDecision(@PathVariable String runNo, @PathVariable String stepKey,
                                            @RequestBody Map<String, Object> body,
                                            jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        String decision = (String) body.get("decision");
        String comment = (String) body.get("comment");
        return ApiResponse.ok(engine.gateDecision(runNo, stepKey, decision, comment));
    }

    @GetMapping("/runs/{runNo}/reconcile")
    public Map<String, Object> reconcile(@PathVariable String runNo, jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT r.est_total AS estTotal, r.actual_total AS actualTotal, r.diff, r.diff_detail AS diffDetail " +
            "FROM reconcile_record r JOIN wf_run w ON w.id=r.run_id WHERE w.run_no=?", runNo);
        if (rows.isEmpty()) throw new IllegalArgumentException("该运行尚无对账记录: " + runNo);
        Map<String, Object> row = new java.util.LinkedHashMap<>(rows.get(0));
        Object dd = row.get("diffDetail");
        if (dd instanceof String s && !s.isBlank()) {
            try {
                row.put("diffDetail", new com.fasterxml.jackson.databind.ObjectMapper().readValue(s, List.class));
            } catch (Exception e) {
                row.put("diffDetail", List.of());
            }
        }
        return ApiResponse.ok(row);
    }

    // ---------- P8/P9/P10/P11：运行级质量门 / 多人帧 / 抽帧（按 runNo + shotNo，供 /sample 一键质检） ----------

    /** 按 runNo+shotNo 找到该镜的 shot_spec（取该项目最新 BOARD 分镜），再走质量门。 */
    @PostMapping("/runs/{runNo}/shots/{shotNo}/quality-check")
    public Map<String, Object> runQualityCheck(@PathVariable String runNo, @PathVariable int shotNo,
                                               jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        long shotId = shotIdOf(runNo, shotNo);
        return ApiResponse.ok(new com.fasterxml.jackson.databind.ObjectMapper()
            .convertValue(media.qualityCheck(shotId), Map.class));
    }

    /** P10：多人帧逐脸关联（按 runNo+shotNo）。 */
    @PostMapping("/runs/{runNo}/shots/{shotNo}/identity-check")
    public Map<String, Object> runIdentityCheck(@PathVariable String runNo, @PathVariable int shotNo,
                                                @RequestBody(required = false) Map<String, Object> body,
                                                jakarta.servlet.http.HttpServletRequest request) {
        access.requireRun(runNo, request);
        long shotId = shotIdOf(runNo, shotNo);
        boolean multiFace = body != null && Boolean.TRUE.equals(body.get("multiFace"));
        return ApiResponse.ok(new com.fasterxml.jackson.databind.ObjectMapper()
            .convertValue(media.checkShot(shotId, multiFace), Map.class));
    }

    private long shotIdOf(String runNo, int shotNo) {
        Long projectId = jdbc.queryForObject("SELECT project_id FROM wf_run WHERE run_no=?", Long.class, runNo);
        List<Long> ids = jdbc.queryForList(
            "SELECT ss.id FROM shot_spec ss JOIN storyboard sb ON sb.id=ss.storyboard_id JOIN wf_run w ON w.id=sb.run_id " +
            "WHERE w.project_id=? AND ss.shot_no=? AND ss.is_deleted=0 ORDER BY ss.id DESC LIMIT 1", Long.class, projectId, shotNo);
        if (ids.isEmpty()) throw new IllegalArgumentException("该项目无分镜镜头: shotNo=" + shotNo);
        return ids.get(0);
    }
}