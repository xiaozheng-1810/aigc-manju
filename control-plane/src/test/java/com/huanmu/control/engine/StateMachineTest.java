package com.huanmu.control.engine;

import com.huanmu.control.domain.EventType;
import com.huanmu.control.domain.StepState;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

/** 7 态 × 事件矩阵：合法转移与非法转移。 */
class StateMachineTest {

    @Test
    void legalTransitions() {
        assertEquals(StepState.READY, StateMachine.next(StepState.PENDING, EventType.RETRY));
        assertEquals(StepState.RUNNING, StateMachine.next(StepState.READY, EventType.DISPATCH));
        assertEquals(StepState.SUCCEEDED, StateMachine.next(StepState.RUNNING, EventType.SUCCEED));
        assertEquals(StepState.READY, StateMachine.next(StepState.RUNNING, EventType.INSUFFICIENT));
        assertEquals(StepState.READY, StateMachine.next(StepState.RUNNING, EventType.RETRY));
        assertEquals(StepState.ESCALATED, StateMachine.next(StepState.RUNNING, EventType.REVISION_CAP));
        assertEquals(StepState.FAILED, StateMachine.next(StepState.RUNNING, EventType.FAIL));
        assertEquals(StepState.FAILED, StateMachine.next(StepState.RUNNING, EventType.BRAKE));
        assertEquals(StepState.SUCCEEDED, StateMachine.next(StepState.WAITING_GATE, EventType.GATE_APPROVE));
        assertEquals(StepState.READY, StateMachine.next(StepState.WAITING_GATE, EventType.GATE_REVISE));
        assertEquals(StepState.ESCALATED, StateMachine.next(StepState.WAITING_GATE, EventType.REVISION_CAP));
        assertEquals(StepState.READY, StateMachine.next(StepState.FAILED, EventType.RETRY));
        assertEquals(StepState.READY, StateMachine.next(StepState.SUCCEEDED, EventType.RETRY));   // R3 人工修订重开
        assertEquals(StepState.READY, StateMachine.next(StepState.ESCALATED, EventType.RETRY));
    }

    @Test
    void gateSuccessGoesToWaitingGate() {
        assertEquals(StepState.WAITING_GATE, StateMachine.nextForSuccess(StepState.RUNNING, true));
        assertEquals(StepState.SUCCEEDED, StateMachine.nextForSuccess(StepState.RUNNING, false));
    }

    @Test
    void illegalTransitionsThrow() {
        // 终态不可再推进
        assertThrows(IllegalStateException.class, () -> StateMachine.next(StepState.SUCCEEDED, EventType.DISPATCH));
        assertThrows(IllegalStateException.class, () -> StateMachine.next(StepState.ESCALATED, EventType.GATE_APPROVE));
        // 未派发不能成功
        assertThrows(IllegalStateException.class, () -> StateMachine.next(StepState.READY, EventType.SUCCEED));
        assertThrows(IllegalStateException.class, () -> StateMachine.next(StepState.PENDING, EventType.SUCCEED));
        // 人工门决定只能发生在 WAITING_GATE
        assertThrows(IllegalStateException.class, () -> StateMachine.next(StepState.RUNNING, EventType.GATE_APPROVE));
        // 全矩阵扫描：每个 (态,事件) 要么表内合法要么抛异常，不允许静默
        for (StepState s : StepState.values()) {
            for (EventType e : EventType.values()) {
                if (StateMachine.canTransition(s, e)) {
                    assertNotNull(StateMachine.next(s, e));
                } else {
                    assertThrows(IllegalStateException.class, () -> StateMachine.next(s, e));
                }
            }
        }
    }
}