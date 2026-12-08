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
        ObjectNode req = NF.objectNode();
        req.put("shotCount", shots.size());
        req.putArray("bestOf2Shots");
        JsonNode est = gateway.post("/media/estimate", req);
        ObjectNode content = NF.objectNode();
        content.put("storyboardRef", (String) sb.get("ref_uri"));
        content.set("estCredit", est.get("estCredit"));
        content.set("breakdown", est.get("breakdown"));
        return okWith(taskId, "media_estimate", runNo, "media.estimate", content);
    }

    private JsonNode submit(String runNo, long runId, String taskId, boolean sample) {
        Map<String, Object> sb = latestStoryboard(runId);
        JsonNode allShots = shotsOf(sb);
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
        int imgPrice = unitPrice("IMAGE"), vidPrice = unitPrice("VIDEO");
        int need = shots.size() * (imgPrice + vidPrice);

        // 预占（乐观锁 + 硬刹车）
        boolean reserved = reserve(runId, need);
        if (!reserved) {
            jdbc.update("UPDATE budget_token SET brake_status='BRAKED', update_time=CURRENT_TIMESTAMP WHERE run_id=?", runId);
            return failed(taskId, "BUDGET_BRAKE", "预算不足，硬刹车：need=" + need);
        }

        // 账本 + 幂等键（提交前查账）
        ObjectNode keys = NF.objectNode();
        for (JsonNode s : shots) {
            int no = s.path("shotNo").asInt();
            for (String ch : new String[]{"IMAGE", "VIDEO"}) {
                String key = IdempotencyKeys.derive(runNo, "media." + ch + "." + no, 0, sbFp);
                keys.put(no + ":" + ch, key);
                Integer done = jdbc.queryForObject(
                    "SELECT COUNT(*) FROM gen_task WHERE idempotency_key=? AND status='SUCCEEDED'", Integer.class, key);
                if (done != null && done > 0) continue;   // 已提交成功：不重复扣费
                jdbc.update("INSERT INTO gen_task (run_id, shot_no, channel, provider, idempotency_key, est_credit, status) " +
                    "VALUES (?,?,?,?,?,?, 'PENDING') ON CONFLICT(idempotency_key) DO NOTHING",
                    runId, no, ch, ch.equals("IMAGE") ? "mock-image" : "mock-video", key,
                    ch.equals("IMAGE") ? imgPrice : vidPrice);
            }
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
            if (s.path("chars").size() > 0) o.put("faceKey", s.path("chars").get(0).asText());
            if (s.has("dialogue")) o.set("dialogue", s.get("dialogue"));
        }
        req.set("keys", keys);

        JsonNode resp;
        try {
            resp = gateway.post("/media/submit", req);
        } catch (RuntimeException e) {
            release(runId, need);   // 提交失败释放预占（DISPATCH/账本已落库，续跑按幂等键查账）
            throw e;
        }

        // 实扣回填 + 释放预占
        int actualTotal = 0;
        ArrayNode tasks = NF.arrayNode();
        for (JsonNode t : resp.path("tasks")) {
            int no = t.path("shotNo").asInt();
            String ch = t.path("channel").asText();
            int actual = t.path("actualCredit").asInt();
            String key = keys.path(no + ":" + ch).asText();
            jdbc.update("UPDATE gen_task SET submit_id=?, status='SUCCEEDED', actual_credit=?, update_time=CURRENT_TIMESTAMP WHERE idempotency_key=?",
                t.path("submitId").asText(), actual, key);
            actualTotal += actual;
            tasks.add(t);
        }
        settle(runId, need, actualTotal);

        ObjectNode content = NF.objectNode();
        content.set("tasks", tasks);
        content.put("reserved", need);
        content.put("actual", actualTotal);
        content.put("mode", sample ? "SAMPLE" : "FULL");
        return okWith(taskId, "media_" + (sample ? "sample" : "full"), runNo, sample ? "media.sample" : "media.full", content);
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

    /** 单镜身份度量（POST /api/shots/{shotId}/identity-check 与 DAG identity 步骤共用）。 */
    public JsonNode checkShot(long shotId) {
        Map<String, Object> shot = jdbc.queryForMap("SELECT * FROM shot_spec WHERE id=?", shotId);
        long sbId = ((Number) shot.get("storyboard_id")).longValue();
        int no = ((Number) shot.get("shot_no")).intValue();
        Map<String, Object> sb = jdbc.queryForMap("SELECT * FROM storyboard WHERE id=?", sbId);
        long runId = ((Number) sb.get("run_id")).longValue();
        long projectId = jdbc.queryForObject("SELECT project_id FROM wf_run WHERE id=?", Long.class, runId);
        // 首帧文件在 MEDIA run 目录（分镜稿挂在 BOARD run 下，不能拿它的 runNo 找媒体）
        List<String> mediaRuns = jdbc.queryForList(
            "SELECT run_no FROM wf_run WHERE project_id=? AND stage='MEDIA' ORDER BY id DESC LIMIT 1", String.class, projectId);
        if (mediaRuns.isEmpty()) throw new IllegalStateException("项目尚无 MEDIA 运行，先提交出片再做身份度量");
        String runNo = mediaRuns.get(0);
        List<String> anchors = new ArrayList<>();
        try {
            JsonNode chars = new com.fasterxml.jackson.databind.ObjectMapper()
                .readTree((String) shot.get("spec_json")).path("chars");
            if (chars.size() > 0) anchors.add(chars.get(0).asText());   // 主体口径，同 DAG identity
        } catch (Exception e) {
            throw new IllegalStateException("镜头规格解析失败", e);
        }
        if (anchors.isEmpty()) throw new IllegalStateException("镜头无角色锚点，无法做身份度量");
        JsonNode resp = measureShot(runNo, no, anchors, projectId, sbId);
        boolean red = false;
        for (JsonNode r : resp.path("results")) red |= !r.path("passed").asBoolean();
        ObjectNode out = NF.objectNode();
        out.put("shotId", shotId);
        out.set("measure", resp);
        out.put("red", red);
        return out;
    }

    private JsonNode measureShot(String runNo, int shotNo, List<String> anchors, long projectId, long sbId) {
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
        ObjectNode req = NF.objectNode();
        req.put("runNo", runNo);
        req.put("aigcLabel", "AI生成");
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
        ObjectNode content = NF.objectNode();
        content.set("film", resp);
        return okWith(taskId, "film", runNo, "media.edit", content);
    }

    private JsonNode reconcile(String runNo, long runId, String taskId) {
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

    private boolean reserve(long runId, int amount) {
        return Boolean.TRUE.equals(tx.execute(s -> {
            for (int i = 0; i < 5; i++) {
                Map<String, Object> bt = jdbc.queryForMap("SELECT * FROM budget_token WHERE run_id=?", runId);
                int version = ((Number) bt.get("version")).intValue();
                int reserved = ((Number) bt.get("reserved_credit")).intValue();
                int limit = ((Number) bt.get("limit_credit")).intValue();
                if (!"OPEN".equals(bt.get("brake_status")) || reserved + amount > limit) return false;
                int updated = jdbc.update(
                    "UPDATE budget_token SET reserved_credit=?, version=version+1, update_time=CURRENT_TIMESTAMP WHERE run_id=? AND version=?",
                    reserved + amount, runId, version);
                if (updated == 1) return true;
            }
            return false;
        }));
    }

    private void release(long runId, int amount) {
        tx.executeWithoutResult(s -> jdbc.update(
            "UPDATE budget_token SET reserved_credit=MAX(0,reserved_credit-?), version=version+1, update_time=CURRENT_TIMESTAMP WHERE run_id=?",
            amount, runId));
    }

    private void settle(long runId, int reservedAmount, int actual) {
        tx.executeWithoutResult(s -> jdbc.update(
            "UPDATE budget_token SET reserved_credit=MAX(0,reserved_credit-?), actual_credit=actual_credit+?, version=version+1, update_time=CURRENT_TIMESTAMP WHERE run_id=?",
            reservedAmount, actual, runId));
    }

    private boolean ledgerDone(long runId, int shotNo) {
        Integer n = jdbc.queryForObject(
            "SELECT COUNT(*) FROM gen_task WHERE run_id=? AND shot_no=? AND status='SUCCEEDED'", Integer.class, runId, shotNo);
        return n != null && n >= 2;   // IMAGE+VIDEO 都成功
    }

    private int unitPrice(String channel) {
        String prov = channel.equals("IMAGE") ? "mock-image" : "mock-video";
        Double p = jdbc.queryForObject(
            "SELECT credit_per_unit FROM price_table WHERE provider=? AND channel=? AND is_deleted=0 ORDER BY effective_from DESC LIMIT 1",
            Double.class, prov, channel);
        return p == null ? 0 : p.intValue();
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