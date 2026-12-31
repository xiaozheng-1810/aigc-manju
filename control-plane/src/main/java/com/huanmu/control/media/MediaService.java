package com.huanmu.control.media;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.JsonNodeFactory;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.huanmu.control.engine.IdempotencyKeys;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * MEDIA 阶段处理（控制面直连网关，不走 Python 子进程）：
 * estimate → sample(预占+账本) → full → identity(R2占位,R4落地) → edit(真实成片) → reconcile → final。
 * 预算：预占 BEGIN IMMEDIATE + version 乐观锁，超上限硬刹车 BRAKED；
 * 账本：gen_task 幂等键唯一，提交前查账，SUCCEEDED 不重复提交；实扣回填后释放预占。
 */
@Service
public class MediaService {

    private static final Logger log = LoggerFactory.getLogger(MediaService.class);
    private static final JsonNodeFactory NF = JsonNodeFactory.instance;

    private final JdbcTemplate jdbc;
    private final MediaClient gateway;
    private final TransactionTemplate tx;

    public MediaService(JdbcTemplate jdbc, MediaClient gateway, TransactionTemplate tx) {
        this.jdbc = jdbc;
        this.gateway = gateway;
        this.tx = tx;
    }

    public JsonNode handle(String runNo, String stepKey, long runId, String taskId) {
        try {
            return switch (stepKey) {
                case "media.estimate" -> estimate(runNo, runId, taskId);
                case "media.sample" -> submit(runNo, runId, taskId, true);
                case "media.full" -> submit(runNo, runId, taskId, false);
                case "media.identity" -> identity(runNo, runId, taskId);
                case "media.edit" -> edit(runNo, runId, taskId);
                case "media.reconcile" -> reconcile(runNo, runId, taskId);
                case "media.final" -> ok(taskId);
                default -> failed(taskId, "UNKNOWN_MEDIA_STEP", stepKey);
            };
        } catch (IllegalStateException e) {
            log.warn("media 步骤失败 {}: {}", stepKey, e.getMessage());
            return failed(taskId, "MEDIA_ERROR", e.getMessage());
        }
    }

    // ---------- 各步骤 ----------

    private JsonNode estimate(String runNo, long runId, String taskId) {
        Map<String, Object> sb = latestStoryboard(runId);
        JsonNode shots = shotsOf(sb);
        List<Integer> bestOf2 = bestOf2Of(runId);
        int dialogueCount = 0;
        for (JsonNode s : shots) if (hasLine(s)) dialogueCount++;
        ObjectNode req = NF.objectNode();
        req.put("shotCount", shots.size());
        ArrayNode b2 = req.putArray("bestOf2Shots");
        bestOf2.forEach(b2::add);
        req.put("dialogueCount", dialogueCount);
        JsonNode est = gateway.post("/media/estimate", req);
        ObjectNode content = NF.objectNode();
        content.put("storyboardRef", (String) sb.get("ref_uri"));
        content.set("estCredit", est.get("estCredit"));
        content.set("breakdown", est.get("breakdown"));
        // R5-7 余额校验：available = limit - reserved - actual
        Map<String, Object> bt = jdbc.queryForMap("SELECT limit_credit, reserved_credit, actual_credit FROM budget_token WHERE run_id=?", runId);
        int limit = ((Number) bt.get("limit_credit")).intValue();
        int reserved = ((Number) bt.get("reserved_credit")).intValue();
        int actual = ((Number) bt.get("actual_credit")).intValue();
        int available = limit - reserved - actual;
        ObjectNode balance = content.putObject("balance");
        balance.put("limit", limit);
        balance.put("reserved", reserved);
        balance.put("actual", actual);
        balance.put("available", available);
        balance.put("affordable", est.path("estCredit").asInt() <= available);
        return okWith(taskId, "media_estimate", runNo, "media.estimate", content);
    }

    private JsonNode submit(String runNo, long runId, String taskId, boolean sample) {
        Map<String, Object> sb = latestStoryboard(runId);
        JsonNode allShots = shotsOf(sb);
        List<Integer> bestOf2 = bestOf2Of(runId);
        List<JsonNode> shots = new ArrayList<>();
        for (JsonNode s : allShots) {
            if (sample && s.path("shotNo").asInt() != 1) continue;
            if (!sample && s.path("shotNo").asInt() == 1) {
                // 样片已出过的第 1 镜：账本 SUCCEEDED 则跳过（幂等）
                if (ledgerDone(runId, 1)) continue;
            }
            shots.add(s);
        }
        if (shots.isEmpty()) return okWith(taskId, "media_" + (sample ? "sample" : "full"), runNo,
            sample ? "media.sample" : "media.full", NF.objectNode().put("note", "无可提交镜头（账本已完成）"));

        String sbFp = (String) sb.get("content_fp");
        // R5：门修订号入幂等键——样片 REVISE 后重投新键重烧样片，FULL 未放行不烧
        String stepKey = sample ? "media.sample" : "media.full";
        int stepRev = jdbc.queryForObject("SELECT revision_no FROM wf_step WHERE run_id=? AND step_key=?",
            Integer.class, runId, stepKey);
        double[] imgRow = priceRow("IMAGE"), vidRow = priceRow("VIDEO"), audRow = priceRow("AUDIO");
        // R5：提交前查账到槽位级——全槽已成功的镜整镜跳过；部分完成的镜只预占/记未完成的槽（重复提交不二次扣费）
        Map<Integer, List<String>> slotsOf = new LinkedHashMap<>();
        Map<String, String> keyOf = new LinkedHashMap<>();
        java.util.Set<String> doneKeys = new java.util.HashSet<>();
        List<JsonNode> pending = new ArrayList<>();
        int need = 0;
        for (JsonNode s : shots) {
            int no = s.path("shotNo").asInt();
            List<String> slots = new ArrayList<>();
            if (bestOf2.contains(no)) { slots.add(no + ":IMAGE:0"); slots.add(no + ":IMAGE:1"); }
            else slots.add(no + ":IMAGE");
            slots.add(no + ":VIDEO");
            if (hasLine(s)) slots.add(no + ":AUDIO");
            slotsOf.put(no, slots);
            boolean anyNew = false;
            for (String slot : slots) {
                String channel = slot.split(":")[1];
                String key = IdempotencyKeys.derive(runNo, "media." + slot, stepRev, sbFp);
                keyOf.put(slot, key);
                Integer done = jdbc.queryForObject(
                    "SELECT COUNT(*) FROM gen_task WHERE idempotency_key=? AND status='SUCCEEDED'", Integer.class, key);
                if (done != null && done > 0) { doneKeys.add(key); continue; }
                anyNew = true;
                need += slotPrice(channel, channel.equals("IMAGE") ? imgRow : channel.equals("VIDEO") ? vidRow : audRow,
                    s.path("durationSec").asDouble());
            }
            if (anyNew) pending.add(s);
        }
        shots = pending;
        if (shots.isEmpty()) return okWith(taskId, "media_" + (sample ? "sample" : "full"), runNo,
            sample ? "media.sample" : "media.full", NF.objectNode().put("note", "无可提交镜头（账本已完成）"));

        // 账本 + 幂等键（提交前查账；R5：IMAGE 候选槽 / AUDIO / best-of-2 两笔）
        ObjectNode keys = NF.objectNode();
        List<String> allKeys = new ArrayList<>();
        for (JsonNode s : shots) {
            int no = s.path("shotNo").asInt();
            for (String slot : slotsOf.get(no)) {
                String key = keyOf.get(slot);
                keys.put(slot, key);
                if (!doneKeys.contains(key)) allKeys.add(key);
            }
        }
        // 插入新槽与预占同事务。重复投递或重启沿用既有预占。
        crashIf("before_submit", runId);
        boolean reserved = Boolean.TRUE.equals(tx.execute(transaction -> {
            int additional = 0;
            for (JsonNode s : pending) {
                int no = s.path("shotNo").asInt();
                for (String slot : slotsOf.get(no)) {
                    String channel = slot.split(":")[1];
                    String key = keyOf.get(slot);
                    if (doneKeys.contains(key)) continue;   // 已提交成功：不重复扣费
                    int inserted = jdbc.update("INSERT INTO gen_task (run_id, shot_no, channel, provider, idempotency_key, est_credit, status) " +
                        "VALUES (?,?,?,?,?,?, 'PENDING') ON CONFLICT(idempotency_key) DO NOTHING",
                        runId, no, channel, providerName(channel), key,
                        slotPrice(channel, channel.equals("IMAGE") ? imgRow : channel.equals("VIDEO") ? vidRow : audRow,
                            s.path("durationSec").asDouble()));
                    if (inserted == 1) additional += slotPrice(channel,
                        channel.equals("IMAGE") ? imgRow : channel.equals("VIDEO") ? vidRow : audRow,
                        s.path("durationSec").asDouble());
                }
            }

            if (additional == 0 || reserve(runId, additional)) return true;
            transaction.setRollbackOnly();
            return false;
        }));
        if (!reserved) {
            jdbc.update("UPDATE budget_token SET brake_status='BRAKED', update_time=CURRENT_TIMESTAMP WHERE run_id=?", runId);
            return failed(taskId, "BUDGET_BRAKE", "预算不足，硬刹车：need=" + need);
        }

        ObjectNode req = NF.objectNode();
        req.put("runNo", runNo);
        req.put("mode", sample ? "SAMPLE" : "FULL");
        ArrayNode arr = req.putArray("shots");
        for (JsonNode s : shots) {
            ObjectNode o = arr.addObject();
            o.put("shotNo", s.path("shotNo").asInt());
            o.put("durationSec", s.path("durationSec").asDouble());
            o.put("sceneLabel", s.path("sceneAnchor").asText().replace("@SCN_", ""));
            o.put("charsLabel", String.join(" / ", charsOf(s)));
            o.put("bestOf2", bestOf2.contains(s.path("shotNo").asInt()));
            if (s.path("chars").size() > 0) o.put("faceKey", s.path("chars").get(0).asText());
            if (s.has("dialogue")) o.set("dialogue", s.get("dialogue"));
        }
        req.set("keys", keys);

        // 提交超时并不能证明平台未受理，保留预占等待原任务回执。
        gateway.post("/media/submit", req);
        crashIf("after_submit", runId);
        Map<String, JsonNode> done = awaitTasks(runNo, allKeys);
        crashIf("before_ingest", runId);
        ArrayNode tasks = NF.arrayNode();
        int actualTotal = tx.execute(transaction -> {
            int total = 0;
            for (String key : allKeys) {
                JsonNode task = done.get(key);
                tasks.add(task);
                total += settleTask(runId, key, task);
            }
            return total;
        });

        ObjectNode content = NF.objectNode();
        content.set("tasks", tasks);
        content.put("reserved", need);
        content.put("actual", actualTotal);
        content.put("mode", sample ? "SAMPLE" : "FULL");
        content.set("bestOf2Shots", NF.arrayNode().addAll(bestOf2.stream().map(NF::numberNode).toList()));
        return okWith(taskId, "media_" + (sample ? "sample" : "full"), runNo, sample ? "media.sample" : "media.full", content);
    }

    /** R5-5：指数退避轮询网关任务账本；全 SUCCEEDED 才返回；FAILED 即抛；超时抛悬挂（对账兜底）。 */
    private Map<String, JsonNode> awaitTasks(String runNo, List<String> keys) {
        ObjectNode req = NF.objectNode();
        req.put("runNo", runNo);
        ArrayNode ka = req.putArray("keys");
        keys.forEach(ka::add);
        long deadline = System.currentTimeMillis() + 120_000;
        long wait = 200;
        while (true) {
            JsonNode resp = gateway.post("/media/query", req);
            Map<String, JsonNode> done = new LinkedHashMap<>();
            boolean all = true;
            String err = null;
            for (JsonNode t : resp.path("tasks")) {
                String st = t.path("status").asText();
                if ("SUCCEEDED".equals(st)) done.put(t.path("key").asText(), t);
                else if ("REVIEW_REQUIRED".equals(st)) throw new IllegalStateException("供应商任务待核查，禁止重投: " + runNo);
                else if ("FAILED".equals(st)) err = t.path("error").asText();
                else all = false;
            }
            if (err != null) throw new IllegalStateException("供应商任务失败: " + err);
            if (all && done.size() == keys.size()) return done;
            if (System.currentTimeMillis() > deadline) {
                throw new IllegalStateException("悬挂任务轮询超时（gen_task 留 RUNNING，对账兜底回填）: " + runNo);
            }
            try {
                Thread.sleep(wait);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new IllegalStateException("轮询被中断", e);
            }
            wait = Math.min(wait * 2, 2000);
        }
    }

    private boolean hasLine(JsonNode shot) {
        return shot.has("dialogue") && !shot.path("dialogue").path("line").asText("").isEmpty();
    }

    private List<Integer> bestOf2Of(long runId) {
        String input = jdbc.queryForObject("SELECT input_json FROM wf_run WHERE id=?", String.class, runId);
        List<Integer> out = new ArrayList<>();
        if (input == null || input.isBlank()) return out;
        try {
            new com.fasterxml.jackson.databind.ObjectMapper().readTree(input).path("bestOf2Shots")
                .forEach(n -> out.add(n.asInt()));
        } catch (Exception e) {
            log.warn("input_json 解析失败: {}", e.getMessage());
        }
        return out;
    }

    /** R5-7：公共预估入口（价表 + 余额校验）。 */
    public JsonNode estimatePublic(String runNo) {
        long runId = runIdOf(runNo);
        return estimate(runNo, runId, "manual-estimate-" + runNo).path("artifacts").get(0).path("content");
    }

    /** R5-7：公共提交入口（幂等账本保护，重复调用不二次扣费）。 */
    public JsonNode submitPublic(String runNo, String mode) {
        long runId = runIdOf(runNo);
        String stage = jdbc.queryForObject("SELECT stage FROM wf_run WHERE id=?", String.class, runId);
        if (!"MEDIA".equals(stage)) throw new IllegalStateException("仅 MEDIA 运行可提交媒体: " + stage);
        boolean sample = "SAMPLE".equals(mode);
        JsonNode env = submit(runNo, runId, "manual-" + (sample ? "sample-" : "full-") + runNo, sample);
        if ("failed".equals(env.path("status").asText())) {
            throw new IllegalStateException(env.path("error").path("message").asText());
        }
        return env.path("artifacts").get(0).path("content");
    }

    private long runIdOf(String runNo) {
        return jdbc.queryForObject("SELECT id FROM wf_run WHERE run_no=?", Long.class, runNo);
    }

    private JsonNode identity(String runNo, long runId, String taskId) {
        Map<String, Object> sb = latestStoryboard(runId);
        long sbId = ((Number) sb.get("id")).longValue();
        long projectId = jdbc.queryForObject("SELECT project_id FROM wf_run WHERE id=?", Long.class, runId);
        ArrayNode checks = NF.arrayNode();
        List<Integer> red = new ArrayList<>();
        for (JsonNode s : shotsOf(sb)) {
            int no = s.path("shotNo").asInt();
            // 一期只度量主体（chars[0]，与 SHOT-SINGLE-SUBJECT 同口径）；多人帧逐脸关联留二期 VLM
            if (s.path("chars").size() == 0) continue;
            List<String> anchors = List.of(s.path("chars").get(0).asText());
            JsonNode resp = measureShot(runNo, no, anchors, projectId, sbId);
            checks.add(resp);
            for (JsonNode r : resp.path("results")) {
                if (!r.path("passed").asBoolean() && !red.contains(no)) red.add(no);
            }
        }
        ObjectNode content = NF.objectNode();
        content.set("checks", checks);
        ArrayNode redArr = content.putArray("redShots");
        red.forEach(redArr::add);
        if (!red.isEmpty()) {
            return failed(taskId, "IDENTITY_RED", "身份度量标红镜号: " + red + "（余弦/复核见 identity_check；无脸=无法验证，不假通过）");
        }
        return okWith(taskId, "identity_check", runNo, "media.identity", content);
    }

    /** 单镜身份度量（POST /api/shots/{shotId}/identity-check 与 DAG identity 步骤共用）。
     *  P10：multiFace=true 时度量该镜全部角色（多人帧逐脸关联），否则只度量主体 chars[0]。 */
    public JsonNode checkShot(long shotId) {
        return checkShot(shotId, false);
    }

    public JsonNode checkShot(long shotId, boolean multiFace) {
        long[] ctx = shotContext(shotId);
        int no = (int) ctx[1];
        JsonNode shot = shotOf(shotId);
        List<String> anchors = new ArrayList<>();
        JsonNode chars = shot.path("chars");
        if (multiFace) {
            chars.forEach(c -> anchors.add(c.asText()));
        } else if (chars.size() > 0) {
            anchors.add(chars.get(0).asText());   // 主体口径，同 DAG identity
        }
        if (anchors.isEmpty()) throw new IllegalStateException("镜头无角色锚点，无法做身份度量");
        JsonNode resp = measureShot(shotContextRunNo(shotId), no, anchors, ctx[2], ctx[0], multiFace);
        boolean red = false;
        for (JsonNode r : resp.path("results")) red |= !r.path("passed").asBoolean();
        ObjectNode out = NF.objectNode();
        out.put("shotId", shotId);
        out.set("measure", resp);
        out.put("red", red);
        out.put("multiFace", multiFace);
        return out;
    }

    /** P8/P9：单镜质量门（OCR 画面文字 + whisper 语音校对）；只读，不改变现有 identity 拦截口径。 */
    public JsonNode qualityCheck(long shotId) {
        long[] ctx = shotContext(shotId);
        int no = (int) ctx[1];
        String runNo = shotContextRunNo(shotId);
        JsonNode shot = shotOf(shotId);
        ObjectNode req = NF.objectNode();
        req.put("runNo", runNo);
        req.put("shotNo", no);
        ArrayNode expected = req.putArray("expected");
        String line = shot.path("dialogue").path("line").asText("");
        if (!line.isEmpty()) expected.add(line);
        req.put("dialogueLine", line);
        JsonNode resp = gateway.post("/media/quality", req);
        ObjectNode out = NF.objectNode();
        out.put("shotId", shotId);
        out.set("quality", resp);
        return out;

    }

    /** 单镜上下文：{sbId, shotNo, projectId, runId}。 */
    private long[] shotContext(long shotId) {
        Map<String, Object> shot = jdbc.queryForMap("SELECT * FROM shot_spec WHERE id=?", shotId);
        long sbId = ((Number) shot.get("storyboard_id")).longValue();
        int no = ((Number) shot.get("shot_no")).intValue();
        Map<String, Object> sb = jdbc.queryForMap("SELECT * FROM storyboard WHERE id=?", sbId);
        long runId = ((Number) sb.get("run_id")).longValue();
        long projectId = jdbc.queryForObject("SELECT project_id FROM wf_run WHERE id=?", Long.class, runId);
        return new long[]{sbId, no, projectId, runId};
    }

    private JsonNode shotOf(long shotId) {
        String spec = jdbc.queryForObject("SELECT spec_json FROM shot_spec WHERE id=?", String.class, shotId);
        try {
            return new com.fasterxml.jackson.databind.ObjectMapper().readTree(spec);
        } catch (Exception e) {
            throw new IllegalStateException("镜头规格解析失败", e);
        }
    }

    private String shotContextRunNo(long shotId) {
        long[] ctx = shotContext(shotId);
        List<String> mediaRuns = jdbc.queryForList(
            "SELECT run_no FROM wf_run WHERE project_id=? AND stage='MEDIA' ORDER BY id DESC LIMIT 1", String.class, ctx[2]);
        if (mediaRuns.isEmpty()) throw new IllegalStateException("项目尚无 MEDIA 运行，先提交出片再做质量检查");
        return mediaRuns.get(0);
    }

    private JsonNode measureShot(String runNo, int shotNo, List<String> anchors, long projectId, long sbId) {
        return measureShot(runNo, shotNo, anchors, projectId, sbId, false);
    }

    private JsonNode measureShot(String runNo, int shotNo, List<String> anchors, long projectId, long sbId, boolean multiFace) {
        ObjectNode req = NF.objectNode();
        req.put("runNo", runNo);
        req.put("shotNo", shotNo);
        ArrayNode arr = req.putArray("anchors");
        anchors.forEach(arr::add);
        ObjectNode refs = req.putObject("refs");
        for (String a : anchors) {
            List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT ri.image_ref FROM asset_anchor a JOIN asset_ref_image ri ON ri.anchor_id=a.id " +
                "WHERE a.project_id=? AND a.anchor_code=? AND ri.view='FRONT' AND ri.is_deleted=0 AND a.is_deleted=0", projectId, a);
            if (!rows.isEmpty()) refs.put(a, (String) rows.get(0).get("image_ref"));
        }
        if (multiFace) req.put("multiFace", true);
        JsonNode resp = gateway.post("/media/identity", req);
        List<Long> shotIds = jdbc.queryForList("SELECT id FROM shot_spec WHERE storyboard_id=? AND shot_no=?", Long.class, sbId, shotNo);
        Long shotId = shotIds.isEmpty() ? null : shotIds.get(0);
        for (JsonNode r : resp.path("results")) {
            List<Long> aids = jdbc.queryForList("SELECT id FROM asset_anchor WHERE project_id=? AND anchor_code=?",
                Long.class, projectId, r.path("anchor").asText());
            if (shotId == null || aids.isEmpty()) continue;
            jdbc.update("DELETE FROM identity_check WHERE shot_id=? AND anchor_id=?", shotId, aids.get(0));
            jdbc.update("INSERT INTO identity_check (shot_id, anchor_id, face_found, cos_sim, vlm_verdict, passed) VALUES (?,?,?,?,?,?)",
                shotId, aids.get(0), r.path("faceFound").asBoolean() ? 1 : 0,
                r.hasNonNull("cosSim") ? r.path("cosSim").asDouble() : null,
                r.hasNonNull("vlmVerdict") ? r.path("vlmVerdict").asText() : null,
                r.path("passed").asBoolean() ? 1 : 0);
        }
        return resp;
    }

    private JsonNode edit(String runNo, long runId, String taskId) {
        Map<String, Object> sb = latestStoryboard(runId);
        String sbFp = (String) sb.get("content_fp");
        String editKey = IdempotencyKeys.derive(runNo, "media.EDIT", 0, sbFp);
        jdbc.update("INSERT INTO gen_task (run_id, shot_no, channel, provider, idempotency_key, est_credit, status) " +
            "VALUES (?,0,'EDIT','mock-edit',?,0,'PENDING') ON CONFLICT(idempotency_key) DO NOTHING", runId, editKey);
        ObjectNode req = NF.objectNode();
        req.put("runNo", runNo);
        req.put("aigcLabel", "AI生成");
        req.put("key", editKey);
        ArrayNode arr = req.putArray("shots");
        for (JsonNode s : shotsOf(sb)) {
            ObjectNode o = arr.addObject();
            o.put("shotNo", s.path("shotNo").asInt());
            o.put("durationSec", s.path("durationSec").asDouble());
            if (s.has("dialogue")) o.set("dialogue", s.get("dialogue"));
        }
        JsonNode resp = gateway.post("/media/edit", req);
        String path = resp.path("path").asText();
        if (!Path.of(path).toFile().exists()) {
            return failed(taskId, "FILM_MISSING", "成片文件不存在: " + path);
        }
        jdbc.update("UPDATE gen_task SET submit_id=?, status='SUCCEEDED', actual_credit=0, update_time=CURRENT_TIMESTAMP WHERE idempotency_key=?",
            "mock-" + editKey.substring(0, 10), editKey);
        ObjectNode content = NF.objectNode();
        content.set("film", resp);
        return okWith(taskId, "film", runNo, "media.edit", content);
    }

    private JsonNode reconcile(String runNo, long runId, String taskId) {
        // R5-5 悬挂兜底：非 SUCCEEDED 的账本任务再查网关一次，已完成即回填（不二次扣费：键不变）
        List<Map<String, Object>> hanging = jdbc.queryForList(
            "SELECT idempotency_key AS k FROM gen_task WHERE run_id=? AND status<>'SUCCEEDED' AND is_deleted=0", runId);
        if (!hanging.isEmpty()) {
            ObjectNode q = NF.objectNode();
            q.put("runNo", runNo);
            ArrayNode ka = q.putArray("keys");
            hanging.forEach(h -> ka.add((String) h.get("k")));
            try {
                JsonNode resp = gateway.post("/media/query", q);
                for (JsonNode t : resp.path("tasks")) {
                    if (!"SUCCEEDED".equals(t.path("status").asText())) continue;
                    String key = t.path("key").asText();
                    tx.executeWithoutResult(transaction -> settleTask(runId, key, t));
                }
            } catch (RuntimeException e) {
                log.warn("对账悬挂回查失败（保留 RUNNING 待下轮）: {}", e.getMessage());
            }
        }
        if (jdbc.queryForObject("SELECT count(*) FROM gen_task WHERE run_id=? AND status<>'SUCCEEDED' AND is_deleted=0",
                Integer.class, runId) > 0) return failed(taskId, "REVIEW_REQUIRED", "存在未结算任务，待核查");
        Map<String, Object> sums = jdbc.queryForMap(
            "SELECT COALESCE(SUM(est_credit),0) AS est, COALESCE(SUM(actual_credit),0) AS act FROM gen_task WHERE run_id=? AND is_deleted=0", runId);
        int est = ((Number) sums.get("est")).intValue();
        int act = ((Number) sums.get("act")).intValue();
        List<Map<String, Object>> detail = jdbc.queryForList(
            "SELECT shot_no AS shotNo, channel, est_credit AS est, actual_credit AS actual FROM gen_task WHERE run_id=? ORDER BY shot_no, channel", runId);
        String detailJson = com.huanmu.control.engine.CanonicalJson.write(detail);
        jdbc.update("INSERT INTO reconcile_record (run_id, est_total, actual_total, diff, diff_detail) VALUES (?,?,?,?,?) " +
            "ON CONFLICT(run_id) DO UPDATE SET est_total=excluded.est_total, actual_total=excluded.actual_total, diff=excluded.diff, diff_detail=excluded.diff_detail",
            runId, est, act, act - est, detailJson);
        jdbc.update("UPDATE wf_run SET spent_credit=?, update_time=CURRENT_TIMESTAMP WHERE id=?", act, runId);
        ObjectNode content = NF.objectNode();
        content.put("estTotal", est);
        content.put("actualTotal", act);
        content.put("diff", act - est);
        try {
            content.set("diffDetail", new com.fasterxml.jackson.databind.ObjectMapper().readTree(detailJson));
        } catch (Exception e) {
            content.putArray("diffDetail");
        }
        return okWith(taskId, "reconcile", runNo, "media.reconcile", content);
    }

    // ---------- 预算 / 账本 ----------

    /** R6-8① 崩溃钩子（测试专用）：run input_json.crashPoint 命中即 halt(93)，模拟三点位 kill。
     *  一次性闩：触发前落 flag 文件，续跑不再二次 halt（崩溃恢复语义）。 */
    private void crashIf(String point, long runId) {
        String ij = jdbc.queryForObject("SELECT input_json FROM wf_run WHERE id=?", String.class, runId);
        if (ij == null || ij.isBlank()) return;
        try {
            String cp = new com.fasterxml.jackson.databind.ObjectMapper().readTree(ij).path("crashPoint").asText("");
            if (!point.equals(cp)) return;
            String runNo = jdbc.queryForObject("SELECT run_no FROM wf_run WHERE id=?", String.class, runId);
            java.nio.file.Path flag = java.nio.file.Path.of("D:/dev/ideaWork/aigc-manju/data/runs", runNo, "crash-" + point + ".flag");
            if (java.nio.file.Files.exists(flag)) return;
            java.nio.file.Files.createDirectories(flag.getParent());
            java.nio.file.Files.writeString(flag, point);
            log.warn("R6-8 崩溃钩子触发: {} runNo={}", point, runNo);
            Runtime.getRuntime().halt(93);
        } catch (Exception e) {
            log.warn("crashPoint 解析失败（忽略）: {}", e.getMessage());
        }
    }

    private boolean reserve(long runId, int amount) {
        return Boolean.TRUE.equals(tx.execute(s -> {
            for (int i = 0; i < 5; i++) {
                Map<String, Object> bt = jdbc.queryForMap("SELECT * FROM budget_token WHERE run_id=?", runId);
                int version = ((Number) bt.get("version")).intValue();
                int reserved = ((Number) bt.get("reserved_credit")).intValue();
                int limit = ((Number) bt.get("limit_credit")).intValue();
                if (!"OPEN".equals(bt.get("brake_status")) || ((Number) bt.get("actual_credit")).intValue() + reserved + amount > limit) return false;
                int updated = jdbc.update(
                    "UPDATE budget_token SET reserved_credit=?, version=version+1, update_time=CURRENT_TIMESTAMP WHERE run_id=? AND version=?",
                    reserved + amount, runId, version);
                if (updated == 1) return true;
            }
            return false;
        }));
    }

    /** 条件更新与预算结算在同一事务内，重复回执不能二次扣款。 */
    private int settleTask(long runId, String key, JsonNode task) {
        JsonNode credit = task.path("actualCredit");
        if (!credit.isIntegralNumber() || !credit.canConvertToInt() || credit.asInt() < 0)
            throw new IllegalStateException("实扣金额待核查");
        int actual = credit.asInt();
        int changed = jdbc.update("UPDATE gen_task SET submit_id=?, status='SUCCEEDED', actual_credit=?, " +
            "update_time=CURRENT_TIMESTAMP WHERE run_id=? AND idempotency_key=? AND status<>'SUCCEEDED'",
            task.path("submitId").asText(), actual, runId, key);
        if (changed == 0) return 0;
        jdbc.update("UPDATE budget_token SET reserved_credit=MAX(0,reserved_credit-" +
            "(SELECT est_credit FROM gen_task WHERE idempotency_key=?)), actual_credit=actual_credit+?, " +
            "version=version+1, update_time=CURRENT_TIMESTAMP WHERE run_id=?", key, actual, runId);
        return actual;
    }

    private boolean ledgerDone(long runId, int shotNo) {
        Integer n = jdbc.queryForObject(
            "SELECT COUNT(*) FROM gen_task WHERE run_id=? AND shot_no=? AND status='SUCCEEDED'", Integer.class, runId, shotNo);
        return n != null && n >= 2;   // IMAGE+VIDEO 都成功
    }

    /** R8-T2：价表供应商随 HUANMU_PROVIDER_<channel> 环境切换（mock 默认 / jimeng / 自定义名）。 */
    private String providerName(String channel) {
        String env = System.getenv("HUANMU_PROVIDER_" + channel);
        if (env == null || env.isBlank() || env.equals("mock")) return "mock-" + channel.toLowerCase();
        if (env.equals("jimeng")) return "jimeng-" + channel.toLowerCase();
        return env;
    }

    /** R8-T2：返回 {单价, 是否 per_sec}；per_sec 按时长计价（Seedance 实测 2 积分/s）。 */
    private double[] priceRow(String channel) {
        String prov = providerName(channel);
        return jdbc.queryForObject(
            "SELECT credit_per_unit, unit FROM price_table WHERE provider=? AND channel=? AND is_deleted=0 ORDER BY effective_from DESC LIMIT 1",
            (rs, i) -> new double[]{rs.getDouble(1), "per_sec".equals(rs.getString(2)) ? 1 : 0}, prov, channel);
    }

    private int slotPrice(String channel, double[] row, double durationSec) {
        return row[1] == 1 ? (int) (row[0] * Math.max("jimeng-video".equals(providerName(channel)) ? 5 : 4, Math.ceil(durationSec))) : (int) row[0];
    }

    // ---------- 产物读取 ----------

    private Map<String, Object> latestStoryboard(long runId) {
        long projectId = jdbc.queryForObject("SELECT project_id FROM wf_run WHERE id=?", Long.class, runId);
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT av.* FROM artifact_version av JOIN wf_run r ON r.id=av.run_id " +
            "WHERE r.project_id=? AND av.artifact_type='storyboard' AND av.is_deleted=0 ORDER BY av.id DESC LIMIT 1", projectId);
        if (rows.isEmpty()) throw new IllegalStateException("项目无分镜产物（先跑 BOARD 阶段）");
        return rows.get(0);
    }

    private JsonNode shotsOf(Map<String, Object> sbRow) {
        try {
            JsonNode content = new com.fasterxml.jackson.databind.ObjectMapper().readTree((String) sbRow.get("content_json"));
            return content.path("shots");
        } catch (Exception e) {
            throw new IllegalStateException("分镜产物解析失败", e);
        }
    }

    private List<String> charsOf(JsonNode shot) {
        List<String> out = new ArrayList<>();
        shot.path("chars").forEach(c -> out.add(c.asText().replace("@CHR_", "")));
        return out;
    }

    // ---------- 结果信封 ----------

    private ObjectNode ok(String taskId) {
        ObjectNode n = NF.objectNode();
        n.put("schemaVersion", "1.0");
        n.put("taskId", taskId);
        n.put("status", "ok");
        return n;
    }

    private ObjectNode okWith(String taskId, String type, String runNo, String stepKey, JsonNode content) {
        ObjectNode n = ok(taskId);
        ArrayNode arts = n.putArray("artifacts");
        ObjectNode a = arts.addObject();
        a.put("artifactType", type);
        a.put("refUri", "ref://" + type + "/" + runNo + "/" + stepKey);
        a.set("content", content);
        return n;
    }

    private ObjectNode failed(String taskId, String code, String msg) {
        ObjectNode n = ok(taskId);
        n.put("status", "failed");
        ObjectNode err = n.putObject("error");
        err.put("code", code);
        err.put("message", msg == null ? "" : msg);
        return n;
    }
}