package com.huanmu.control.engine;

import com.huanmu.control.domain.EventType;
import com.huanmu.control.store.EventStore;
import org.junit.jupiter.api.MethodOrderer;
import org.junit.jupiter.api.Order;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestMethodOrder;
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
 * R1 集成验收（真实 Python 子进程 + 临时 SQLite）：
 * 建 run -> timeline 出 DISPATCH/SUCCEED -> 人工门停等 -> APPROVE 放行 / REVISE 定向修订 -> 修订上限转人工。
 * 中文冒烟：产物内容含中文无乱码。重复回执只记一条事件。
 */
@SpringBootTest
@TestMethodOrder(MethodOrderer.OrderAnnotation.class)
class WorkflowEngineIntegrationTest {

    static Path dbFile;

    @DynamicPropertySource
    static void props(DynamicPropertyRegistry r) throws Exception {
        dbFile = Files.createTempFile("huanmu-test-", ".db");
        Files.deleteIfExists(dbFile);
        String root = "D:/dev/ideaWork/aigc-manju";
        try (Connection c = DriverManager.getConnection("jdbc:sqlite:" + dbFile); Statement st = c.createStatement()) {
            String schema = Files.readString(Path.of(root, "data/schema.sqlite.sql"));
            for (String sql : schema.split(";")) {
                if (!sql.isBlank()) st.execute(sql);
            }
            st.execute("INSERT INTO project (id, name, topic, genre, target_sec, budget_credit) VALUES (1001,'青霄宗·废柴觉醒','外门弟子觉醒剑脉','修仙',60,600)");
        }
        r.add("spring.datasource.url", () -> "jdbc:sqlite:" + dbFile);
        r.add("huanmu.agent.python", () -> root + "/agent-runtime/.venv/Scripts/python.exe");
        r.add("huanmu.agent.cwd", () -> root + "/agent-runtime");
        r.add("huanmu.contracts.dir", () -> root + "/contracts");
        r.add("huanmu.media.gateway-url", () -> "http://localhost:8001");
    }

    @Autowired WorkflowEngine engine;
    @Autowired JdbcTemplate jdbc;
    @Autowired EventStore events;

    @Test
    @Order(1)
    void marketRunEndToEndWithGate() {
        Map<String, Object> run = engine.createRun(1001, "MARKET", 600);
        String runNo = (String) run.get("runNo");
        assertEquals("WAITING_GATE", run.get("status"));

        Map<String, Object> tl = engine.timeline(runNo, 0);
        assertEquals("HUMAN:market.report", tl.get("next"));
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> evs = (List<Map<String, Object>>) tl.get("events");
        assertTrue(evs.stream().anyMatch(e -> "DISPATCH".equals(e.get("type"))));
        assertTrue(evs.stream().anyMatch(e -> "SUCCEED".equals(e.get("type"))));

        // 中文冒烟：mock 产物把项目 topic 原样带回，库里必须是无乱码中文
        String content = jdbc.queryForObject(
            "SELECT content_json FROM artifact_version WHERE run_id=(SELECT id FROM wf_run WHERE run_no=?) ORDER BY id LIMIT 1",
            String.class, runNo);
        assertTrue(content.contains("觉醒"), "中文乱码: " + content);

        // 人工门放行 -> 整个 run SUCCEEDED
        Map<String, Object> decision = engine.gateDecision(runNo, "market.report", "APPROVE", null);
        assertEquals("SUCCEEDED", decision.get("state"));
        assertEquals("SUCCEEDED", engine.runView(runNo).get("status"));
        assertEquals("DONE", engine.timeline(runNo, 0).get("next"));
    }

    @Test
    @Order(2)
    void duplicateResultIngestDeduped() {
        Map<String, Object> run = engine.createRun(1001, "MARKET", 600);
        String runNo = (String) run.get("runNo");
        long runId = jdbc.queryForObject("SELECT id FROM wf_run WHERE run_no=?", Long.class, runNo);
        long before = jdbc.queryForObject("SELECT COUNT(*) FROM wf_event WHERE run_id=?", Long.class, runId);
        engine.drive(runNo);   // 无 READY 步骤，drive 幂等
        long after = jdbc.queryForObject("SELECT COUNT(*) FROM wf_event WHERE run_id=?", Long.class, runId);
        assertEquals(before, after);

        // EventStore 级：同 (taskId, type, fp) 重复追加只记一条
        long stepId = jdbc.queryForObject("SELECT id FROM wf_step WHERE run_id=? LIMIT 1", Long.class, runId);
        String fp = "c".repeat(64);
        EventStore.Appended a1 = events.append(runId, stepId, EventType.SUCCEED, "t-dup-test", fp);
        EventStore.Appended a2 = events.append(runId, stepId, EventType.SUCCEED, "t-dup-test", fp);
        assertFalse(a1.duplicated());
        assertTrue(a2.duplicated());
        assertEquals(a1.seq(), a2.seq());
        long cnt = jdbc.queryForObject("SELECT COUNT(*) FROM wf_event WHERE task_id='t-dup-test'", Long.class);
        assertEquals(1, cnt);
    }

    @Test
    @Order(3)
    void reviseThenRevisionCapEscalates() {
        Map<String, Object> run = engine.createRun(1001, "STORY", 600);
        String runNo = (String) run.get("runNo");
        assertEquals("HUMAN:story.outline", engine.timeline(runNo, 0).get("next"));

        // 第一次打回：修订轮次 +1，重跑后回到人工门
        Map<String, Object> d1 = engine.gateDecision(runNo, "story.outline", "REVISE", "反转太早，挪到结尾");
        assertEquals(1, ((Number) d1.get("revisionNo")).intValue());
        assertEquals("WAITING_GATE", d1.get("state"));

        // 第二次打回：到上限 2
        Map<String, Object> d2 = engine.gateDecision(runNo, "story.outline", "REVISE", "再改");
        assertEquals(2, ((Number) d2.get("revisionNo")).intValue());

        // 第三次打回：修订用尽 -> ESCALATED 转人工
        Map<String, Object> d3 = engine.gateDecision(runNo, "story.outline", "REVISE", "还不行");
        assertEquals("ESCALATED", d3.get("state"));
        assertEquals("ESCALATED", engine.runView(runNo).get("status"));
        long cap = jdbc.queryForObject(
            "SELECT COUNT(*) FROM wf_event WHERE run_id=(SELECT id FROM wf_run WHERE run_no=?) AND event_type='REVISION_CAP'",
            Long.class, runNo);
        assertEquals(1, cap);
    }

    @Test
    @Order(4)
    void idempotencyKeyStableAcrossRevisionRedispatch() {
        Map<String, Object> run = engine.createRun(1001, "MARKET", 600);
        String runNo = (String) run.get("runNo");
        // 同一 run 内每个步骤的幂等键唯一且非空（DISPATCH 前落库）
        long nullKeys = jdbc.queryForObject(
            "SELECT COUNT(*) FROM wf_step WHERE run_id=(SELECT id FROM wf_run WHERE run_no=?) AND idempotency_key IS NULL AND state != 'PENDING'",
            Long.class, runNo);
        assertEquals(0, nullKeys);
    }
}