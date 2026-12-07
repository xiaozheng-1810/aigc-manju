package com.huanmu.control.agent;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.networknt.schema.JsonSchema;
import com.networknt.schema.JsonSchemaFactory;
import com.networknt.schema.SpecVersion;
import com.networknt.schema.ValidationMessage;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.file.Path;
import java.util.Set;

/**
 * 契约校验（Java 出站 + 入站双向）：与 Python 侧共用 contracts/*.schema.json。
 * schemaVersion 不匹配 / 缺字段直接拒绝。
 */
@Component
public class ContractValidator {

    private final JsonSchema taskSchema;
    private final JsonSchema resultSchema;
    private final ObjectMapper mapper = new ObjectMapper();

    public ContractValidator(HuanmuProperties props) throws IOException {
        JsonSchemaFactory factory = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012);
        Path dir = Path.of(props.contracts().dir());
        this.taskSchema = factory.getSchema(dir.resolve("task-envelope.schema.json").toUri());
        this.resultSchema = factory.getSchema(dir.resolve("result-envelope.schema.json").toUri());
    }

    public void validateTask(JsonNode node) {
        Set<ValidationMessage> errors = taskSchema.validate(node);
        if (!errors.isEmpty()) {
            throw new IllegalArgumentException("任务信封契约校验失败: " + errors);
        }
    }

    public void validateResult(JsonNode node) {
        Set<ValidationMessage> errors = resultSchema.validate(node);
        if (!errors.isEmpty()) {
            throw new IllegalArgumentException("结果信封契约校验失败: " + errors);
        }
    }

    public JsonNode parse(String json) {
        try {
            return mapper.readTree(json);
        } catch (IOException e) {
            throw new IllegalArgumentException("信封不是合法 JSON", e);
        }
    }
}