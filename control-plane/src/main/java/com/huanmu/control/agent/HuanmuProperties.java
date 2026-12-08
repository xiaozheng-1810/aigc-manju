package com.huanmu.control.agent;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** 子进程与契约配置（application.yml huanmu.*）。解释器用绝对路径，不依赖 PATH。 */
@ConfigurationProperties(prefix = "huanmu")
public record HuanmuProperties(Agent agent, Contracts contracts, Media media, int defaultBudgetCredit) {
    public record Agent(String python, String cwd, int timeoutSeconds) {}
    public record Contracts(String dir) {}
    public record Media(String gatewayUrl) {}
}