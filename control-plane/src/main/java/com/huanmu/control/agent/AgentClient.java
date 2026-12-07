package com.huanmu.control.agent;

import com.fasterxml.jackson.databind.JsonNode;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;

/**
 * 子进程投递：ProcessBuilder 拉起 uv venv 解释器，stdin 写一行任务信封，stdout 读一行结果信封。
 * 强制 UTF-8；日志走 stderr；超时强杀并抛异常（DISPATCH 已落库，重启可按幂等键续跑）。
 */
@Component
public class AgentClient {

    private static final Logger log = LoggerFactory.getLogger(AgentClient.class);

    private final HuanmuProperties props;
    private final ContractValidator validator;

    public AgentClient(HuanmuProperties props, ContractValidator validator) {
        this.props = props;
        this.validator = validator;
    }

    public JsonNode execute(JsonNode taskEnvelope) {
        validator.validateTask(taskEnvelope);   // 出站校验
        Process proc = null;
        try {
            ProcessBuilder pb = new ProcessBuilder(props.agent().python(), "-m", "agent_runtime.main");
            pb.directory(new java.io.File(props.agent().cwd()));
            pb.environment().put("PYTHONIOENCODING", "utf-8");
            proc = pb.start();

            try (OutputStreamWriter stdin = new OutputStreamWriter(proc.getOutputStream(), StandardCharsets.UTF_8)) {
                stdin.write(taskEnvelope.toString());
                stdin.write("\n");
                stdin.flush();
            }

            String resultLine;
            String errLog;
            try (BufferedReader stdout = new BufferedReader(new InputStreamReader(proc.getInputStream(), StandardCharsets.UTF_8));
                 BufferedReader stderr = new BufferedReader(new InputStreamReader(proc.getErrorStream(), StandardCharsets.UTF_8))) {
                resultLine = stdout.readLine();
                errLog = stderr.lines().reduce("", (a, b) -> a + "\n" + b);
            }

            boolean finished = proc.waitFor(props.agent().timeoutSeconds(), TimeUnit.SECONDS);
            if (!finished) {
                proc.destroyForcibly();
                throw new IllegalStateException("agent 子进程超时: " + taskEnvelope.path("taskId").asText());
            }
            if (!errLog.isBlank()) log.debug("agent stderr: {}", errLog.strip());
            if (resultLine == null || resultLine.isBlank()) {
                throw new IllegalStateException("agent 未返回结果信封, exit=" + proc.exitValue() + ", stderr=" + errLog.strip());
            }

            JsonNode result = validator.parse(resultLine);
            validator.validateResult(result);   // 入站校验
            return result;
        } catch (IOException e) {
            throw new IllegalStateException("agent 子进程 IO 失败", e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("agent 等待被中断", e);
        } finally {
            if (proc != null && proc.isAlive()) proc.destroyForcibly();
        }
    }
}