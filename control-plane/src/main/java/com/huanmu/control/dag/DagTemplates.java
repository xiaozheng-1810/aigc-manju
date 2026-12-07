package com.huanmu.control.dag;

import java.util.List;
import java.util.Map;

/**
 * 四阶段 DAG 模板（一期 17 节点 / 9 人工门；R1 全部路由到 echo，R2 起逐个替换 taskType 实现）。
 * 线性依赖：第 i 步依赖第 i-1 步。
 */
public final class DagTemplates {

    public record StepDef(String stepKey, String taskType, boolean isGate) {}

    private static final Map<String, List<StepDef>> STAGES = Map.of(
        "MARKET", List.of(
            new StepDef("market.research", "echo", false),
            new StepDef("market.report",   "echo", true)),
        "STORY", List.of(
            new StepDef("story.premise",    "echo", false),
            new StepDef("story.characters", "echo", false),
            new StepDef("story.outline",    "echo", true),
            new StepDef("story.script",     "echo", true)),
        "BOARD", List.of(
            new StepDef("board.compile", "echo", false),
            new StepDef("board.judge",   "echo", false),
            new StepDef("board.assets",  "echo", true),
            new StepDef("board.confirm", "echo", true)),
        "MEDIA", List.of(
            new StepDef("media.estimate",  "echo", false),
            new StepDef("media.sample",    "echo", true),
            new StepDef("media.full",      "echo", false),
            new StepDef("media.identity",  "echo", false),
            new StepDef("media.edit",      "echo", true),
            new StepDef("media.reconcile", "echo", false),
            new StepDef("media.final",     "echo", true))
    );

    private DagTemplates() {}

    public static List<StepDef> of(String stage) {
        List<StepDef> defs = STAGES.get(stage);
        if (defs == null) throw new IllegalArgumentException("未知阶段: " + stage);
        return defs;
    }

    public static long gateCount(String stage) {
        return of(stage).stream().filter(StepDef::isGate).count();
    }
}