package com.huanmu.control.api;

import com.huanmu.control.dag.DagTemplates;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * T6 前端工程化配套只读端点（一期 19 API 之外的 6 个 GET，不改写任何状态）：
 * 运行列表 / 锚点列表 / 评测套列表 / 规则块列表 / 预算令牌 / 流程模板。
 * 17 路由工作台（studio-web）每页都有真实数据来源；契约见 ReadEndpointsTest。
 */
@RestController
@RequestMapping("/api")
public class ReadController {

    private final JdbcTemplate jdbc;

    public ReadController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @GetMapping("/runs")
    public Map<String, Object> listRuns(@RequestParam(required = false) Long projectId) {
        String sql = "SELECT run_no AS runNo, project_id AS projectId, stage, status, " +
            "budget_credit AS budgetCredit, spent_credit AS spentCredit, create_time AS createTime " +
            "FROM wf_run WHERE is_deleted=0" + AccessGuard.scope("project_id");
        List<Map<String, Object>> rows = projectId == null
            ? jdbc.queryForList(sql + " ORDER BY id DESC")
            : jdbc.queryForList(sql + " AND project_id=? ORDER BY id DESC", projectId);
        return ApiResponse.ok(rows);
    }

    @GetMapping("/assets/anchors")
    public Map<String, Object> listAnchors(@RequestParam(required = false) Long projectId) {
        String sql = "SELECT a.id, a.project_id AS projectId, a.anchor_code AS anchorCode, a.anchor_type AS anchorType, " +
            "a.identity_lock AS identityLock, a.lock_enabled AS lockEnabled, a.spec_text AS specText, " +
            "(SELECT COUNT(*) FROM asset_ref_image r WHERE r.anchor_id=a.id AND r.is_deleted=0) AS refCount " +
            "FROM asset_anchor a WHERE a.is_deleted=0" + AccessGuard.scope("a.project_id");
        List<Map<String, Object>> rows = projectId == null
            ? jdbc.queryForList(sql + " ORDER BY a.id")
            : jdbc.queryForList(sql + " AND a.project_id=? ORDER BY a.id", projectId);
        return ApiResponse.ok(rows);
    }

    @GetMapping("/evals/suites")
    public Map<String, Object> listSuites() {
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT s.id, s.suite_code AS suiteCode, s.agent_name AS agentName, s.version, s.case_count AS caseCount, " +
            "(SELECT COUNT(*) FROM eval_case c WHERE c.suite_id=s.id AND c.split='DEV' AND c.is_deleted=0) AS devCount, " +
            "(SELECT COUNT(*) FROM eval_case c WHERE c.suite_id=s.id AND c.split='HOLDOUT' AND c.is_deleted=0) AS holdoutCount " +
            "FROM eval_suite s WHERE s.is_deleted=0 ORDER BY s.id");
        return ApiResponse.ok(rows);
    }

    @GetMapping("/skills/blocks")
    public Map<String, Object> listBlocks() {
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT b.block_code AS blockCode, b.level, b.domain, b.priority, b.char_len AS charLen, " +
            "b.file_path AS filePath, b.content_fp AS contentFp, m.source, m.license, " +
            "m.applies_to AS appliesTo, m.invalid_when AS invalidWhen " +
            "FROM skill_block b LEFT JOIN skill_block_meta m ON m.block_id=b.id AND m.is_deleted=0 " +
            "WHERE b.is_deleted=0 ORDER BY b.priority, b.id");
        return ApiResponse.ok(rows);
    }

    @GetMapping("/budget/tokens")
    public Map<String, Object> listTokens(@RequestParam(required = false) String runNo,
                                          @RequestParam(required = false) Long projectId) {
        StringBuilder sql = new StringBuilder(
            "SELECT w.run_no AS runNo, w.project_id AS projectId, t.limit_credit AS limitCredit, " +
            "t.reserved_credit AS reservedCredit, t.actual_credit AS actualCredit, t.brake_status AS brakeStatus, t.version " +
            "FROM budget_token t JOIN wf_run w ON w.id=t.run_id WHERE t.is_deleted=0");
        List<Object> args = new ArrayList<>();
        sql.append(AccessGuard.scope("w.project_id"));
        if (runNo != null) { sql.append(" AND w.run_no=?"); args.add(runNo); }
        if (projectId != null) { sql.append(" AND w.project_id=?"); args.add(projectId); }
        sql.append(" ORDER BY t.id DESC");
        return ApiResponse.ok(jdbc.queryForList(sql.toString(), args.toArray()));
    }

    @GetMapping("/storyboards")
    public Map<String, Object> listStoryboards(@RequestParam(required = false) String runNo) {
        String sql = "SELECT s.id, s.episode_no AS episodeNo, s.target_sec AS targetSec, s.shot_count AS shotCount, " +
            "s.revision_no AS revisionNo, s.status, w.run_no AS runNo " +
            "FROM storyboard s JOIN wf_run w ON w.id=s.run_id WHERE s.is_deleted=0" + AccessGuard.scope("w.project_id");
        List<Map<String, Object>> rows = runNo == null
            ? jdbc.queryForList(sql + " ORDER BY s.id DESC")
            : jdbc.queryForList(sql + " AND w.run_no=? ORDER BY s.id DESC", runNo);
        return ApiResponse.ok(rows);
    }

    @GetMapping("/judge/rules")
    public Map<String, Object> listJudgeRules(@RequestParam(required = false) String scope) {
        String sql = "SELECT id, rule_code AS ruleCode, scope, severity, incident_ref AS incidentRef, fix_hint AS fixHint " +
            "FROM judge_rule WHERE is_deleted=0";
        List<Map<String, Object>> rows = scope == null
            ? jdbc.queryForList(sql + " ORDER BY id")
            : jdbc.queryForList(sql + " AND scope=? ORDER BY id", scope);
        return ApiResponse.ok(rows);
    }

    @GetMapping("/flow/templates")
    public Map<String, Object> flowTemplates() {
        List<Map<String, Object>> out = new ArrayList<>();
        for (String stage : List.of("MARKET", "STORY", "BOARD", "MEDIA")) {
            List<Map<String, Object>> steps = new ArrayList<>();
            for (DagTemplates.StepDef d : DagTemplates.of(stage)) {
                Map<String, Object> s = new LinkedHashMap<>();
                s.put("stepKey", d.stepKey());
                s.put("taskType", d.taskType());
                s.put("isGate", d.isGate());
                steps.add(s);
            }
            Map<String, Object> t = new LinkedHashMap<>();
            t.put("stage", stage);
            t.put("steps", steps);
            t.put("gateCount", DagTemplates.gateCount(stage));
            out.add(t);
        }
        return ApiResponse.ok(out);
    }
}