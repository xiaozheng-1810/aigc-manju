package com.huanmu.control.engine;

import com.huanmu.control.domain.EventType;
import com.huanmu.control.domain.StepState;

import java.util.Map;
import java.util.Set;

/**
 * 7 态事件状态机：给定 (当前态, 事件) -> 新态；非法转移抛异常。
 * 状态只由事件推进；本类是纯函数，不碰库。
 */
public final class StateMachine {

    public static final int MAX_REVISION = 2;

    private static final Map<StepState, Map<EventType, StepState>> TABLE = Map.of(
        StepState.PENDING, Map.of(
            EventType.RETRY, StepState.READY),                       // 依赖就绪激活
        StepState.READY, Map.of(
            EventType.DISPATCH, StepState.RUNNING),
        StepState.RUNNING, Map.of(
            EventType.SUCCEED, StepState.SUCCEEDED,                  // gate 步骤由引擎改走 WAITING_GATE（见 nextForSuccess）
            EventType.INSUFFICIENT, StepState.READY,                 // 证据不足重试（修订轮次由引擎递增）
            EventType.RETRY, StepState.READY,
            EventType.REVISION_CAP, StepState.ESCALATED,
            EventType.FAIL, StepState.FAILED,
            EventType.BRAKE, StepState.FAILED),
        StepState.WAITING_GATE, Map.of(
            EventType.GATE_APPROVE, StepState.SUCCEEDED,
            EventType.GATE_REVISE, StepState.READY,
            EventType.REVISION_CAP, StepState.ESCALATED),
        StepState.FAILED, Map.of(
            EventType.RETRY, StepState.READY,
            EventType.REVISION_CAP, StepState.ESCALATED),
        // R3 定向修订：人工驱动重开已完成/已升级步骤（仍走事件，不直接 UPDATE 状态）
        StepState.SUCCEEDED, Map.of(
            EventType.RETRY, StepState.READY),
        StepState.ESCALATED, Map.of(
            EventType.RETRY, StepState.READY)
    );

    private StateMachine() {}

    public static StepState next(StepState current, EventType event) {
        Map<EventType, StepState> row = TABLE.get(current);
        if (row == null || !row.containsKey(event)) {
            throw new IllegalStateException("非法状态转移: " + current + " + " + event);
        }
        return row.get(event);
    }

    /** SUCCEED 事件的特例：人工门步骤成功后进入 WAITING_GATE 而非 SUCCEEDED。 */
    public static StepState nextForSuccess(StepState current, boolean isGate) {
        StepState base = next(current, EventType.SUCCEED);
        return isGate ? StepState.WAITING_GATE : base;
    }

    public static boolean canTransition(StepState current, EventType event) {
        return TABLE.getOrDefault(current, Map.of()).containsKey(event);
    }

    public static Set<StepState> terminalStates() {
        return Set.of(StepState.SUCCEEDED, StepState.ESCALATED);
    }
}