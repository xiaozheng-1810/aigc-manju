"""R2 内容 Agent 测试：确定性 / 分镜编译 / 判据 fail-closed。"""
import json

import pytest

from agent_runtime import db
from agent_runtime.agents import market, story, storyboard
from agent_runtime.envelope import TaskEnvelope, sha256_fp

TASK = {
    "schemaVersion": "1.0", "taskId": "t-test", "idempotencyKey": "d" * 64,
    "taskType": "story.script", "runNo": "RTEST-0001", "stepKey": "story.script",
    "revisionNo": 0, "payload": {"projectId": 1001, "topic": "青霄宗", "targetSec": 24},
}


def task(**over) -> TaskEnvelope:
    raw = dict(TASK)
    payload = dict(TASK["payload"])
    if "payload" in over:
        payload.update(over.pop("payload"))
    raw.update(over)
    raw["payload"] = payload
    return TaskEnvelope.model_validate(raw)


def test_story_deterministic():
    t = task()
    r1, r2 = story.run(t), story.run(t)
    assert sha256_fp(json.loads(r1.model_dump_json())) == sha256_fp(json.loads(r2.model_dump_json()))
    script = r1.artifacts[0].content
    assert len(script["scenes"]) == 3
    for sc in script["scenes"]:
        assert len(sc["dialogue"]["line"]) <= 22


def test_market_deterministic():
    t = task(taskType="market.report", stepKey="market.report")
    assert market.run(t).artifacts[0].content["heat"] == 87


def test_compile_3shots_total_equals_target(monkeypatch):
    script = story.run(task()).artifacts[0].content
    monkeypatch.setattr(db, "latest_artifact", lambda ref: script)
    t = task(taskType="storyboard.compile", stepKey="board.compile", payload={"targetSec": 24, "scriptRef": "ref://script/x/y"})
    r = storyboard.run(t)
    assert r.status == "ok"
    sb = r.artifacts[0].content
    assert sb["shotCount"] == 3
    assert sb["totalSec"] == 24.0
    assert all(4 <= s["durationSec"] <= 15 for s in sb["shots"])


ANCHORS = [{"anchor_code": a, "anchor_type": a.split("_")[0][1:]} for a in
           ["@CHR_沈青梧", "@CHR_赵衡", "@CHR_长老", "@SCN_山门", "@SCN_大殿", "@PRP_玄铁令", "@PRP_断剑", "@PRP_佩剑"]]


def _compiled(monkeypatch):
    script = story.run(task()).artifacts[0].content
    monkeypatch.setattr(db, "latest_artifact", lambda ref: script)
    t = task(taskType="storyboard.compile", stepKey="board.compile", payload={"targetSec": 24})
    return storyboard.run(t).artifacts[0].content


def test_judge_happy_path(monkeypatch):
    sb = _compiled(monkeypatch)
    monkeypatch.setattr(db, "latest_artifact", lambda ref: sb)
    monkeypatch.setattr(db, "anchors", lambda pid: ANCHORS)
    t = task(taskType="storyboard.judge", stepKey="board.judge")
    r = storyboard.run(t)
    assert r.status == "ok"
    assert r.judgeReport.failed == 0 and r.judgeReport.total > 0


def test_judge_fail_closed_on_bad_duration(monkeypatch):
    sb = _compiled(monkeypatch)
    sb["shots"][1]["durationSec"] = 20          # 超上限
    sb["totalSec"] = 36
    monkeypatch.setattr(db, "latest_artifact", lambda ref: sb)
    monkeypatch.setattr(db, "anchors", lambda pid: ANCHORS)
    r = storyboard.run(task(taskType="storyboard.judge", stepKey="board.judge"))
    assert r.status == "insufficient_evidence"  # fail-closed，不假通过
    assert any(i.rule == "SHOT-DURATION-RANGE" and not i.passed for i in r.judgeReport.items)


def test_judge_fail_closed_on_unregistered_anchor(monkeypatch):
    sb = _compiled(monkeypatch)
    sb["shots"][0]["chars"].append("@CHR_路人甲")
    monkeypatch.setattr(db, "latest_artifact", lambda ref: sb)
    monkeypatch.setattr(db, "anchors", lambda pid: ANCHORS)
    r = storyboard.run(task(taskType="storyboard.judge", stepKey="board.judge"))
    assert r.status == "insufficient_evidence"
    assert any(i.rule == "SHOT-ANCHOR-REGISTERED" and not i.passed for i in r.judgeReport.items)