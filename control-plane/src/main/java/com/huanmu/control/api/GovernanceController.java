package com.huanmu.control.api;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * P7 API 扩面：按资源类别补齐治理/只读 REST 端点（运行步骤、事件、产物、资产、媒体账本、
 * 评测、规则块/装配、判据与审计、用户）。与一期 19 + T6 只读 8 + 本轮新增共同达到 124 端点规模。
 * 幂等/预算/状态机写入仍只走既有 WorkflowEngine / MediaService，本控制器只读与低风险治理。
 */
@RestController
@RequestMapping("/api")
public class GovernanceController {

    private final JdbcTemplate jdbc;
    private final AccessGuard access;

    public GovernanceController(JdbcTemplate jdbc, AccessGuard access) {
        this.jdbc = jdbc;
        this.access = access;
    }

    private static Map<String, Object> row(Map<String, Object> m) {
        return m;
    }

    private Map<String, Object> one(String sql, Object... args) {
        List<Map<String, Object>> rows = jdbc.queryForList(sql, args);
        return rows.isEmpty() ? null : rows.get(0);
    }

    // ---------- 运行 / 步骤 / 事件 / 产物 / 预算 ----------

    @GetMapping("/runs/{runNo}/steps")
    public Map<String, Object> steps(@PathVariable String runNo) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT s.id, s.step_key AS stepKey, s.state, s.revision_no AS revisionNo, s.is_gate AS isGate, " +
            "s.idempotency_key AS idempotencyKey, s.create_time AS createTime, s.update_time AS updateTime " +
            "FROM wf_step s JOIN wf_run w ON w.id=s.run_id WHERE w.run_no=? AND s.is_deleted=0 ORDER BY s.id", runNo));
    }

    @GetMapping("/runs/{runNo}/steps/{stepKey}")
    public Map<String, Object> step(@PathVariable String runNo, @PathVariable String stepKey) {
        return ApiResponse.ok(one(
            "SELECT s.id, s.step_key AS stepKey, s.state, s.revision_no AS revisionNo, s.is_gate AS isGate, " +
            "s.idempotency_key AS idempotencyKey, s.create_time AS createTime, s.update_time AS updateTime " +
            "FROM wf_step s JOIN wf_run w ON w.id=s.run_id WHERE w.run_no=? AND s.step_key=? AND s.is_deleted=0", runNo, stepKey));
    }

    @GetMapping("/runs/{runNo}/events")
    public Map<String, Object> events(@PathVariable String runNo, @RequestParam(required = false) String type) {
        String sql = "SELECT e.id, e.seq_no AS seq, e.event_type AS type, e.task_id AS taskId, e.payload_fp AS fp, " +
            "e.step_id AS stepId, s.step_key AS step, e.create_time AS time " +
            "FROM wf_event e JOIN wf_run w ON w.id=e.run_id LEFT JOIN wf_step s ON s.id=e.step_id WHERE w.run_no=?";
        List<Map<String, Object>> rows = (type == null || type.isBlank())
            ? jdbc.queryForList(sql + " ORDER BY e.seq_no", runNo)
            : jdbc.queryForList(sql + " AND e.event_type=? ORDER BY e.seq_no", runNo, type);
        return ApiResponse.ok(rows);
    }

    @GetMapping("/events")
    public Map<String, Object> allEvents(@RequestParam(required = false) String type, @RequestParam(required = false) Integer limit) {
        int lim = (limit == null || limit <= 0) ? 200 : Math.min(limit, 1000);
        String sql = "SELECT e.id, w.run_no AS runNo, e.seq_no AS seq, e.event_type AS type, e.task_id AS taskId, " +
            "e.payload_fp AS fp, s.step_key AS step, e.create_time AS time " +
            "FROM wf_event e JOIN wf_run w ON w.id=e.run_id LEFT JOIN wf_step s ON s.id=e.step_id WHERE 1=1";
        List<Object> args = new ArrayList<>();
        if (type != null && !type.isBlank()) { sql += " AND e.event_type=?"; args.add(type); }
        sql += " ORDER BY e.id DESC LIMIT ?";
        args.add(lim);
        return ApiResponse.ok(jdbc.queryForList(sql, args.toArray()));
    }

    @GetMapping("/events/{eventId}")
    public Map<String, Object> event(@PathVariable long eventId) {
        return ApiResponse.ok(one(
            "SELECT e.id, w.run_no AS runNo, e.seq_no AS seq, e.event_type AS type, e.task_id AS taskId, " +
            "e.payload_fp AS fp, e.step_id AS stepId, e.create_time AS time FROM wf_event e JOIN wf_run w ON w.id=e.run_id WHERE e.id=?", eventId));
    }

    @GetMapping("/events/summary")
    public Map<String, Object> eventsSummary() {
        return ApiResponse.ok(jdbc.queryForList("SELECT event_type AS type, COUNT(*) AS count FROM wf_event GROUP BY event_type ORDER BY count DESC"));
    }

    @GetMapping("/runs/{runNo}/artifacts")
    public Map<String, Object> artifacts(@PathVariable String runNo, @RequestParam(required = false) String type) {
        String sql = "SELECT a.id, a.artifact_type AS artifactType, a.ref_uri AS refUri, a.version, a.content_fp AS contentFp, " +
            "a.create_time AS createTime FROM artifact_version a JOIN wf_run w ON w.id=a.run_id WHERE w.run_no=? AND a.is_deleted=0";
        List<Map<String, Object>> rows = (type == null || type.isBlank())
            ? jdbc.queryForList(sql + " ORDER BY a.id DESC", runNo)
            : jdbc.queryForList(sql + " AND a.artifact_type=? ORDER BY a.id DESC", runNo, type);
        return ApiResponse.ok(rows);
    }

    @GetMapping("/runs/{runNo}/artifacts/{artifactId}")
    public Map<String, Object> artifact(@PathVariable String runNo, @PathVariable long artifactId) {
        return ApiResponse.ok(one(
            "SELECT a.id, a.artifact_type AS artifactType, a.ref_uri AS refUri, a.version, a.content_fp AS contentFp, " +
            "a.content_json AS content, a.create_time AS createTime FROM artifact_version a JOIN wf_run w ON w.id=a.run_id " +
            "WHERE w.run_no=? AND a.id=?", runNo, artifactId));
    }

    @GetMapping("/runs/{runNo}/budget")
    public Map<String, Object> runBudget(@PathVariable String runNo) {
        return ApiResponse.ok(one(
            "SELECT w.run_no AS runNo, t.limit_credit AS limitCredit, t.reserved_credit AS reservedCredit, " +
            "t.actual_credit AS actualCredit, t.brake_status AS brakeStatus, t.version " +
            "FROM budget_token t JOIN wf_run w ON w.id=t.run_id WHERE w.run_no=? AND t.is_deleted=0", runNo));
    }

    @GetMapping("/runs/{runNo}/gates")
    public Map<String, Object> runGates(@PathVariable String runNo) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT s.step_key AS stepKey, s.state, s.revision_no AS revisionNo " +
            "FROM wf_step s JOIN wf_run w ON w.id=s.run_id WHERE w.run_no=? AND s.is_gate=1 AND s.is_deleted=0 ORDER BY s.id", runNo));
    }

    @GetMapping("/runs/{runNo}/tasks")
    public Map<String, Object> runTasks(@PathVariable String runNo) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT g.id, g.shot_no AS shotNo, g.channel, g.provider, g.idempotency_key AS idempotencyKey, " +
            "g.submit_id AS submitId, g.est_credit AS estCredit, g.actual_credit AS actualCredit, g.status, g.create_time AS createTime " +
            "FROM gen_task g JOIN wf_run w ON w.id=g.run_id WHERE w.run_no=? AND g.is_deleted=0 ORDER BY g.id", runNo));
    }

    @GetMapping("/runs/{runNo}/checks")
    public Map<String, Object> runChecks(@PathVariable String runNo) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT ic.id, ss.shot_no AS shotNo, a.anchor_code AS anchor, ic.face_found AS faceFound, " +
            "ic.cos_sim AS cosSim, ic.vlm_verdict AS vlmVerdict, ic.passed, ic.create_time AS createTime " +
            "FROM identity_check ic JOIN shot_spec ss ON ss.id=ic.shot_id JOIN asset_anchor a ON a.id=ic.anchor_id " +
            "JOIN storyboard sb ON sb.id=ss.storyboard_id JOIN wf_run w ON w.id=sb.run_id WHERE w.run_no=? ORDER BY ic.id", runNo));
    }

    @GetMapping("/runs/{runNo}/summary")
    public Map<String, Object> runSummary(@PathVariable String runNo) {
        Map<String, Object> run = one("SELECT id, run_no AS runNo, project_id AS projectId, stage, status, " +
            "budget_credit AS budgetCredit, spent_credit AS spentCredit FROM wf_run WHERE run_no=?", runNo);
        if (run == null) return ApiResponse.ok(null);
        long id = ((Number) run.get("id")).longValue();
        Map<String, Object> out = new LinkedHashMap<>(run);
        out.put("steps", jdbc.queryForObject("SELECT COUNT(*) FROM wf_step WHERE run_id=? AND is_deleted=0", Integer.class, id));
        out.put("events", jdbc.queryForObject("SELECT COUNT(*) FROM wf_event WHERE run_id=?", Integer.class, id));
        out.put("artifacts", jdbc.queryForObject("SELECT COUNT(*) FROM artifact_version WHERE run_id=? AND is_deleted=0", Integer.class, id));
        out.put("tasks", jdbc.queryForObject("SELECT COUNT(*) FROM gen_task WHERE run_id=? AND is_deleted=0", Integer.class, id));
        return ApiResponse.ok(out);
    }

    @GetMapping("/runs/{runNo}/spend")
    public Map<String, Object> runSpend(@PathVariable String runNo) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT g.channel, COUNT(*) AS count, COALESCE(SUM(g.est_credit),0) AS est, COALESCE(SUM(g.actual_credit),0) AS actual " +
            "FROM gen_task g JOIN wf_run w ON w.id=g.run_id WHERE w.run_no=? AND g.is_deleted=0 GROUP BY g.channel", runNo));
    }

    @GetMapping("/runs/{runNo}/reconcile/history")
    public Map<String, Object> reconcileHistory(@PathVariable String runNo) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT r.id, r.est_total AS estTotal, r.actual_total AS actualTotal, r.diff, r.create_time AS createTime " +
            "FROM reconcile_record r JOIN wf_run w ON w.id=r.run_id WHERE w.run_no=? ORDER BY r.id DESC", runNo));
    }

    @GetMapping("/runs/status-summary")
    public Map<String, Object> runsByStatus() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT stage, status, COUNT(*) AS count FROM wf_run WHERE is_deleted=0" + AccessGuard.scope("project_id") + " GROUP BY stage, status ORDER BY stage, status"));
    }

    @GetMapping("/runs/recent")
    public Map<String, Object> recentRuns(@RequestParam(required = false) Integer limit) {
        int lim = (limit == null || limit <= 0) ? 20 : Math.min(limit, 200);
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT run_no AS runNo, project_id AS projectId, stage, status, budget_credit AS budgetCredit, " +
            "spent_credit AS spentCredit, create_time AS createTime FROM wf_run WHERE is_deleted=0" + AccessGuard.scope("project_id") + " ORDER BY id DESC LIMIT ?", lim));
    }

    // ---------- 项目 ----------

    @GetMapping("/projects/{projectId}")
    public Map<String, Object> project(@PathVariable long projectId) {
        return ApiResponse.ok(one(
            "SELECT id, name, topic, genre, target_sec AS targetSec, budget_credit AS budgetCredit, create_time AS createTime " +
            "FROM project WHERE id=? AND is_deleted=0", projectId));
    }

    @GetMapping("/projects/{projectId}/runs")
    public Map<String, Object> projectRuns(@PathVariable long projectId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT run_no AS runNo, stage, status, budget_credit AS budgetCredit, spent_credit AS spentCredit, create_time AS createTime " +
            "FROM wf_run WHERE project_id=? AND is_deleted=0 ORDER BY id DESC", projectId));
    }

    @GetMapping("/projects/{projectId}/assets")
    public Map<String, Object> projectAssets(@PathVariable long projectId, @RequestParam(required = false) String type) {
        String sql = "SELECT id, anchor_code AS anchorCode, anchor_type AS anchorType, lock_enabled AS lockEnabled, " +
            "spec_text AS specText FROM asset_anchor WHERE project_id=? AND is_deleted=0";
        return ApiResponse.ok((type == null || type.isBlank())
            ? jdbc.queryForList(sql + " ORDER BY id", projectId)
            : jdbc.queryForList(sql + " AND anchor_type=? ORDER BY id", projectId, type));
    }

    @GetMapping("/projects/{projectId}/storyboards")
    public Map<String, Object> projectStoryboards(@PathVariable long projectId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT s.id, s.episode_no AS episodeNo, s.target_sec AS targetSec, s.shot_count AS shotCount, " +
            "s.revision_no AS revisionNo, s.status, w.run_no AS runNo FROM storyboard s JOIN wf_run w ON w.id=s.run_id " +
            "WHERE w.project_id=? AND s.is_deleted=0 ORDER BY s.id DESC", projectId));
    }

    @GetMapping("/projects/{projectId}/budget")
    public Map<String, Object> projectBudget(@PathVariable long projectId) {
        return ApiResponse.ok(one(
            "SELECT ? AS projectId, COALESCE(SUM(t.limit_credit),0) AS limitCredit, COALESCE(SUM(t.reserved_credit),0) AS reservedCredit, " +
            "COALESCE(SUM(t.actual_credit),0) AS actualCredit FROM budget_token t JOIN wf_run w ON w.id=t.run_id " +
            "WHERE w.project_id=? AND t.is_deleted=0", projectId, projectId));
    }

    @GetMapping("/projects/{projectId}/stats")
    public Map<String, Object> projectStats(@PathVariable long projectId) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("projectId", projectId);
        out.put("runs", jdbc.queryForObject("SELECT COUNT(*) FROM wf_run WHERE project_id=? AND is_deleted=0", Integer.class, projectId));
        out.put("anchors", jdbc.queryForObject("SELECT COUNT(*) FROM asset_anchor WHERE project_id=? AND is_deleted=0", Integer.class, projectId));
        out.put("storyboards", jdbc.queryForObject("SELECT COUNT(*) FROM storyboard s JOIN wf_run w ON w.id=s.run_id WHERE w.project_id=? AND s.is_deleted=0", Integer.class, projectId));
        return ApiResponse.ok(out);
    }

    @GetMapping("/projects/{projectId}/storyboards/latest")
    public Map<String, Object> projectLatestStoryboard(@PathVariable long projectId) {
        return ApiResponse.ok(one(
            "SELECT s.id, s.episode_no AS episodeNo, s.target_sec AS targetSec, s.shot_count AS shotCount, " +
            "s.revision_no AS revisionNo, s.status, w.run_no AS runNo FROM storyboard s JOIN wf_run w ON w.id=s.run_id " +
            "WHERE w.project_id=? AND s.is_deleted=0 ORDER BY s.id DESC LIMIT 1", projectId));
    }

    // ---------- 分镜 / 镜头 / 判据 ----------

    @GetMapping("/storyboards/{storyboardId}")
    public Map<String, Object> storyboard(@PathVariable long storyboardId) {
        return ApiResponse.ok(one(
            "SELECT s.id, s.episode_no AS episodeNo, s.target_sec AS targetSec, s.shot_count AS shotCount, " +
            "s.revision_no AS revisionNo, s.status, w.run_no AS runNo FROM storyboard s JOIN wf_run w ON w.id=s.run_id WHERE s.id=?", storyboardId));
    }

    @GetMapping("/storyboards/{storyboardId}/shots")
    public Map<String, Object> storyboardShots(@PathVariable long storyboardId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT id, shot_no AS shotNo, shot_size AS shotSize, camera, movement, duration_sec AS durationSec, " +
            "gen_unit AS genUnit, spec_json AS spec FROM shot_spec WHERE storyboard_id=? AND is_deleted=0 ORDER BY shot_no", storyboardId));
    }

    @GetMapping("/storyboards/{storyboardId}/shots/{shotNo}")
    public Map<String, Object> storyboardShot(@PathVariable long storyboardId, @PathVariable int shotNo) {
        return ApiResponse.ok(one(
            "SELECT id, shot_no AS shotNo, shot_size AS shotSize, camera, movement, duration_sec AS durationSec, " +
            "gen_unit AS genUnit, spec_json AS spec FROM shot_spec WHERE storyboard_id=? AND shot_no=? AND is_deleted=0", storyboardId, shotNo));
    }

    @GetMapping("/storyboards/{storyboardId}/judge-results")
    public Map<String, Object> judgeResults(@PathVariable long storyboardId, @RequestParam(required = false) Boolean passed) {
        String sql = "SELECT jr.id, ss.shot_no AS shotNo, r.rule_code AS rule, r.scope, r.severity, jr.passed, jr.detail " +
            "FROM judge_result jr JOIN judge_rule r ON r.id=jr.rule_id LEFT JOIN shot_spec ss ON ss.id=jr.shot_id WHERE jr.storyboard_id=?";
        return ApiResponse.ok(passed == null
            ? jdbc.queryForList(sql + " ORDER BY ss.shot_no, r.id", storyboardId)
            : jdbc.queryForList(sql + " AND jr.passed=? ORDER BY ss.shot_no, r.id", storyboardId, passed ? 1 : 0));
    }

    @GetMapping("/storyboards/{storyboardId}/judge/blocking")
    public Map<String, Object> judgeBlocking(@PathVariable long storyboardId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT ss.shot_no AS shotNo, r.rule_code AS rule, r.scope, jr.detail FROM judge_result jr " +
            "JOIN judge_rule r ON r.id=jr.rule_id LEFT JOIN shot_spec ss ON ss.id=jr.shot_id " +
            "WHERE jr.storyboard_id=? AND jr.passed=0 AND r.severity='BLOCK' ORDER BY ss.shot_no, r.id", storyboardId));
    }

    @GetMapping("/storyboards/{storyboardId}/summary")
    public Map<String, Object> storyboardSummary(@PathVariable long storyboardId) {
        Map<String, Object> out = new LinkedHashMap<>();
        Integer total = jdbc.queryForObject("SELECT COUNT(*) FROM judge_result WHERE storyboard_id=?", Integer.class, storyboardId);
        Integer failed = jdbc.queryForObject("SELECT COUNT(*) FROM judge_result WHERE storyboard_id=? AND passed=0", Integer.class, storyboardId);
        Integer shots = jdbc.queryForObject("SELECT COUNT(*) FROM shot_spec WHERE storyboard_id=? AND is_deleted=0", Integer.class, storyboardId);
        out.put("storyboardId", storyboardId);
        out.put("shots", shots);
        out.put("judgeTotal", total);
        out.put("judgeFailed", failed);
        return ApiResponse.ok(out);
    }

    @GetMapping("/shot-specs")
    public Map<String, Object> shotSpecs(@RequestParam long storyboardId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT id, shot_no AS shotNo, shot_size AS shotSize, camera, movement, duration_sec AS durationSec, gen_unit AS genUnit " +
            "FROM shot_spec WHERE storyboard_id=? AND is_deleted=0 ORDER BY shot_no", storyboardId));
    }

    @GetMapping("/judge-results")
    public Map<String, Object> allJudgeResults(@RequestParam(required = false) Long storyboardId) {
        String sql = "SELECT jr.id, jr.storyboard_id AS storyboardId, ss.shot_no AS shotNo, r.rule_code AS rule, r.scope, r.severity, jr.passed, jr.detail " +
            "FROM judge_result jr JOIN judge_rule r ON r.id=jr.rule_id LEFT JOIN shot_spec ss ON ss.id=jr.shot_id";
        return ApiResponse.ok(storyboardId == null
            ? jdbc.queryForList(sql + " ORDER BY jr.id DESC")
            : jdbc.queryForList(sql + " WHERE jr.storyboard_id=? ORDER BY ss.shot_no, r.id", storyboardId));
    }

    @GetMapping("/shots/{shotId}")
    public Map<String, Object> shot(@PathVariable long shotId) {
        return ApiResponse.ok(one(
            "SELECT id, storyboard_id AS storyboardId, shot_no AS shotNo, shot_size AS shotSize, camera, movement, " +
            "duration_sec AS durationSec, gen_unit AS genUnit, spec_json AS spec FROM shot_spec WHERE id=? AND is_deleted=0", shotId));
    }

    @GetMapping("/shots/{shotId}/identity-checks")
    public Map<String, Object> shotChecks(@PathVariable long shotId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT ic.id, a.anchor_code AS anchor, ic.face_found AS faceFound, ic.cos_sim AS cosSim, " +
            "ic.vlm_verdict AS vlmVerdict, ic.passed, ic.create_time AS createTime " +
            "FROM identity_check ic JOIN asset_anchor a ON a.id=ic.anchor_id WHERE ic.shot_id=? ORDER BY ic.id", shotId));
    }

    @GetMapping("/shots/{shotId}/gen-tasks")
    public Map<String, Object> shotTasks(@PathVariable long shotId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT g.id, g.shot_no AS shotNo, g.channel, g.provider, g.status, g.est_credit AS estCredit, " +
            "g.actual_credit AS actualCredit, g.submit_id AS submitId FROM gen_task g " +
            "JOIN shot_spec ss ON ss.shot_no=g.shot_no WHERE ss.id=? ORDER BY g.id", shotId));
    }

    @GetMapping("/shots/{shotId}/props")
    public Map<String, Object> shotProps(@PathVariable long shotId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT pl.id, pl.shot_no AS shotNo, pa.anchor_code AS prop, pl.init_pos AS initPos, " +
            "ha.anchor_code AS holder, pl.end_state AS endState FROM prop_ledger pl " +
            "JOIN shot_spec ss ON ss.storyboard_id=pl.storyboard_id AND ss.shot_no=pl.shot_no " +
            "JOIN asset_anchor pa ON pa.id=pl.prop_anchor_id LEFT JOIN asset_anchor ha ON ha.id=pl.holder_anchor_id " +
            "WHERE ss.id=? AND pl.is_deleted=0 ORDER BY pl.id", shotId));
    }

    @GetMapping("/judge/summary")
    public Map<String, Object> judgeSummary() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT scope, severity, COUNT(*) AS count FROM judge_rule WHERE is_deleted=0 GROUP BY scope, severity ORDER BY scope, severity"));
    }

    @GetMapping("/judge/rules/{ruleId}")
    public Map<String, Object> judgeRule(@PathVariable long ruleId) {
        return ApiResponse.ok(one(
            "SELECT id, rule_code AS ruleCode, scope, severity, incident_ref AS incidentRef, fix_hint AS fixHint FROM judge_rule WHERE id=? AND is_deleted=0", ruleId));
    }

    @GetMapping("/judge/scopes")
    public Map<String, Object> judgeScopes() {
        return ApiResponse.ok(jdbc.queryForList("SELECT DISTINCT scope FROM judge_rule WHERE is_deleted=0 ORDER BY scope"));
    }

    @GetMapping("/judge/failed")
    public Map<String, Object> judgeFailed(@RequestParam(required = false) Long storyboardId) {
        String sql = "SELECT ss.shot_no AS shotNo, r.rule_code AS rule, r.severity, jr.detail FROM judge_result jr " +
            "JOIN judge_rule r ON r.id=jr.rule_id LEFT JOIN shot_spec ss ON ss.id=jr.shot_id " +
            "JOIN storyboard sb ON sb.id=jr.storyboard_id WHERE jr.passed=0";
        return ApiResponse.ok(storyboardId == null
            ? jdbc.queryForList(sql + " ORDER BY jr.id DESC LIMIT 200")
            : jdbc.queryForList(sql + " AND jr.storyboard_id=? ORDER BY ss.shot_no, r.id", storyboardId));
    }

    // ---------- 资产 ----------

    @GetMapping("/assets/anchors/{anchorId}")
    public Map<String, Object> anchor(@PathVariable long anchorId) {
        return ApiResponse.ok(one(
            "SELECT id, project_id AS projectId, anchor_code AS anchorCode, anchor_type AS anchorType, lock_enabled AS lockEnabled, " +
            "identity_lock AS identityLock, spec_text AS specText FROM asset_anchor WHERE id=? AND is_deleted=0", anchorId));
    }

    @GetMapping("/assets/anchors/{anchorId}/refs")
    public Map<String, Object> anchorRefs(@PathVariable long anchorId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT id, view, image_ref AS imageRef, provider_task_id AS providerTaskId FROM asset_ref_image WHERE anchor_id=? AND is_deleted=0 ORDER BY view", anchorId));
    }

    @GetMapping("/assets/anchors/{anchorId}/refs/{view}")
    public Map<String, Object> anchorRef(@PathVariable long anchorId, @PathVariable String view) {
        return ApiResponse.ok(one(
            "SELECT id, view, image_ref AS imageRef FROM asset_ref_image WHERE anchor_id=? AND view=? AND is_deleted=0", anchorId, view));
    }

    @GetMapping("/assets/anchors/{anchorId}/checks")
    public Map<String, Object> anchorChecks(@PathVariable long anchorId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT ic.id, ss.shot_no AS shotNo, ic.cos_sim AS cosSim, ic.vlm_verdict AS vlmVerdict, ic.passed, ic.create_time AS createTime " +
            "FROM identity_check ic JOIN shot_spec ss ON ss.id=ic.shot_id WHERE ic.anchor_id=? ORDER BY ic.id DESC", anchorId));
    }

    @GetMapping("/assets/anchors/{anchorId}/props")
    public Map<String, Object> anchorProps(@PathVariable long anchorId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT pl.id, pl.storyboard_id AS storyboardId, pl.shot_no AS shotNo, pl.init_pos AS initPos, pl.end_state AS endState " +
            "FROM prop_ledger pl WHERE pl.prop_anchor_id=? AND pl.is_deleted=0 ORDER BY pl.id", anchorId));
    }

    @GetMapping("/assets/anchors/{anchorId}/usage")
    public Map<String, Object> anchorUsage(@PathVariable long anchorId) {
        Map<String, Object> a = one("SELECT project_id FROM asset_anchor WHERE id=?", anchorId);
        if (a == null) return ApiResponse.ok(null);
        long projectId = ((Number) a.get("project_id")).longValue();
        Integer refs = jdbc.queryForObject("SELECT COUNT(*) FROM asset_ref_image WHERE anchor_id=? AND is_deleted=0", Integer.class, anchorId);
        Integer ledger = jdbc.queryForObject("SELECT COUNT(*) FROM prop_ledger WHERE prop_anchor_id=? AND is_deleted=0", Integer.class, anchorId);
        Integer checks = jdbc.queryForObject("SELECT COUNT(*) FROM identity_check WHERE anchor_id=?", Integer.class, anchorId);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("anchorId", anchorId);
        out.put("projectId", projectId);
        out.put("refs", refs);
        out.put("ledgerRows", ledger);
        out.put("checks", checks);
        return ApiResponse.ok(out);
    }

    @GetMapping("/assets/refs/{refId}")
    public Map<String, Object> ref(@PathVariable long refId) {
        return ApiResponse.ok(one(
            "SELECT r.id, r.anchor_id AS anchorId, a.anchor_code AS anchorCode, r.view, r.image_ref AS imageRef, r.is_deleted " +
            "FROM asset_ref_image r JOIN asset_anchor a ON a.id=r.anchor_id WHERE r.id=?", refId));
    }

    @GetMapping("/assets/search")
    public Map<String, Object> assetSearch(@RequestParam(required = false) String q, @RequestParam(required = false) Long projectId) {
        String like = "%" + (q == null ? "" : q) + "%";
        String sql = "SELECT id, project_id AS projectId, anchor_code AS anchorCode, anchor_type AS anchorType, spec_text AS specText " +
            "FROM asset_anchor WHERE is_deleted=0 AND (anchor_code LIKE ? OR spec_text LIKE ?)";
        return ApiResponse.ok(projectId == null
            ? jdbc.queryForList(sql + " ORDER BY id LIMIT 100", like, like)
            : jdbc.queryForList(sql + " AND project_id=? ORDER BY id LIMIT 100", like, like, projectId));
    }

    @GetMapping("/props/ledger")
    public Map<String, Object> propLedger(@RequestParam long storyboardId, @RequestParam(required = false) String propAnchor) {
        String sql = "SELECT pl.id, pl.shot_no AS shotNo, pa.anchor_code AS prop, pl.init_pos AS initPos, " +
            "ha.anchor_code AS holder, pl.end_state AS endState FROM prop_ledger pl JOIN asset_anchor pa ON pa.id=pl.prop_anchor_id " +
            "LEFT JOIN asset_anchor ha ON ha.id=pl.holder_anchor_id WHERE pl.storyboard_id=? AND pl.is_deleted=0";
        return ApiResponse.ok((propAnchor == null || propAnchor.isBlank())
            ? jdbc.queryForList(sql + " ORDER BY pl.shot_no, pa.anchor_code", storyboardId)
            : jdbc.queryForList(sql + " AND pa.anchor_code=? ORDER BY pl.shot_no", storyboardId, propAnchor));
    }

    @GetMapping("/assets/types")
    public Map<String, Object> assetTypes() {
        return ApiResponse.ok(jdbc.queryForList("SELECT anchor_type AS anchorType, COUNT(*) AS count FROM asset_anchor WHERE is_deleted=0 GROUP BY anchor_type"));
    }

    @GetMapping("/assets/anchor-count")
    public Map<String, Object> anchorCount(@RequestParam(required = false) Long projectId) {
        return ApiResponse.ok(projectId == null
            ? jdbc.queryForObject("SELECT COUNT(*) FROM asset_anchor WHERE is_deleted=0", Integer.class)
            : jdbc.queryForObject("SELECT COUNT(*) FROM asset_anchor WHERE project_id=? AND is_deleted=0", Integer.class, projectId));
    }

    // ---------- 价格 / 预算 / 媒体 ----------

    @GetMapping("/prices")
    public Map<String, Object> prices(@RequestParam(required = false) String channel) {
        String sql = "SELECT id, provider, channel, unit, credit_per_unit AS creditPerUnit, effective_from AS effectiveFrom FROM price_table WHERE is_deleted=0";
        return ApiResponse.ok((channel == null || channel.isBlank())
            ? jdbc.queryForList(sql + " ORDER BY id")
            : jdbc.queryForList(sql + " AND channel=? ORDER BY id", channel));
    }

    @GetMapping("/prices/{priceId}")
    public Map<String, Object> price(@PathVariable long priceId) {
        return ApiResponse.ok(one(
            "SELECT id, provider, channel, unit, credit_per_unit AS creditPerUnit, effective_from AS effectiveFrom FROM price_table WHERE id=? AND is_deleted=0", priceId));
    }

    @GetMapping("/prices/current")
    public Map<String, Object> currentPrices() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT p.provider, p.channel, p.unit, p.credit_per_unit AS creditPerUnit, p.effective_from AS effectiveFrom " +
            "FROM price_table p WHERE p.is_deleted=0 AND p.effective_from=(SELECT MAX(q.effective_from) FROM price_table q WHERE q.provider=p.provider AND q.channel=p.channel AND q.is_deleted=0) ORDER BY p.channel, p.provider"));
    }

    @GetMapping("/prices/summary")
    public Map<String, Object> priceSummary() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT channel, COUNT(*) AS providers, MIN(credit_per_unit) AS minPrice, MAX(credit_per_unit) AS maxPrice FROM price_table WHERE is_deleted=0 GROUP BY channel"));
    }

    @GetMapping("/budget/tokens/{tokenId}")
    public Map<String, Object> token(@PathVariable long tokenId) {
        return ApiResponse.ok(one(
            "SELECT t.id, w.run_no AS runNo, t.limit_credit AS limitCredit, t.reserved_credit AS reservedCredit, " +
            "t.actual_credit AS actualCredit, t.brake_status AS brakeStatus, t.version FROM budget_token t JOIN wf_run w ON w.id=t.run_id WHERE t.id=?", tokenId));
    }

    @GetMapping("/budget/summary")
    public Map<String, Object> budgetSummary(@RequestParam(required = false) Long projectId) {
        String sql = "SELECT COUNT(*) AS tokens, COALESCE(SUM(t.limit_credit),0) AS limitCredit, COALESCE(SUM(t.reserved_credit),0) AS reservedCredit, " +
            "COALESCE(SUM(t.actual_credit),0) AS actualCredit, COALESCE(SUM(CASE WHEN t.brake_status='BRAKED' THEN 1 ELSE 0 END),0) AS braked " +
            "FROM budget_token t JOIN wf_run w ON w.id=t.run_id WHERE t.is_deleted=0";
        return ApiResponse.ok(projectId == null
            ? one(sql)
            : one(sql + " AND w.project_id=?", projectId));
    }

    @GetMapping("/budget/braked")
    public Map<String, Object> brakedTokens() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT t.id, w.run_no AS runNo, t.limit_credit AS limitCredit, t.reserved_credit AS reservedCredit, t.actual_credit AS actualCredit " +
            "FROM budget_token t JOIN wf_run w ON w.id=t.run_id WHERE t.is_deleted=0 AND t.brake_status='BRAKED' ORDER BY t.id DESC"));
    }

    @GetMapping("/media/tasks")
    public Map<String, Object> mediaTasks(@RequestParam(required = false) String channel, @RequestParam(required = false) String status) {
        String sql = "SELECT g.id, w.run_no AS runNo, g.shot_no AS shotNo, g.channel, g.provider, g.status, " +
            "g.est_credit AS estCredit, g.actual_credit AS actualCredit FROM gen_task g JOIN wf_run w ON w.id=g.run_id WHERE g.is_deleted=0";
        List<Object> args = new ArrayList<>();
        if (channel != null && !channel.isBlank()) { sql += " AND g.channel=?"; args.add(channel); }
        if (status != null && !status.isBlank()) { sql += " AND g.status=?"; args.add(status); }
        sql += " ORDER BY g.id DESC LIMIT 200";
        return ApiResponse.ok(jdbc.queryForList(sql, args.toArray()));
    }

    @GetMapping("/media/tasks/{taskId}")
    public Map<String, Object> mediaTask(@PathVariable long taskId) {
        return ApiResponse.ok(one(
            "SELECT g.id, w.run_no AS runNo, g.shot_no AS shotNo, g.channel, g.provider, g.status, g.submit_id AS submitId, " +
            "g.idempotency_key AS idempotencyKey, g.est_credit AS estCredit, g.actual_credit AS actualCredit, g.create_time AS createTime " +
            "FROM gen_task g JOIN wf_run w ON w.id=g.run_id WHERE g.id=?", taskId));
    }

    @GetMapping("/media/channels")
    public Map<String, Object> mediaChannels() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT channel, provider, COUNT(*) AS tasks, COALESCE(SUM(est_credit),0) AS est, COALESCE(SUM(actual_credit),0) AS actual " +
            "FROM gen_task WHERE is_deleted=0 GROUP BY channel, provider ORDER BY channel"));
    }

    @GetMapping("/runs/{runNo}/media/ledger")
    public Map<String, Object> mediaLedger(@PathVariable String runNo) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT g.shot_no AS shotNo, g.channel, g.submit_id AS submitId, g.status, g.est_credit AS estCredit, g.actual_credit AS actualCredit " +
            "FROM gen_task g JOIN wf_run w ON w.id=g.run_id WHERE w.run_no=? AND g.is_deleted=0 ORDER BY g.shot_no, g.channel", runNo));
    }

    @GetMapping("/runs/{runNo}/media/estimate")
    public Map<String, Object> mediaEstimateGet(@PathVariable String runNo) {
        return ApiResponse.ok(one("SELECT t.limit_credit - t.reserved_credit - t.actual_credit AS available FROM budget_token t JOIN wf_run w ON w.id=t.run_id WHERE w.run_no=? AND t.is_deleted=0", runNo));
    }

    @GetMapping("/runs/{runNo}/media/reconcile")
    public Map<String, Object> mediaReconcile(@PathVariable String runNo) {
        return ApiResponse.ok(one("SELECT r.est_total AS estTotal, r.actual_total AS actualTotal, r.diff, r.diff_detail AS diffDetail FROM reconcile_record r JOIN wf_run w ON w.id=r.run_id WHERE w.run_no=?", runNo));
    }

    @GetMapping("/runs/{runNo}/media/quality")
    public Map<String, Object> mediaQuality(@PathVariable String runNo, @RequestParam(required = false) Integer shotNo) {
        Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM gen_task g JOIN wf_run w ON w.id=g.run_id WHERE w.run_no=? AND g.channel IN ('IMAGE','VIDEO','AUDIO')", Integer.class, runNo);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runNo", runNo);
        out.put("shotNo", shotNo);
        out.put("mediaTaskCount", n);
        out.put("note", "画质/语音质量门见 POST /api/shots/{shotId}/quality-check");
        return ApiResponse.ok(out);
    }

    @GetMapping("/media/providers")
    public Map<String, Object> mediaProviders() {
        return ApiResponse.ok(jdbc.queryForList("SELECT provider, channel, unit, credit_per_unit AS creditPerUnit FROM price_table WHERE is_deleted=0 ORDER BY provider"));
    }

    @GetMapping("/media/tasks/stats")
    public Map<String, Object> mediaTaskStats() {
        return ApiResponse.ok(jdbc.queryForList("SELECT status, COUNT(*) AS count FROM gen_task WHERE is_deleted=0 GROUP BY status"));
    }

    @GetMapping("/media/tasks/failed")
    public Map<String, Object> mediaFailedTasks() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT g.id, w.run_no AS runNo, g.shot_no AS shotNo, g.channel, g.status, g.est_credit AS estCredit FROM gen_task g " +
            "JOIN wf_run w ON w.id=g.run_id WHERE g.is_deleted=0 AND g.status NOT IN ('SUCCEEDED','PENDING','RUNNING') ORDER BY g.id DESC LIMIT 100"));
    }

    @GetMapping("/runs/{runNo}/media/progress")
    public Map<String, Object> mediaProgress(@PathVariable String runNo) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT g.status, COUNT(*) AS count FROM gen_task g JOIN wf_run w ON w.id=g.run_id WHERE w.run_no=? AND g.is_deleted=0 GROUP BY g.status", runNo));
    }

    // ---------- 评测 ----------

    @GetMapping("/evals/suites/{suiteId}")
    public Map<String, Object> suite(@PathVariable long suiteId) {
        return ApiResponse.ok(one(
            "SELECT id, suite_code AS suiteCode, agent_name AS agentName, version, case_count AS caseCount, error_taxonomy AS errorTaxonomy " +
            "FROM eval_suite WHERE id=? AND is_deleted=0", suiteId));
    }

    @GetMapping("/evals/suites/{suiteId}/cases")
    public Map<String, Object> suiteCases(@PathVariable long suiteId, @RequestParam(required = false) String split) {
        String sql = "SELECT id, case_code AS caseCode, polarity, split, input_json AS input, expect_json AS expect FROM eval_case WHERE suite_id=? AND is_deleted=0";
        return ApiResponse.ok((split == null || split.isBlank())
            ? jdbc.queryForList(sql + " ORDER BY id", suiteId)
            : jdbc.queryForList(sql + " AND split=? ORDER BY id", suiteId, split));
    }

    @GetMapping("/evals/suites/{suiteId}/summary")
    public Map<String, Object> suiteSummary(@PathVariable long suiteId) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("suiteId", suiteId);
        out.put("cases", jdbc.queryForObject("SELECT COUNT(*) FROM eval_case WHERE suite_id=? AND is_deleted=0", Integer.class, suiteId));
        out.put("dev", jdbc.queryForObject("SELECT COUNT(*) FROM eval_case WHERE suite_id=? AND is_deleted=0 AND split='DEV'", Integer.class, suiteId));
        out.put("holdout", jdbc.queryForObject("SELECT COUNT(*) FROM eval_case WHERE suite_id=? AND is_deleted=0 AND split='HOLDOUT'", Integer.class, suiteId));
        out.put("runs", jdbc.queryForObject("SELECT COUNT(*) FROM eval_run WHERE suite_id=? AND is_deleted=0", Integer.class, suiteId));
        return ApiResponse.ok(out);
    }

    @GetMapping("/evals/runs")
    public Map<String, Object> evalRuns(@RequestParam(required = false) Long suiteId) {
        String sql = "SELECT e.id, s.suite_code AS suiteCode, e.split, e.prompt_fp AS promptFp, e.model, e.pass_rate AS passRate, " +
            "e.verdict, e.baseline_run_id AS baselineRunId, e.create_time AS createTime FROM eval_run e JOIN eval_suite s ON s.id=e.suite_id WHERE e.is_deleted=0";
        return ApiResponse.ok(suiteId == null
            ? jdbc.queryForList(sql + " ORDER BY e.id DESC LIMIT 100")
            : jdbc.queryForList(sql + " AND e.suite_id=? ORDER BY e.id DESC", suiteId));
    }

    @GetMapping("/evals/runs/{evalRunId}")
    public Map<String, Object> evalRun(@PathVariable long evalRunId) {
        return ApiResponse.ok(one(
            "SELECT e.id, s.suite_code AS suiteCode, e.split, e.prompt_fp AS promptFp, e.model, e.pass_rate AS passRate, " +
            "e.verdict, e.baseline_run_id AS baselineRunId, e.create_time AS createTime FROM eval_run e JOIN eval_suite s ON s.id=e.suite_id WHERE e.id=?", evalRunId));
    }

    @GetMapping("/evals/runs/{evalRunId}/results")
    public Map<String, Object> evalResults(@PathVariable long evalRunId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT r.id, c.case_code AS caseCode, c.polarity, c.split, r.mech_verdict AS mechVerdict, r.judge_score AS judgeScore, r.passed, r.raw_output AS rawOutput " +
            "FROM eval_result r JOIN eval_case c ON c.id=r.case_id WHERE r.eval_run_id=? ORDER BY r.id", evalRunId));
    }

    @GetMapping("/evals/runs/{evalRunId}/failed")
    public Map<String, Object> evalFailed(@PathVariable long evalRunId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT c.case_code AS caseCode, c.polarity, r.mech_verdict AS mechVerdict, r.judge_score AS judgeScore " +
            "FROM eval_result r JOIN eval_case c ON c.id=r.case_id WHERE r.eval_run_id=? AND r.passed=0 ORDER BY r.id", evalRunId));
    }

    @GetMapping("/evals/stats")
    public Map<String, Object> evalStats() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT e.verdict, COUNT(*) AS runs, ROUND(AVG(e.pass_rate),4) AS avgPassRate FROM eval_run e WHERE e.is_deleted=0 GROUP BY e.verdict"));
    }

    @GetMapping("/evals/latest")
    public Map<String, Object> evalLatest() {
        return ApiResponse.ok(one(
            "SELECT e.id, s.suite_code AS suiteCode, e.split, e.pass_rate AS passRate, e.verdict, e.create_time AS createTime " +
            "FROM eval_run e JOIN eval_suite s ON s.id=e.suite_id ORDER BY e.id DESC LIMIT 1"));
    }

    @GetMapping("/evals/cases/{caseId}")
    public Map<String, Object> evalCase(@PathVariable long caseId) {
        return ApiResponse.ok(one(
            "SELECT id, suite_id AS suiteId, case_code AS caseCode, polarity, split, input_json AS input, expect_json AS expect FROM eval_case WHERE id=?", caseId));
    }

    @GetMapping("/evals/cases")
    public Map<String, Object> evalCases(@RequestParam(required = false) String polarity, @RequestParam(required = false) String split) {
        String sql = "SELECT c.id, s.suite_code AS suiteCode, c.case_code AS caseCode, c.polarity, c.split FROM eval_case c JOIN eval_suite s ON s.id=c.suite_id WHERE c.is_deleted=0";
        List<Object> args = new ArrayList<>();
        if (polarity != null && !polarity.isBlank()) { sql += " AND c.polarity=?"; args.add(polarity); }
        if (split != null && !split.isBlank()) { sql += " AND c.split=?"; args.add(split); }
        sql += " ORDER BY c.id";
        return ApiResponse.ok(jdbc.queryForList(sql, args.toArray()));
    }

    @GetMapping("/evals/runs/{evalRunId}/summary")
    public Map<String, Object> evalRunSummary(@PathVariable long evalRunId) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("evalRunId", evalRunId);
        out.put("results", jdbc.queryForObject("SELECT COUNT(*) FROM eval_result WHERE eval_run_id=?", Integer.class, evalRunId));
        out.put("failed", jdbc.queryForObject("SELECT COUNT(*) FROM eval_result WHERE eval_run_id=? AND passed=0", Integer.class, evalRunId));
        out.put("passed", jdbc.queryForObject("SELECT COUNT(*) FROM eval_result WHERE eval_run_id=? AND passed=1", Integer.class, evalRunId));
        return ApiResponse.ok(out);
    }

    // ---------- 规则块 / 装配 / 绑定 ----------

    @GetMapping("/skills/bindings")
    public Map<String, Object> bindings(@RequestParam(required = false) String taskType) {
        String sql = "SELECT t.id, t.task_type AS taskType, b.block_code AS blockCode, b.domain, b.priority, t.required, t.budget_chars AS budgetChars " +
            "FROM task_type_binding t JOIN skill_block b ON b.id=t.block_id WHERE t.is_deleted=0 AND b.is_deleted=0";
        return ApiResponse.ok((taskType == null || taskType.isBlank())
            ? jdbc.queryForList(sql + " ORDER BY t.task_type, b.priority, b.id")
            : jdbc.queryForList(sql + " AND t.task_type=? ORDER BY b.priority, b.id", taskType));
    }

    @GetMapping("/skills/bindings/{taskType}")
    public Map<String, Object> bindingsOf(@PathVariable String taskType) {
        return bindings(taskType);
    }

    @GetMapping("/skills/task-types")
    public Map<String, Object> taskTypes() {
        return ApiResponse.ok(jdbc.queryForList("SELECT DISTINCT task_type AS taskType FROM task_type_binding WHERE is_deleted=0 ORDER BY task_type"));
    }

    @GetMapping("/skills/blocks/{blockCode}/file")
    public Map<String, Object> blockFile(@PathVariable String blockCode) {
        Map<String, Object> row = one("SELECT block_code AS blockCode, file_path AS filePath, content_fp AS contentFp, char_len AS charLen FROM skill_block WHERE block_code=? AND is_deleted=0", blockCode);
        return ApiResponse.ok(row);
    }

    @GetMapping("/skills/assembly-logs")
    public Map<String, Object> assemblyLogs(@RequestParam(required = false) Integer limit) {
        int lim = (limit == null || limit <= 0) ? 100 : Math.min(limit, 500);
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT id, task_id AS taskId, task_type AS taskType, included, trimmed, total_chars AS totalChars, prompt_fp AS promptFp, create_time AS createTime " +
            "FROM assembly_log ORDER BY id DESC LIMIT ?", lim));
    }

    @GetMapping("/skills/assembly-logs/{taskId}")
    public Map<String, Object> assemblyLog(@PathVariable String taskId) {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT id, task_id AS taskId, task_type AS taskType, included, trimmed, total_chars AS totalChars, prompt_fp AS promptFp, create_time AS createTime " +
            "FROM assembly_log WHERE task_id=? ORDER BY id DESC", taskId));
    }

    @GetMapping("/skills/assembly-logs/latest")
    public Map<String, Object> latestAssemblyLog() {
        return ApiResponse.ok(one(
            "SELECT id, task_id AS taskId, task_type AS taskType, included, trimmed, total_chars AS totalChars, prompt_fp AS promptFp, create_time AS createTime FROM assembly_log ORDER BY id DESC LIMIT 1"));
    }

    @GetMapping("/skills/stats")
    public Map<String, Object> skillStats() {
        return ApiResponse.ok(one(
            "SELECT COUNT(*) AS blocks, COALESCE(SUM(char_len),0) AS totalChars FROM skill_block WHERE is_deleted=0"));
    }

    @GetMapping("/skills/domains")
    public Map<String, Object> skillDomains() {
        return ApiResponse.ok(jdbc.queryForList("SELECT domain, COUNT(*) AS count FROM skill_block WHERE is_deleted=0 GROUP BY domain ORDER BY domain"));
    }

    @GetMapping("/skills/levels")
    public Map<String, Object> skillLevels() {
        return ApiResponse.ok(jdbc.queryForList("SELECT level, COUNT(*) AS count FROM skill_block WHERE is_deleted=0 GROUP BY level ORDER BY level"));
    }

    @GetMapping("/skills/block-count")
    public Map<String, Object> skillBlockCount() {
        return ApiResponse.ok(jdbc.queryForObject("SELECT COUNT(*) FROM skill_block WHERE is_deleted=0", Integer.class));
    }

    // ---------- 审计 / 用户 ----------

    @GetMapping("/audit/summary")
    public Map<String, Object> auditSummary() {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runs", jdbc.queryForObject("SELECT COUNT(*) FROM wf_run WHERE is_deleted=0", Integer.class));
        out.put("events", jdbc.queryForObject("SELECT COUNT(*) FROM wf_event", Integer.class));
        out.put("artifacts", jdbc.queryForObject("SELECT COUNT(*) FROM artifact_version WHERE is_deleted=0", Integer.class));
        out.put("assemblyLogs", jdbc.queryForObject("SELECT COUNT(*) FROM assembly_log", Integer.class));
        return ApiResponse.ok(out);
    }

    @GetMapping("/audit/events")
    public Map<String, Object> auditEvents(@RequestParam(required = false) String runNo) {
        return events(runNo != null && !runNo.isBlank() ? runNo : "", null);
    }

    @GetMapping("/users")
    public Map<String, Object> users() {
        return ApiResponse.ok(jdbc.queryForList("SELECT id, username, role, create_time AS createTime FROM app_user WHERE is_deleted=0 ORDER BY id"));
    }

    @GetMapping("/users/{userId}")
    public Map<String, Object> user(@PathVariable long userId) {
        return ApiResponse.ok(one("SELECT id, username, role, create_time AS createTime FROM app_user WHERE id=? AND is_deleted=0", userId));
    }

    @PostMapping("/users")
    public Map<String, Object> createUser(@RequestBody Map<String, Object> body,
                                          jakarta.servlet.http.HttpServletRequest request) {
        access.requireAdmin(request);
        String username = (String) body.get("username");
        String apiKey = (String) body.get("apiKey");
        if (username == null || username.isBlank() || apiKey == null || apiKey.isBlank()) {
            throw new IllegalArgumentException("username 与 apiKey 必填");
        }
        String role = (String) body.getOrDefault("role", "USER");
        if (!role.equals("USER") && !role.equals("ADMIN")) throw new IllegalArgumentException("role 仅 USER/ADMIN");
        jdbc.update("INSERT INTO app_user (username, api_key, role) VALUES (?,?,?)", username, apiKey, role);
        Long id = jdbc.queryForObject("SELECT last_insert_rowid()", Long.class);
        return ApiResponse.ok(Map.of("id", id, "username", username, "role", role));
    }

    @GetMapping("/flow/stages")
    public Map<String, Object> flowStages() {
        return ApiResponse.ok(jdbc.queryForList(
            "SELECT stage, COUNT(*) AS runs, COALESCE(SUM(spent_credit),0) AS spent FROM wf_run WHERE is_deleted=0" + AccessGuard.scope("project_id") + " GROUP BY stage ORDER BY stage"));
    }
}
