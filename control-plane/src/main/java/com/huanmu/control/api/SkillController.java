package com.huanmu.control.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.huanmu.control.agent.AgentClient;
import com.huanmu.control.agent.HuanmuProperties;
import com.huanmu.control.engine.IdempotencyKeys;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * R6-7：知识注入两端点。装配预览现读 md（改一个 md 下次即生效）；
 * 块详情 = DB 登记元数据 + 文件现读正文 + 现算指纹（与 init-db 登记口径 sha256(原文) 一致）。
 */
@RestController
@RequestMapping("/api/skills")
public class SkillController {

    private final JdbcTemplate jdbc;
    private final AgentClient agent;
    private final HuanmuProperties props;

    public SkillController(JdbcTemplate jdbc, AgentClient agent, HuanmuProperties props) {
        this.jdbc = jdbc;
        this.agent = agent;
        this.props = props;
    }

    @PostMapping("/assemble/preview")
    public Map<String, Object> preview(@RequestBody Map<String, Object> body) {
        String taskType = (String) body.getOrDefault("taskType", "storyboard");
        ObjectNode payload = com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
        payload.put("taskType", taskType);
        payload.put("preview", true);
        if (body.get("budgetChars") instanceof Number n) payload.put("budgetChars", n.intValue());
        String key = IdempotencyKeys.sha256Hex("preview|" + taskType + "|" + payload);
        ObjectNode env = com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();
        env.put("schemaVersion", "1.0");
        env.put("taskId", IdempotencyKeys.taskId(key));
        env.put("idempotencyKey", key);
        env.put("taskType", "skills.assemble");
        env.put("runNo", "PREVIEW");
        env.put("stepKey", "skills.assemble");
        env.put("revisionNo", 0);
        env.putArray("upstreamRefs");
        env.putObject("budget").put("creditLimit", 0).put("creditLeft", 0);
        env.set("payload", payload);
        JsonNode result = agent.execute(env);
        if (!"ok".equals(result.path("status").asText())) {
            throw new IllegalArgumentException("装配失败: " + result.path("error").path("message").asText());
        }
        JsonNode content = result.path("artifacts").get(0).path("content");
        return ApiResponse.ok(new com.fasterxml.jackson.databind.ObjectMapper().convertValue(content, Map.class));
    }

    @GetMapping("/blocks/{blockCode}")
    public Map<String, Object> block(@PathVariable String blockCode) {
        List<Map<String, Object>> rows = jdbc.queryForList(
            "SELECT b.id, b.block_code, b.level, b.domain, b.priority, b.char_len, b.file_path, b.content_fp, " +
            "m.source, m.license, m.applies_to, m.invalid_when " +
            "FROM skill_block b LEFT JOIN skill_block_meta m ON m.block_id=b.id " +
            "WHERE b.block_code=? AND b.is_deleted=0", blockCode);
        if (rows.isEmpty()) throw new IllegalArgumentException("规则块不存在: " + blockCode);
        Map<String, Object> row = new LinkedHashMap<>(rows.get(0));
        Path root = Path.of(props.agent().cwd()).getParent();
        Path file = root.resolve((String) row.get("file_path"));
        String text = Files.exists(file) ? readFile(file) : null;
        row.put("content", text);
        row.put("liveFp", text == null ? null : sha256(text));
        row.put("stale", text != null && !text.isEmpty() && !sha256(text).equals(row.get("content_fp")));
        return ApiResponse.ok(row);
    }

    private static String readFile(Path p) {
        try {
            return Files.readString(p);
        } catch (Exception e) {
            throw new IllegalStateException("规则块文件读取失败: " + p, e);
        }
    }

    private static String sha256(String text) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(text.getBytes(java.nio.charset.StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            for (byte b : d) sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }
}