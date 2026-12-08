package com.huanmu.control.agent;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

/** 契约双向校验（Java 侧）：与 Python jsonschema 用例同一组合法/非法样本。 */
class ContractValidatorTest {

    private static ContractValidator validator;
    private static final ObjectMapper M = new ObjectMapper();

    private static final String TASK = """
        {"schemaVersion":"1.0","taskId":"t-abc123def456","idempotencyKey":"%s",
         "taskType":"echo","runNo":"R20261208-0001","stepKey":"market.report","revisionNo":0,
         "upstreamRefs":[],"budget":{"creditLimit":600,"creditLeft":600},
         "payload":{"topic":"青霄宗·废柴觉醒"}}
        """.formatted("a".repeat(64));

    private static final String RESULT = """
        {"schemaVersion":"1.0","taskId":"t-abc123def456","status":"ok",
         "artifacts":[{"artifactType":"echo","refUri":"ref://echo/R20261208-0001/market.report","content":{"ok":true}}],
         "judgeReport":{"total":0,"failed":0,"items":[]},"error":null}
        """;

    @BeforeAll
    static void setup() throws Exception {
        var props = new HuanmuProperties(
            new HuanmuProperties.Agent("python", ".", 30),
            new HuanmuProperties.Contracts("D:/dev/ideaWork/aigc-manju/contracts"),
            new HuanmuProperties.Media("http://localhost:8001"), 600);
        validator = new ContractValidator(props);
    }

    @Test
    void validEnvelopesPass() throws Exception {
        validator.validateTask(M.readTree(TASK));
        validator.validateResult(M.readTree(RESULT));
    }

    @Test
    void missingIdempotencyKeyRejected() throws Exception {
        JsonNode n = M.readTree(TASK);
        ((com.fasterxml.jackson.databind.node.ObjectNode) n).remove("idempotencyKey");
        assertThrows(IllegalArgumentException.class, () -> validator.validateTask(n));
    }

    @Test
    void wrongSchemaVersionRejected() throws Exception {
        JsonNode n = M.readTree(TASK);
        ((com.fasterxml.jackson.databind.node.ObjectNode) n).put("schemaVersion", "0.9");
        assertThrows(IllegalArgumentException.class, () -> validator.validateTask(n));
    }

    @Test
    void revisionOverCapRejected() throws Exception {
        JsonNode n = M.readTree(TASK);
        ((com.fasterxml.jackson.databind.node.ObjectNode) n).put("revisionNo", 3);
        assertThrows(IllegalArgumentException.class, () -> validator.validateTask(n));
    }

    @Test
    void illegalResultStatusRejected() throws Exception {
        JsonNode n = M.readTree(RESULT);
        ((com.fasterxml.jackson.databind.node.ObjectNode) n).put("status", "next_step_please");
        assertThrows(IllegalArgumentException.class, () -> validator.validateResult(n));
    }

    @Test
    void badRefUriRejected() throws Exception {
        JsonNode n = M.readTree(RESULT);
        ((com.fasterxml.jackson.databind.node.ObjectNode) n.path("artifacts").get(0)).put("refUri", "http://evil/x");
        assertThrows(IllegalArgumentException.class, () -> validator.validateResult(n));
    }
}