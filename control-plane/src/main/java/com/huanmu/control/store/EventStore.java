package com.huanmu.control.store;

import com.huanmu.control.domain.EventType;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Map;

/**
 * 事件存储：只追加，seq_no 单调；(task_id, event_type, payload_fp) 唯一去重。
 * 重复回执直接丢弃（返回 duplicated=true），不产生第二条事件。
 */
@Repository
public class EventStore {

    private final JdbcTemplate jdbc;

    public EventStore(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record Appended(long seq, boolean duplicated) {}

    @Transactional(propagation = Propagation.REQUIRED)
    public Appended append(long runId, long stepId, EventType type, String taskId, String payloadFp) {
        Long seq = jdbc.queryForObject(
            "SELECT COALESCE(MAX(seq_no), 0) + 1 FROM wf_event WHERE run_id = ?", Long.class, runId);
        try {
            jdbc.update("INSERT INTO wf_event (run_id, step_id, event_type, task_id, payload_fp, seq_no) VALUES (?,?,?,?,?,?)",
                runId, stepId, type.name(), taskId, payloadFp, seq);
            return new Appended(seq, false);
        } catch (org.springframework.dao.DataAccessException dup) {
            // sqlite-jdbc 的 UNIQUE 冲突不会被 Spring 翻译成 DuplicateKeyException，按消息识别
            String msg = String.valueOf(dup.getMessage());
            if (!msg.contains("UNIQUE constraint failed") && !(dup instanceof DuplicateKeyException)) {
                throw dup;
            }
            Long existing = jdbc.queryForObject(
                "SELECT seq_no FROM wf_event WHERE task_id=? AND event_type=? AND payload_fp=?",
                Long.class, taskId, type.name(), payloadFp);
            return new Appended(existing == null ? -1 : existing, true);
        }
    }

    public List<Map<String, Object>> timeline(long runId, long fromSeq) {
        return jdbc.queryForList(
            "SELECT e.seq_no AS seq, s.step_key AS step, e.event_type AS type, e.task_id AS taskId, " +
            "e.payload_fp AS fp, e.create_time AS time " +
            "FROM wf_event e JOIN wf_step s ON s.id = e.step_id " +
            "WHERE e.run_id = ? AND e.seq_no > ? ORDER BY e.seq_no", runId, fromSeq);
    }
}