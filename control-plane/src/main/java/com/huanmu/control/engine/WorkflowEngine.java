package com.huanmu.control.engine;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.huanmu.control.agent.AgentClient;
import com.huanmu.control.agent.HuanmuProperties;
import com.huanmu.control.dag.DagTemplates;
import com.huanmu.control.domain.EventType;
import com.huanmu.control.domain.StepState;
import com.huanmu.control.media.MediaService;
import com.huanmu.control.store.EventStore;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 工作流引擎：建 run -> 装载 DAG -> 派发（幂等键+DISPATCH 同事务）-> 子进程 -> 结果入库（指纹去重）
 * -> 事件推进状态机 -> 人工门停等。状态只由事件推进。
 * R1：同步驱动、echo 子图；单机演示用 run 级串行锁。
 */
@Service
public class WorkflowEngine {

    private static final Logger log = LoggerFactory.getLogger(WorkflowEngine.class);

    private final JdbcTemplate jdbc;
    private final EventStore events;
    private final AgentClient agent;
    private final MediaService media;
    private final HuanmuProperties props;
    private final TransactionTemplate tx;
    private final Object driveLock = new Object();

    public WorkflowEngine(JdbcTemplate jdbc, EventStore events, AgentClient agent, MediaService media,
                          HuanmuProperties props, TransactionTemplate tx) {
        this.jdbc = jdbc;
        this.events = events;
        this.agent = agent;
        this.media = media;
        this.props = props;
        this.tx = tx;
    }

    // ---------- 创建 ----------

    public Map<String, Object> createRun(long projectId, String stage, Integer budgetCredit) {
        return createRun(projectId, stage, budgetCredit, null);
    }

    public Map<String, Object> createRun(long projectId, String stage, Integer budgetCredit, String inputJson) {
        synchronized (driveLock) {
            Integer exists = jdbc.queryForObject("SELECT COUNT(*) FROM project WHERE id=? AND is_deleted=0", Integer.class, projectId);
            if (exists == null || exists == 0) throw new IllegalArgumentException("项目不存在: " + projectId);
            List<DagTemplates.StepDef> defs = DagTemplates.of(stage);
            int budget = budgetCredit == null ? props.defaultBudgetCredit() : budgetCredit;
            // R5-8：MEDIA 钱包按项目余额切额（limit = min(申请, 项目剩余)），并发创建不超扣
            int limit = budget;
            if ("MEDIA".equals(stage)) {
                Integer rem = jdbc.queryForObject(
                    "SELECT p.budget_credit - COALESCE((SELECT SUM(bt.reserved_credit + bt.actual_credit) " +
                    "FROM budget_token bt JOIN wf_run w ON w.id = bt.run_id WHERE w.project_id = p.id AND w.is_deleted = 0), 0) " +
                    "FROM project p WHERE p.id = ?", Integer.class, projectId);
                limit = Math.min(budget, Math.max(0, rem == null ? 0 : rem));
            }
            final int limitFinal = limit;

            String runNo = tx.execute(s -> {
                String prefix = "R" + LocalDate.now().format(DateTimeFormatter.BASIC_ISO_DATE) + "-";
                Integer cnt = jdbc.queryForObject("SELECT COUNT(*) FROM wf_run WHERE run_no LIKE ?", Integer.class, prefix + "%");
                String no = prefix + String.format("%04d", (cnt == null ? 0 : cnt) + 1);
                jdbc.update("INSERT INTO wf_run (run_no, project_id, stage, status, budget_credit, input_json) VALUES (?,?,?,?,?,?)",
                    no, projectId, stage, "READY", budget, inputJson);
                long runId = jdbc.queryForObject("SELECT id FROM wf_run WHERE run_no=?", Long.class, no);
                for (int i = 0; i < defs.size(); i++) {
                    DagTemplates.StepDef d = defs.get(i);
                    jdbc.update("INSERT INTO wf_step (run_id, step_key, state, is_gate) VALUES (?,?,?,?)",
                        runId, d.stepKey(), i == 0 ? StepState.READY.name() : StepState.PENDING.name(), d.isGate() ? 1 : 0);
                }
                jdbc.update("INSERT INTO budget_token (run_id, limit_credit) VALUES (?,?)", runId, limitFinal);
                return no;
            });

            drive(runNo);
            return runView(runNo);
        }
    }

    // ---------- 驱动 ----------

    // ---------- R6-8①：崩溃恢复 ----------

    /** kill 后续跑：RUNNING 步经 RETRY 事件回 READY（不直接 UPDATE 状态），再 drive 按幂等键续跑。 */
    public Map<String, Object> resume(String runNo) {
        synchronized (driveLock) {
            long runId = runId(runNo);
            List<Map<String, Object>> running = jdbc.queryForList(
                "SELECT id, step_key FROM wf_step WHERE run_id=? AND state='RUNNING' AND is_deleted=0", runId);
            for (Map<String, Object> s : running) {
                long stepId = ((Number) s.get("id")).longValue();
                tx.executeWithoutResult(t -> {
                    events.append(runId, stepId, EventType.RETRY, "resume-" + runNo + "-" + s.get("step_key"), null);
                    advance(stepId, StepState.RUNNING, EventType.RETRY, false);
                });
            }
            drive(runNo);
            return runView(runNo);
        }
    }

    public void drive(String runNo) {
        synchronized (driveLock) {
            long runId = runId(runNo);
            for (int guard = 0; guard < 100; guard++) {
                Map<String, Object> ready = firstStepByState(runId, StepState.READY);
                if (ready == null) break;
                long stepId = ((Number) ready.get("id")).longValue();
                String stepKey = (String) ready.get("step_key");
                int revisionNo = ((Number) ready.get("revision_no")).intValue();
                boolean isGate = ((Number) ready.get("is_gate")).intValue() == 1;

                String upstreamFp = upstreamFp(runId, stepKey);
                String key = IdempotencyKeys.derive(runNo, stepKey, revisionNo, upstreamFp);
                String taskId = IdempotencyKeys.taskId(key);

                // 派发：幂等键 + DISPATCH 事件 + RUNNING，同一事务先落库（崩溃恢复的前提）
                tx.executeWithoutResult(s -> {
                    jdbc.update("UPDATE wf_step SET idempotency_key=?, update_time=CURRENT_TIMESTAMP WHERE id=?", key, stepId);
                    events.append(runId, stepId, EventType.DISPATCH, taskId, null);
                    advance(stepId, StepState.READY, EventType.DISPATCH, false);
                });
                setRunStatus(runId, "RUNNING");

                JsonNode result;
                try {
                    if (stepKey.startsWith("media.")) {
                        result = media.handle(runNo, stepKey, runId, taskId);
                    } else {
                        JsonNode envelope = buildEnvelope(taskId, key, runNo, stepKey, revisionNo, runId);
                        result = agent.execute(envelope);
                    }
                } catch (RuntimeException e) {
                    log.warn("agent 执行失败 {}: {}", taskId, e.getMessage(), e);
                    tx.executeWithoutResult(s -> {
                        events.append(runId, stepId, EventType.FAIL, taskId, IdempotencyKeys.sha256Hex(e.getMessage() == null ? "" : e.getMessage()));
                        advance(stepId, StepState.RUNNING, EventType.FAIL, false);
                    });
                    setRunStatus(runId, "FAILED");
                    return;
                }
                ingest(runId, stepId, taskId, isGate, result);
            }
            finalizeRunStatus(runId);
        }
    }

    // ---------- 结果入库 ----------

    private void ingest(long runId, long stepId, String taskId, boolean isGate, JsonNode result) {
        String status = result.path("status").asText();
        String fp = CanonicalJson.fp(result);
        EventType type = switch (status) {
            case "ok" -> EventType.SUCCEED;
            case "insufficient_evidence" -> EventType.INSUFFICIENT;
            default -> EventType.FAIL;
        };

        tx.executeWithoutResult(s -> {
            EventStore.Appended appended = events.append(runId, stepId, type, taskId, fp);
            if (appended.duplicated()) {
                log.info("重复回执丢弃 task={} fp={}", taskId, fp.substring(0, 8));
                return;
            }
            persistContent(runId, result);   // R3：storyboard/shot_spec/judge_result 落库（判据证据不论成败都存）
            persistAssembly(runId, stepId, taskId, result);   // R6-6：装配 manifest 落 assembly_log 系统指纹
            if (type == EventType.SUCCEED) {
                for (JsonNode art : result.path("artifacts")) {
                    String refUri = art.path("refUri").asText();
                    JsonNode content = art.path("content");
                    String contentFp = CanonicalJson.fp(content);
                    Integer maxVer = jdbc.queryForObject(
                        "SELECT COALESCE(MAX(version),0) FROM artifact_version WHERE ref_uri=?", Integer.class, refUri);
                    jdbc.update("INSERT INTO artifact_version (run_id, step_id, artifact_type, ref_uri, version, content_fp, content_json) VALUES (?,?,?,?,?,?,?)",
                        runId, stepId, art.path("artifactType").asText(), refUri, (maxVer == null ? 0 : maxVer) + 1,
                        contentFp, content.toString());
                }
                advance(stepId, StepState.RUNNING, EventType.SUCCEED, isGate);
                if (!isGate) activateNext(runId, stepId);   // 人工门：下游必须等 APPROVE 才激活
            } else if (type == EventType.INSUFFICIENT) {
                int rev = jdbc.queryForObject("SELECT revision_no FROM wf_step WHERE id=?", Integer.class, stepId);
                if (rev < StateMachine.MAX_REVISION) {
                    jdbc.update("UPDATE wf_step SET revision_no=?, update_time=CURRENT_TIMESTAMP WHERE id=?", rev + 1, stepId);
                    events.append(runId, stepId, EventType.RETRY, taskId, null);
                    advance(stepId, StepState.RUNNING, EventType.INSUFFICIENT, false);
                } else {
                    events.append(runId, stepId, EventType.REVISION_CAP, taskId, null);
                    advance(stepId, StepState.RUNNING, EventType.REVISION_CAP, false);
                }
            } else {
                advance(stepId, StepState.RUNNING, EventType.FAIL, false);
            }
        });
    }

    // ---------- 人工门 ----------

    public Map<String, Object> gateDecision(String runNo, String stepKey, String decision, String comment) {
        synchronized (driveLock) {
            long runId = runId(runNo);
            Map<String, Object> step = stepByKey(runId, stepKey);
            long stepId = ((Number) step.get("id")).longValue();
            String state = (String) step.get("state");
            if (!StepState.WAITING_GATE.name().equals(state)) {
                throw new IllegalStateException("步骤不在人工门等待态: " + stepKey + " 当前 " + state);
            }
            int rev = ((Number) step.get("revision_no")).intValue();
            String taskId = "gate-" + runNo + "-" + stepKey;   // run 级作用域，避免跨 run 同决策被全局去重吞掉
            long seq;
            if ("APPROVE".equals(decision)) {
                seq = tx.execute(s -> {
                    EventStore.Appended a = events.append(runId, stepId, EventType.GATE_APPROVE, taskId,
                        IdempotencyKeys.sha256Hex("approve|" + stepKey + "|" + (comment == null ? "" : comment)));
                    advance(stepId, StepState.WAITING_GATE, EventType.GATE_APPROVE, false);
                    activateNext(runId, stepId);
                    return a.seq();
                });
            } else if ("REVISE".equals(decision)) {
                if (rev >= StateMachine.MAX_REVISION) {
                    seq = tx.execute(s -> {
                        EventStore.Appended a = events.append(runId, stepId, EventType.REVISION_CAP, taskId, null);
                        advance(stepId, StepState.WAITING_GATE, EventType.REVISION_CAP, false);
                        return a.seq();
                    });
                } else {
                    seq = tx.execute(s -> {
                        jdbc.update("UPDATE wf_step SET revision_no=?, update_time=CURRENT_TIMESTAMP WHERE id=?", rev + 1, stepId);
                        EventStore.Appended a = events.append(runId, stepId, EventType.GATE_REVISE, taskId,
                            IdempotencyKeys.sha256Hex("revise|" + stepKey + "|" + rev + "|" + (comment == null ? "" : comment)));
                        advance(stepId, StepState.WAITING_GATE, EventType.GATE_REVISE, false);
                        return a.seq();
                    });
                    if ("media.sample".equals(stepKey)) {
                        // R5 验收：样片不满意退回分镜修订；sample 重投只烧样片钱，FULL 未放行不烧
                        List<Long> sbs = jdbc.queryForList(
                            "SELECT id FROM storyboard WHERE run_id IN (SELECT id FROM wf_run WHERE project_id=" +
                            "(SELECT project_id FROM wf_run WHERE id=?)) ORDER BY id DESC LIMIT 1", Long.class, runId);
                        if (!sbs.isEmpty()) reviseStoryboard(sbs.get(0), List.of(1), comment);
                    }
                }
            } else {
                throw new IllegalArgumentException("decision 必须是 APPROVE / REVISE");
            }
            drive(runNo);
            Map<String, Object> after = stepByKey(runId, stepKey);
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("stepKey", stepKey);
            out.put("state", after.get("state"));
            out.put("revisionNo", after.get("revision_no"));
            out.put("eventSeq", seq);
            return out;
        }
    }

    // ---------- R3：分镜内容落库 + 定向修订 ----------

    /** R6-6：回执带 assemblyManifest 即落 assembly_log（included/trimmed/字符数/system 指纹）。 */
    private void persistAssembly(long runId, long stepId, String taskId, JsonNode result) {
        JsonNode man = result.path("assemblyManifest");
        if (man.isMissingNode() || man.isNull()) return;
        String stepKey = jdbc.queryForObject("SELECT step_key FROM wf_step WHERE id=?", String.class, stepId);
        String stage = jdbc.queryForObject("SELECT stage FROM wf_run WHERE id=?", String.class, runId);
        String taskType = DagTemplates.def(stage, stepKey).taskType();
        jdbc.update("INSERT INTO assembly_log (task_id, task_type, included, trimmed, total_chars, prompt_fp) VALUES (?,?,?,?,?,?)",
            taskId, taskType, man.path("included").toString(),
            man.path("trimmed").isNull() ? null : man.path("trimmed").toString(),
            man.path("totalChars").asInt(), man.path("promptFp").asText());
    }

    private void persistContent(long runId, JsonNode result) {
        for (JsonNode art : result.path("artifacts")) {
            if (!"storyboard".equals(art.path("artifactType").asText())) continue;
            JsonNode c = art.path("content");
            int ep = c.path("episodeNo").asInt(1);
            jdbc.update("INSERT INTO storyboard (run_id, episode_no, target_sec, shot_count, status) VALUES (?,?,?,?, 'DRAFT') " +
                "ON CONFLICT(run_id, episode_no) DO UPDATE SET target_sec=excluded.target_sec, shot_count=excluded.shot_count, update_time=CURRENT_TIMESTAMP",
                runId, ep, c.path("targetSec").asDouble(), c.path("shotCount").asInt());
            long sbId = jdbc.queryForObject("SELECT id FROM storyboard WHERE run_id=? AND episode_no=?", Long.class, runId, ep);
            jdbc.update("DELETE FROM shot_spec WHERE storyboard_id=?", sbId);
            for (JsonNode s : c.path("shots")) {
                jdbc.update("INSERT INTO shot_spec (storyboard_id, shot_no, shot_size, camera, movement, duration_sec, spec_json, gen_unit) VALUES (?,?,?,?,?,?,?,?)",
                    sbId, s.path("shotNo").asInt(), s.path("shotSize").asText(), s.path("camera").asText(),
                    s.path("movement").asText(), s.path("durationSec").asDouble(), s.toString(), s.path("genUnit").asInt(1));
            }
            // R4-2：道具三态账本逐镜落库（init=上一镜持有者 / holder / end）
            jdbc.update("DELETE FROM prop_ledger WHERE storyboard_id=?", sbId);
            long projectId = jdbc.queryForObject("SELECT project_id FROM wf_run WHERE id=?", Long.class, runId);
            Map<String, Long> anchorIds = new HashMap<>();
            for (Map<String, Object> r : jdbc.queryForList(
                    "SELECT id, anchor_code FROM asset_anchor WHERE project_id=? AND is_deleted=0", projectId)) {
                anchorIds.put((String) r.get("anchor_code"), ((Number) r.get("id")).longValue());
            }
            Map<String, String> carry = new HashMap<>();
            for (JsonNode s : c.path("shots")) {
                var fields = s.path("propHolder").fields();
                while (fields.hasNext()) {
                    var e = fields.next();
                    String prop = e.getKey(), holder = e.getValue().asText();
                    Long propId = anchorIds.get(prop);
                    if (propId == null) continue;   // 未登记道具由判据打回，账本不造假行
                    jdbc.update("INSERT INTO prop_ledger (storyboard_id, prop_anchor_id, shot_no, init_pos, holder_anchor_id, end_state) " +
                        "VALUES (?,?,?,?,?,?) ON CONFLICT(storyboard_id, prop_anchor_id, shot_no) DO UPDATE SET " +
                        "init_pos=excluded.init_pos, holder_anchor_id=excluded.holder_anchor_id, end_state=excluded.end_state",
                        sbId, propId, s.path("shotNo").asInt(), carry.getOrDefault(prop, "未持有"),
                        anchorIds.get(holder), holder);
                    carry.put(prop, holder);
                }
            }
        }
        JsonNode report = result.path("judgeReport");
        if (report.has("items") && report.path("items").size() > 0) {
            List<Long> sbIds = jdbc.queryForList("SELECT id FROM storyboard WHERE run_id=? ORDER BY id DESC LIMIT 1", Long.class, runId);
            if (sbIds.isEmpty()) return;
            long sbId = sbIds.get(0);
            jdbc.update("DELETE FROM judge_result WHERE storyboard_id=?", sbId);   // 每轮重判替换批次（事件日志仍只追加）
            boolean blockFail = false;
            for (JsonNode i : report.path("items")) {
                String code = i.path("rule").asText();
                List<Map<String, Object>> rules = jdbc.queryForList("SELECT id, severity FROM judge_rule WHERE rule_code=?", code);
                if (rules.isEmpty()) continue;
                long ruleId = ((Number) rules.get(0).get("id")).longValue();
                String severity = (String) rules.get(0).get("severity");
                Integer shotNo = i.hasNonNull("shotNo") ? i.path("shotNo").asInt() : null;
                Long shotId = null;
                if (shotNo != null) {
                    List<Long> ids = jdbc.queryForList("SELECT id FROM shot_spec WHERE storyboard_id=? AND shot_no=?", Long.class, sbId, shotNo);
                    shotId = ids.isEmpty() ? null : ids.get(0);
                }
                String detail = i.path("detail").asText() + (i.path("fix").asText("").isEmpty() ? "" : " ｜改法: " + i.path("fix").asText());
                jdbc.update("INSERT INTO judge_result (storyboard_id, shot_id, rule_id, passed, detail) VALUES (?,?,?,?,?)",
                    sbId, shotId, ruleId, i.path("passed").asBoolean() ? 1 : 0, detail);
                if (!i.path("passed").asBoolean() && "BLOCK".equals(severity)) blockFail = true;
            }
            jdbc.update("UPDATE storyboard SET status=?, update_time=CURRENT_TIMESTAMP WHERE id=?", blockFail ? "CHECKING" : "PASSED", sbId);
        }
    }

    public Map<String, Object> reviseStoryboard(long storyboardId, List<Integer> shotNos, String humanComment) {
        synchronized (driveLock) {
            Map<String, Object> sb = jdbc.queryForMap("SELECT * FROM storyboard WHERE id=? AND is_deleted=0", storyboardId);
            long runId = ((Number) sb.get("run_id")).longValue();
            int rev = ((Number) sb.get("revision_no")).intValue();
            String runNo = jdbc.queryForObject("SELECT run_no FROM wf_run WHERE id=?", String.class, runId);
            Map<String, Object> step = stepByKey(runId, "board.compile");
            long stepId = ((Number) step.get("id")).longValue();

            if (rev >= StateMachine.MAX_REVISION) {
                jdbc.update("UPDATE storyboard SET status='ESCALATED', update_time=CURRENT_TIMESTAMP WHERE id=?", storyboardId);
                Map<String, Object> jstep = stepByKey(runId, "board.judge");
                long jid = ((Number) jstep.get("id")).longValue();
                StepState jstate = StepState.valueOf((String) jstep.get("state"));
                if (StateMachine.canTransition(jstate, EventType.REVISION_CAP)) {
                    tx.executeWithoutResult(s -> {
                        events.append(runId, jid, EventType.REVISION_CAP, "revise-cap-" + storyboardId, null);
                        advance(jid, jstate, EventType.REVISION_CAP, false);
                    });
                    finalizeRunStatus(runId);
                }
                return Map.of("revisionNo", rev, "rewritten", List.of(), "status", "ESCALATED");
            }

            List<Integer> targets = shotNos;
            if (targets == null || targets.isEmpty()) {
                targets = jdbc.queryForList(
                    "SELECT ss.shot_no FROM judge_result jr JOIN judge_rule r ON r.id=jr.rule_id JOIN shot_spec ss ON ss.id=jr.shot_id " +
                    "WHERE jr.storyboard_id=? AND jr.passed=0 AND r.severity='BLOCK' ORDER BY ss.shot_no", Integer.class, storyboardId);
            }
            String sbRef = jdbc.queryForObject(
                "SELECT ref_uri FROM artifact_version WHERE run_id=? AND artifact_type='storyboard' ORDER BY id DESC LIMIT 1", String.class, runId);
            long projectId = jdbc.queryForObject("SELECT project_id FROM wf_run WHERE id=?", Long.class, runId);
            int newRev = rev + 1;
            String key = IdempotencyKeys.derive(runNo, "board.compile", newRev, upstreamFp(runId, "board.compile"));
            String taskId = IdempotencyKeys.taskId(key);

            Map<String, Object> jstep0 = stepByKey(runId, "board.judge");
            long judgeStepId = ((Number) jstep0.get("id")).longValue();
            tx.executeWithoutResult(s -> {
                jdbc.update("UPDATE storyboard SET revision_no=?, update_time=CURRENT_TIMESTAMP WHERE id=?", newRev, storyboardId);
                jdbc.update("UPDATE wf_step SET revision_no=?, idempotency_key=?, update_time=CURRENT_TIMESTAMP WHERE id=?", newRev, key, stepId);
                // 事件重开 compile 与 judge（SUCCEEDED/ESCALATED + RETRY → READY）
                events.append(runId, stepId, EventType.RETRY, "revise-" + storyboardId + "-" + newRev, null);
                advance(stepId, StepState.valueOf((String) step.get("state")), EventType.RETRY, false);
                events.append(runId, judgeStepId, EventType.RETRY, "revise-judge-" + storyboardId + "-" + newRev, null);
                advance(judgeStepId, StepState.valueOf((String) jstep0.get("state")), EventType.RETRY, false);
                events.append(runId, stepId, EventType.DISPATCH, taskId, null);
                advance(stepId, StepState.READY, EventType.DISPATCH, false);
            });

            ObjectNode env = com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
            env.put("schemaVersion", "1.0");
            env.put("taskId", taskId);
            env.put("idempotencyKey", key);
            env.put("taskType", "storyboard.revise");
            env.put("runNo", runNo);
            env.put("stepKey", "board.compile");
            env.put("revisionNo", newRev);
            env.putArray("upstreamRefs").add(sbRef);
            env.putObject("budget").put("creditLimit", 0).put("creditLeft", 0);
            ObjectNode payload = env.putObject("payload");
            payload.put("projectId", projectId);
            payload.put("storyboardRef", sbRef);
            payload.put("humanComment", humanComment == null ? "" : humanComment);
            ArrayNode arr = payload.putArray("shotNos");
            targets.forEach(arr::add);

            JsonNode result;
            try {
                result = agent.execute(env);
            } catch (RuntimeException e) {
                tx.executeWithoutResult(s -> {
                    events.append(runId, stepId, EventType.FAIL, taskId, IdempotencyKeys.sha256Hex(String.valueOf(e.getMessage())));
                    advance(stepId, StepState.RUNNING, EventType.FAIL, false);
                });
                setRunStatus(runId, "FAILED");
                throw e;
            }
            ingest(runId, stepId, taskId, false, result);
            drive(runNo);   // 重判 board.judge

            Map<String, Object> after = jdbc.queryForMap("SELECT * FROM storyboard WHERE id=?", storyboardId);
            List<Integer> failed = jdbc.queryForList(
                "SELECT DISTINCT ss.shot_no FROM judge_result jr JOIN judge_rule r ON r.id=jr.rule_id JOIN shot_spec ss ON ss.id=jr.shot_id " +
                "WHERE jr.storyboard_id=? AND jr.passed=0 AND r.severity='BLOCK' ORDER BY ss.shot_no", Integer.class, storyboardId);
            Map<String, Object> out = new LinkedHashMap<>();
            out.put("revisionNo", after.get("revision_no"));
            out.put("rewritten", targets);
            out.put("judge", Map.of("failed", failed.size(), "failedShots", failed));
            out.put("status", after.get("status"));
            return out;
        }
    }

    // ---------- 查询 ----------

    public Map<String, Object> runView(String runNo) {
        long runId = runId(runNo);
        Map<String, Object> run = jdbc.queryForMap("SELECT * FROM wf_run WHERE id=?", runId);
        List<Map<String, Object>> steps = jdbc.queryForList(
            "SELECT step_key AS stepKey, state, revision_no AS revisionNo, is_gate AS isGate FROM wf_step WHERE run_id=? ORDER BY id", runId);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("runNo", runNo);
        out.put("status", run.get("status"));
        out.put("stage", run.get("stage"));
        out.put("steps", steps);
        out.put("gates", DagTemplates.gateCount((String) run.get("stage")));
        return out;
    }

    public Map<String, Object> timeline(String runNo, long fromSeq) {
        long runId = runId(runNo);
        Map<String, Object> run = jdbc.queryForMap("SELECT * FROM wf_run WHERE id=?", runId);
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("spentCredit", run.get("spent_credit"));
        out.put("next", nextActor(runId));
        out.put("events", events.timeline(runId, fromSeq));
        return out;
    }

    private String nextActor(long runId) {
        Map<String, Object> gate = firstStepByState(runId, StepState.WAITING_GATE);
        if (gate != null) return "HUMAN:" + gate.get("step_key");
        Map<String, Object> running = firstStepByState(runId, StepState.RUNNING);
        if (running != null) return "AGENT:" + running.get("step_key");
        Map<String, Object> ready = firstStepByState(runId, StepState.READY);
        if (ready != null) return "AGENT:" + ready.get("step_key");
        Map<String, Object> esc = firstStepByState(runId, StepState.ESCALATED);
        if (esc != null) return "ESCALATED:" + esc.get("step_key");
        Map<String, Object> failed = firstStepByState(runId, StepState.FAILED);
        if (failed != null) return "FAILED:" + failed.get("step_key");
        return "DONE";
    }

    // ---------- 内部 ----------

    private JsonNode buildEnvelope(String taskId, String key, String runNo, String stepKey,
                                   int revisionNo, long runId) {
        Map<String, Object> run = jdbc.queryForMap("SELECT * FROM wf_run WHERE id=?", runId);
        long projectId = ((Number) run.get("project_id")).longValue();
        Map<String, Object> proj = jdbc.queryForMap("SELECT * FROM project WHERE id=?", projectId);
        String stage = (String) run.get("stage");
        String taskType = DagTemplates.def(stage, stepKey).taskType();

        ObjectNode env = com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
        env.put("schemaVersion", "1.0");
        env.put("taskId", taskId);
        env.put("idempotencyKey", key);
        env.put("taskType", taskType);
        env.put("runNo", runNo);
        env.put("stepKey", stepKey);
        env.put("revisionNo", revisionNo);

        // 上游引用：分镜编译需要跨 run 解析最新剧本产物（STORY run → BOARD run）
        ArrayNode refs = env.putArray("upstreamRefs");
        String scriptRef = null;
        if ("storyboard.compile".equals(taskType)) {
            scriptRef = latestRefOfType(projectId, "script");
            if (scriptRef != null) refs.add(scriptRef);
        }
        String sbRef = null;
        if ("storyboard.judge".equals(taskType)) {
            sbRef = "ref://storyboard/" + runNo + "/board.compile";
            refs.add(sbRef);
        }

        ObjectNode budget = env.putObject("budget");
        Map<String, Object> bt = jdbc.queryForMap("SELECT * FROM budget_token WHERE run_id=?", runId);
        int limit = ((Number) bt.get("limit_credit")).intValue();
        int reserved = ((Number) bt.get("reserved_credit")).intValue();
        budget.put("creditLimit", limit);
        budget.put("creditLeft", Math.max(0, limit - reserved));

        ObjectNode payload = env.putObject("payload");
        payload.put("projectId", projectId);
        payload.put("stepKey", stepKey);
        payload.put("stage", stage);
        payload.put("topic", String.valueOf(proj.get("topic")));
        payload.put("targetSec", ((Number) proj.get("target_sec")).doubleValue());
        payload.put("episodeNo", 1);
        if (scriptRef != null) payload.put("scriptRef", scriptRef);
        if (sbRef != null) payload.put("storyboardRef", sbRef);
        return env;
    }

    private String latestRefOfType(long projectId, String artifactType) {
        List<String> refs = jdbc.queryForList(
            "SELECT av.ref_uri FROM artifact_version av JOIN wf_run r ON r.id=av.run_id " +
            "WHERE r.project_id=? AND av.artifact_type=? AND av.is_deleted=0 ORDER BY av.id DESC LIMIT 1",
            String.class, projectId, artifactType);
        return refs.isEmpty() ? null : refs.get(0);
    }

    private String upstreamFp(long runId, String stepKey) {
        // 上游 = DAG 中前一步的最新产物指纹（按 refUri 排序）
        List<String> fps = new ArrayList<>();
        Long prevStepId = jdbc.query(
            "SELECT id FROM wf_step WHERE run_id=? AND id < (SELECT id FROM wf_step WHERE run_id=? AND step_key=?) ORDER BY id DESC LIMIT 1",
            rs -> rs.next() ? rs.getLong(1) : null, runId, runId, stepKey);
        if (prevStepId != null) {
            fps.addAll(jdbc.queryForList(
                "SELECT content_fp FROM artifact_version a WHERE step_id=? AND version = " +
                "(SELECT MAX(version) FROM artifact_version b WHERE b.ref_uri = a.ref_uri) ORDER BY ref_uri",
                String.class, prevStepId));
        }
        return IdempotencyKeys.upstreamFp(fps);
    }

    private void advance(long stepId, StepState from, EventType event, boolean isGateSuccess) {
        String current = jdbc.queryForObject("SELECT state FROM wf_step WHERE id=?", String.class, stepId);
        if (!StepState.valueOf(current).equals(from)) {
            throw new IllegalStateException("状态已被并发修改: step=" + stepId + " 期望 " + from + " 实际 " + current);
        }
        StepState next = event == EventType.SUCCEED
            ? StateMachine.nextForSuccess(from, isGateSuccess)
            : StateMachine.next(from, event);
        jdbc.update("UPDATE wf_step SET state=?, update_time=CURRENT_TIMESTAMP WHERE id=?", next.name(), stepId);
    }

    private void activateNext(long runId, long stepId) {
        Long nextId = jdbc.query(
            "SELECT id FROM wf_step WHERE run_id=? AND id>? ORDER BY id LIMIT 1",
            rs -> rs.next() ? rs.getLong(1) : null, runId, stepId);
        if (nextId != null) {
            String st = jdbc.queryForObject("SELECT state FROM wf_step WHERE id=?", String.class, nextId);
            if (StepState.PENDING.name().equals(st)) {
                events.append(runId, nextId, EventType.RETRY, "activate-" + nextId, null);
                advance(nextId, StepState.PENDING, EventType.RETRY, false);
            }
        }
    }

    private void finalizeRunStatus(long runId) {
        String status;
        if (firstStepByState(runId, StepState.ESCALATED) != null) status = "ESCALATED";
        else if (firstStepByState(runId, StepState.FAILED) != null) status = "FAILED";
        else if (firstStepByState(runId, StepState.WAITING_GATE) != null) status = "WAITING_GATE";
        else {
            Integer notDone = jdbc.queryForObject(
                "SELECT COUNT(*) FROM wf_step WHERE run_id=? AND state NOT IN ('SUCCEEDED')", Integer.class, runId);
            status = (notDone != null && notDone == 0) ? "SUCCEEDED" : "RUNNING";
        }
        setRunStatus(runId, status);
    }

    private void setRunStatus(long runId, String status) {
        jdbc.update("UPDATE wf_run SET status=?, update_time=CURRENT_TIMESTAMP WHERE id=?", status, runId);
    }

    private long runId(String runNo) {
        List<Long> ids = jdbc.queryForList("SELECT id FROM wf_run WHERE run_no=?", Long.class, runNo);
        if (ids.isEmpty()) throw new IllegalArgumentException("运行不存在: " + runNo);
        return ids.get(0);
    }

    private Map<String, Object> stepByKey(long runId, String stepKey) {
        List<Map<String, Object>> rows = jdbc.queryForList("SELECT * FROM wf_step WHERE run_id=? AND step_key=?", runId, stepKey);
        if (rows.isEmpty()) throw new IllegalArgumentException("步骤不存在: " + stepKey);
        return rows.get(0);
    }

    private Map<String, Object> firstStepByState(long runId, StepState state) {
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT * FROM wf_step WHERE run_id=? AND state=? ORDER BY id LIMIT 1", runId, state.name());
        return rows.isEmpty() ? null : rows.get(0);
    }
}