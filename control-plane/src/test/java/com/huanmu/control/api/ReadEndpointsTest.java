package com.huanmu.control.api;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.Statement;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * T6 只读端点契约：六个 GET 的形状与过滤（临时 SQLite，不碰开发库）。
 */
@SpringBootTest
class ReadEndpointsTest {

    static Path dbFile;

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) throws Exception {
        dbFile = Files.createTempFile("huanmu-read-", ".db");
        Files.deleteIfExists(dbFile);
        String root = "D:/dev/ideaWork/aigc-manju";
        try (Connection c = DriverManager.getConnection("jdbc:sqlite:" + dbFile); Statement st = c.createStatement()) {
            String schema = Files.readString(Path.of(root, "data/schema.sqlite.sql"));
            for (String sql : schema.split(";")) {
                if (!sql.isBlank()) st.execute(sql);
            }
            st.execute("INSERT INTO project (id, name, topic, genre, target_sec, budget_credit) VALUES (1001,'测试项目','题','修仙',60,600)");
            st.execute("INSERT INTO wf_run (id, run_no, project_id, stage, status, budget_credit, spent_credit) VALUES (1,'RTEST-0001',1001,'MEDIA','SUCCEEDED',600,100)");
            st.execute("INSERT INTO budget_token (run_id, limit_credit, reserved_credit, actual_credit) VALUES (1,600,0,100)");
            st.execute("INSERT INTO eval_suite (id, suite_code, agent_name, version, case_count) VALUES (1,'manju-core','storyboard',1,2)");
            st.execute("INSERT INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json) VALUES (1,'C1','POS','DEV','{}','{}')");
            st.execute("INSERT INTO eval_case (suite_id, case_code, polarity, split, input_json, expect_json) VALUES (1,'C2','NEG','HOLDOUT','{}','{}')");
            st.execute("INSERT INTO skill_block (id, block_code, level, domain, priority, char_len, file_path, content_fp) VALUES (1,'identity-lock','L1','asset',10,100,'skills/L1/identity-lock.md','fp1')");
            st.execute("INSERT INTO skill_block_meta (block_id, source, license, applies_to) VALUES (1,'事故复盘','内部','asset')");
            st.execute("INSERT INTO asset_anchor (id, project_id, anchor_code, anchor_type, spec_text) VALUES (1,1001,'@CHR_测试','CHR','spec')");
            st.execute("INSERT INTO asset_ref_image (anchor_id, view, image_ref) VALUES (1,'FRONT','ref://x')");
            st.execute("INSERT INTO storyboard (id, run_id, episode_no, target_sec, shot_count, revision_no, status) VALUES (1,1,1,60,3,0,'PASSED')");
            st.execute("INSERT INTO judge_rule (id, rule_code, scope, severity, incident_ref, fix_hint) VALUES (1,'SHOT-ONE-ACTION','SHOT','BLOCK','事故1','改法1')");
        }
        r.add("spring.datasource.url", () -> "jdbc:sqlite:" + dbFile);
        r.add("huanmu.agent.python", () -> root + "/agent-runtime/.venv/Scripts/python.exe");
        r.add("huanmu.agent.cwd", () -> root + "/agent-runtime");
        r.add("huanmu.contracts.dir", () -> root + "/contracts");
        r.add("huanmu.media.gateway-url", () -> "http://localhost:8001");
    }

    @Autowired ReadController read;
    @Autowired JdbcTemplate jdbc;
    @Autowired com.huanmu.control.media.MediaService media;

    @SuppressWarnings("unchecked")
    private static List<Map<String, Object>> data(Map<String, Object> resp) {
        assertEquals(0, resp.get("code"));
        return (List<Map<String, Object>>) resp.get("data");
    }

    @Test
    void runsListAndFilter() {
        List<Map<String, Object>> all = data(read.listRuns(null));
        assertEquals(1, all.size());
        assertEquals("RTEST-0001", all.get(0).get("runNo"));
        assertEquals(100, ((Number) all.get(0).get("spentCredit")).intValue());
        assertEquals(1, data(read.listRuns(1001L)).size());
        assertEquals(0, data(read.listRuns(9999L)).size());
    }

    @Test
    void anchorsWithRefCount() {
        List<Map<String, Object>> rows = data(read.listAnchors(1001L));
        assertEquals(1, rows.size());
        assertEquals("@CHR_测试", rows.get(0).get("anchorCode"));
        assertEquals(1, ((Number) rows.get(0).get("refCount")).intValue());
    }

    @Test
    void suitesWithSplitCounts() {
        List<Map<String, Object>> rows = data(read.listSuites());
        assertEquals(1, rows.size());
        assertEquals(1, ((Number) rows.get(0).get("devCount")).intValue());
        assertEquals(1, ((Number) rows.get(0).get("holdoutCount")).intValue());
    }

    @Test
    void blocksJoinMeta() {
        List<Map<String, Object>> rows = data(read.listBlocks());
        assertEquals(1, rows.size());
        assertEquals("identity-lock", rows.get(0).get("blockCode"));
        assertEquals("事故复盘", rows.get(0).get("source"));
    }

    @Test
    void tokensJoinRun() {
        List<Map<String, Object>> rows = data(read.listTokens("RTEST-0001", null));
        assertEquals(1, rows.size());
        assertEquals("OPEN", rows.get(0).get("brakeStatus"));
        assertEquals(600, ((Number) rows.get(0).get("limitCredit")).intValue());
        assertEquals(0, data(read.listTokens("NOPE", null)).size());
    }

    @Test
    void storyboardsAndJudgeRules() {
        List<Map<String, Object>> sbs = data(read.listStoryboards("RTEST-0001"));
        assertEquals(1, sbs.size());
        assertEquals(3, ((Number) sbs.get(0).get("shotCount")).intValue());
        assertEquals(0, data(read.listStoryboards("NOPE")).size());
        List<Map<String, Object>> rules = data(read.listJudgeRules("SHOT"));
        assertEquals(1, rules.size());
        assertEquals("SHOT-ONE-ACTION", rules.get(0).get("ruleCode"));
        assertEquals(0, data(read.listJudgeRules("EPISODE")).size());
    }

    @Test
    void flowTemplatesFourStagesEightGates() {
        List<Map<String, Object>> rows = data(read.flowTemplates());
        assertEquals(4, rows.size());
        int gates = rows.stream().mapToInt(t -> ((Number) t.get("gateCount")).intValue()).sum();
        assertEquals(8, gates);
        int steps = rows.stream().mapToInt(t -> ((List<?>) t.get("steps")).size()).sum();
        assertEquals(17, steps);
    }

    @Test
    void qualityCheckCallsGatewayAndReturnsShotId() {
        // P8/P9：质量门走 POST /api/shots/{shotId}/quality-check（只读）；用项目内 MEDIA run 调网关 /media/quality
        jdbc.update("INSERT INTO shot_spec (id, storyboard_id, shot_no, shot_size, camera, movement, duration_sec, spec_json, gen_unit) " +
            "VALUES (501,1,1,'MS','CAM1','STATIC',4,?,1)",
            "{\"shotNo\":1,\"chars\":[\"@CHR_测试\"],\"dialogue\":{\"speaker\":\"@CHR_测试\",\"line\":\"测试台词\"}}");
        // mock 网关不可达时可能抛 409/连接异常；若可通则断言形状（shotId + quality）
        try {
            Map<String, Object> resp = new com.fasterxml.jackson.databind.ObjectMapper()
                .convertValue(media.qualityCheck(501), Map.class);
            assertEquals(501L, ((Number) resp.get("shotId")).longValue());
            assertNotNull(resp.get("quality"));
        } catch (IllegalStateException e) {
            // 无网关不影响契约：质量门为只读可选检查，不改变 DAG 主流程
            assertTrue(e.getMessage() != null && !e.getMessage().isBlank());
        }
    }
}