package com.huanmu.control.domain;

/** 步骤 7 态。状态只能由事件推进，业务代码禁止直接 UPDATE。 */
public enum StepState {
    PENDING, READY, RUNNING, WAITING_GATE, SUCCEEDED, FAILED, ESCALATED
}