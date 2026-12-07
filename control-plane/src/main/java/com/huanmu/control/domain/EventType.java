package com.huanmu.control.domain;

/** 事件类型。wf_event 只追加；GATE_* / BRAKE 为落地补充事件（文档 5 类 + 治理 3 类）。 */
public enum EventType {
    DISPATCH, SUCCEED, INSUFFICIENT, RETRY, REVISION_CAP, GATE_APPROVE, GATE_REVISE, BRAKE, FAIL
}