package com.huanmu.control.eval;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.huanmu.control.agent.AgentClient;
import com.huanmu.control.engine.CanonicalJson;
import com.huanmu.control.engine.IdempotencyKeys;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * R6-1/2/3/4 EvalOps：派发 eval.case 机判 → NA 走 eval.judge（mock，DeepSeek-R1 预留）→
 * 原始回答留档 eval_result.raw_output → 与基线逐条 diff → 回归门 PASS/BLOCK。
 * 单写者：评测结果只由本服务（控制面）落库；Python 只算不写。
 */
@Service
public class EvalService {

    private final JdbcTemplate jdbc;
    private final AgentClient agent;

    public EvalService(JdbcTemplate jdbc, AgentClient agent) {
        this.jdbc = jdbc;
        this.agent = agent;
    }

    public Map<String, Object> runSuite(String suiteCode, String split, Long baselineRunId) {
        Map<String, Object> suite = jdbc.queryForMap(
            "SELECT * FROM eval_suite WHERE suite_code=? AND is_deleted=0 ORDER BY version DESC LIMIT 1", suiteCode);
        long suiteId = ((Number) suite.get("id")).longValue();
        String sp = split == null || split.isBlank() ? "ALL" : split;
        List<Map<String, Object>> cases = jdbc.queryForList(
            "SELECT * FROM eval_case WHERE suite_id=? AND is_deleted=0" + ("ALL".equals(sp) ? "" : " AND split=?") + " ORDER BY id",
            "ALL".equals(sp) ? new Object[]{suiteId} : new Object[]{suiteId, sp});
        if (cases.isEmpty()) throw new IllegalArgumentException("套件无用例: " + suiteCode + "/" + sp);

        Long baseline = baselineRunId;
        if (baseline == null) {
            List<Long> prev = jdbc.queryForList(
                "SELECT id FROM eval_run WHERE suite_id=? AND split=? AND is_deleted=0 ORDER BY id DESC LIMIT 1",
                Long.class, suiteId, sp);
            baseline = prev.isEmpty() ? null : prev.get(0);
        }
        String promptFp = assemblyFp(suiteCode);
        jdbc.update("INSERT INTO eval_run (suite_id, split, prompt_fp, model, baseline_run_id, verdict) VALUES (?,?,?,?,?,'PASS')",
            suiteId, sp, promptFp, "mock-judge-v1", baseline);
        long runId = jdbc.queryForObject("SELECT last_insert_rowid()", Long.class);

        List<String> regressions = new ArrayList<>();
        int passedCount = 0;
        for (Map<String, Object> c : cases) {
            long caseId = ((Number) c.get("id")).longValue();
            String code = (String) c.get("case_code");
            JsonNode answer = dispatch("eval.case", runId, code, casePayload(c));
            String mech = answer.path("mechVerdict").asText();
            JsonNode raw = answer.path("raw");
            Double score = null;
            boolean passed;
            if ("NA".equals(mech)) {
                ObjectNode jp = casePayload(c);
                jp.set("raw", raw);
                JsonNode j = dispatch("eval.judge", runId, code + "-judge", jp);
                score = j.path("score").asDouble();
                passed = j.path("passed").asBoolean();
            } else {
                passed = "PASS".equals(mech);
            }
            if (passed) passedCount++;
            jdbc.update("INSERT INTO eval_result (eval_run_id, case_id, mech_verdict, judge_score, raw_output, passed) VALUES (?,?,?,?,?,?)",
                runId, caseId, mech, score, CanonicalJson.write(Map.of("answer", answer, "caseCode", code)), passed ? 1 : 0);
            if (baseline != null) {
                Integer bp = jdbc.queryForObject(
                    "SELECT passed FROM eval_result WHERE eval_run_id=? AND case_id=?", Integer.class, baseline, caseId);
                if (bp != null && bp == 1 && !passed) regressions.add(code);
            }
        }
        String verdict = regressions.isEmpty() ? "PASS" : "BLOCK";
        double rate = passedCount * 1.0 / cases.size();
        jdbc.update("UPDATE eval_run SET pass_rate=?, verdict=?, update_time=CURRENT_TIMESTAMP WHERE id=?", rate, verdict, runId);
        return report(runId);
    }

    public Map<String, Object> report(long evalRunId) {
        Map<String, Object> run = jdbc.queryForMap("SELECT * FROM eval_run WHERE id=? AND is_deleted=0", evalRunId);
        long suiteId = ((Number) run.get("suite_id")).longValue();
        String suiteCode = jdbc.queryForObject("SELECT suite_code FROM eval_suite WHERE id=?", String.class, suiteId);
        Long baseline = run.get("baseline_run_id") == null ? null : ((Number) run.get("baseline_run_id")).longValue();
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT r.case_id, c.case_code, c.polarity, c.split, r.mech_verdict, r.judge_score, r.passed, r.raw_output " +
            "FROM eval_result r JOIN eval_case c ON c.id=r.case_id WHERE r.eval_run_id=? ORDER BY r.id", evalRunId);
        List<Map<String, Object>> items = new ArrayList<>();
        List<String> regressions = new ArrayList<>();
        for (Map<String, Object> r : rows) {
            Map<String, Object> item = new LinkedHashMap<>(r);
            item.remove("raw_output");
            int passed = ((Number) r.get("passed")).intValue();
            String diff = "NEW";
            if (baseline != null) {
                Integer bp = jdbc.queryForObject(
                    "SELECT passed FROM eval_result WHERE eval_run_id=? AND case_id=?", Integer.class,
                    baseline, ((Number) r.get("case_id")).longValue());
                if (bp != null) {
                    diff = bp == passed ? "SAME" : (bp == 1 ? "REGRESSED" : "IMPROVED");
                    if ("REGRESSED".equals(diff)) regressions.add((String) r.get("case_code"));
                }
            }
            item.put("diff", diff);
            items.add(item);
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("evalRunId", evalRunId);
        out.put("suiteCode", suiteCode);
        out.put("split", run.get("split"));
        out.put("model", run.get("model"));
        out.put("promptFp", run.get("prompt_fp"));
        out.put("passRate", run.get("pass_rate"));
        out.put("verdict", run.get("verdict"));
        out.put("baselineRunId", baseline);
        out.put("cases", items);
        out.put("regressions", regressions);
        return out;
    }

    private ObjectNode casePayload(Map<String, Object> c) {
        ObjectNode p = com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
        ObjectNode caseNode = p.putObject("case");
        caseNode.put("case_code", (String) c.get("case_code"));
        caseNode.put("polarity", (String) c.get("polarity"));
        try {
            com.fasterxml.jackson.databind.ObjectMapper om = new com.fasterxml.jackson.databind.ObjectMapper();
            caseNode.set("input", om.readTree((String) c.get("input_json")));
            caseNode.set("expect", om.readTree((String) c.get("expect_json")));
        } catch (Exception e) {
            throw new IllegalArgumentException("用例 JSON 解析失败: " + c.get("case_code"), e);
        }
        return p;
    }

    private JsonNode dispatch(String taskType, long evalRunId, String suffix, ObjectNode payload) {
        String key = IdempotencyKeys.sha256Hex("eval|" + evalRunId + "|" + suffix);
        ObjectNode env = com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
        env.put("schemaVersion", "1.0");
        env.put("taskId", IdempotencyKeys.taskId(key));
        env.put("idempotencyKey", key);
        env.put("taskType", taskType);
        env.put("runNo", "EVAL-" + evalRunId);
        env.put("stepKey", taskType);
        env.put("revisionNo", 0);
        env.putArray("upstreamRefs");
        env.putObject("budget").put("creditLimit", 0).put("creditLeft", 0);
        env.set("payload", payload);
        JsonNode result = agent.execute(env);
        if (!"ok".equals(result.path("status").asText())) {
            throw new IllegalStateException("评测执行失败: " + suffix + " " + result.path("error").path("message").asText());
        }
        return result.path("artifacts").get(0).path("content");
    }

    private String assemblyFp(String suiteCode) {
        ObjectNode p = com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
        p.put("taskType", "storyboard");
        p.put("preview", true);
        return dispatch("skills.assemble", 0, "asm-" + suiteCode, p).path("promptFp").asText();
    }
}