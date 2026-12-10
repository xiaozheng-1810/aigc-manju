package com.huanmu.control.dag;

import java.util.List;
import java.util.Map;

/**
 * 四阶段 DAG 模板（一期 17 节点 / 8 人工门）。
 * R2：内容步骤路由真实 mock 子图；media.* 由 Java MediaService 直连网关（taskType 仅标记）。
 */
public final class DagTemplates {

    public record StepDef(String stepKey, String taskType, boolean isGate) {}

    private static final Map<String, List<StepDef>> STAGES = Map.of(
        "MARKET", List.of(
            new StepDef("market.research", "market.research", false),
            new StepDef("market.report",   "market.report",   true)),
        "STORY", List.of(
            new StepDef("story.premise",    "story.premise",    false),
            new StepDef("story.characters", "story.characters", false),
            new StepDef("story.outline",    "story.outline",    true),
            new StepDef("story.script",     "story.script",     true)),
        "BOARD", List.of(
            new StepDef("board.compile", "storyboard.compile", false),
            new StepDef("board.judge",   "storyboard.judge",   false),
            new StepDef("board.assets",  "asset.register",     true),
            new StepDef("board.confirm", "noop",               true)),
        "MEDIA", List.of(
            new StepDef("media.estimate",  "media", false),
            new StepDef("media.sample",    "media", true),
            new StepDef("media.full",      "media", false),
            new StepDef("media.identity",  "media", false),
            new StepDef("media.edit",      "media", true),
            new StepDef("media.reconcile", "media", false),
            new StepDef("media.final",     "media", true))
    );

    private DagTemplates() {}

    public static List<StepDef> of(String stage) {
        List<StepDef> defs = STAGES.get(stage);
        if (defs == null) throw new IllegalArgumentException("未知阶段: " + stage);
        return defs;
    }

    /** T6：流程模板只读暴露（前端 /flow 路由）。 */
    public static Map<String, List<StepDef>> stages() {
        return STAGES;
    }

    public static long gateCount(String stage) {
        return of(stage).stream().filter(StepDef::isGate).count();
    }

    public static StepDef def(String stage, String stepKey) {
        return of(stage).stream().filter(d -> d.stepKey().equals(stepKey)).findFirst()
            .orElseThrow(() -> new IllegalArgumentException("未知步骤: " + stepKey));
    }
}