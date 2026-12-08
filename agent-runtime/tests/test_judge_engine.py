"""R3-4/6/7：判据引擎坏 fixture 精确打回 + 定向修订只改被打回镜。"""
import copy

import pytest

from agent_runtime import db, judge
from agent_runtime.agents import story, storyboard
from agent_runtime.envelope import TaskEnvelope

TASK = {
    "schemaVersion": "1.0", "taskId": "t-r3", "idempotencyKey": "e" * 64,
    "taskType": "storyboard.compile", "runNo": "RTEST-R3", "stepKey": "board.compile",
    "revisionNo": 0, "payload": {"projectId": 1001, "topic": "青霄宗", "targetSec": 60},
}


def task(**over) -> TaskEnvelope:
    raw = dict(TASK)
    payload = dict(TASK["payload"])
    if "payload" in over:
        payload.update(over.pop("payload"))
    raw.update(over)
    raw["payload"] = payload
    return TaskEnvelope.model_validate(raw)


@pytest.fixture
def full_sb(monkeypatch):
    script = story.run(task(taskType="story.script", stepKey="story.script")).artifacts[0].content
    monkeypatch.setattr(db, "latest_artifact", lambda ref: script)
    r = storyboard.run(task(payload={"targetSec": 60}))
    assert r.status == "ok"
    return r.artifacts[0].content


def _judge_sb(monkeypatch, sb):
    monkeypatch.setattr(db, "latest_artifact", lambda ref: sb)
    return storyboard.run(task(taskType="storyboard.judge", stepKey="board.judge"))


def test_full_compile_passes_all(full_sb, monkeypatch):
    assert full_sb["mode"] == "FULL"
    assert 12 <= full_sb["shotCount"] <= 20
    assert full_sb["totalSec"] == 60.0
    r = _judge_sb(monkeypatch, full_sb)
    assert r.status == "ok", [i.model_dump() for i in r.judgeReport.items if not i.passed]
    assert r.judgeReport.failed == 0
    assert r.judgeReport.total >= 25 * full_sb["shotCount"] // 2   # 每镜多条 + 整集级


def test_bad_adj_dup_action(full_sb, monkeypatch):
    sb = copy.deepcopy(full_sb)
    sb["shots"][4]["action"] = sb["shots"][3]["action"]
    r = _judge_sb(monkeypatch, sb)
    assert r.status == "insufficient_evidence"
    hits = [i for i in r.judgeReport.items if i.rule == "SHOT-ADJ-DUP-ACTION" and not i.passed]
    assert hits and hits[0].shotNo == 5 and hits[0].fix


def test_bad_multi_action(full_sb, monkeypatch):
    sb = copy.deepcopy(full_sb)
    sb["shots"][2]["action"] = "沈青梧转身、抓包、摔门"
    r = _judge_sb(monkeypatch, sb)
    assert r.status == "insufficient_evidence"
    assert any(i.rule == "SHOT-ONE-ACTION" and i.shotNo == 3 and not i.passed for i in r.judgeReport.items)


def test_bad_enum(full_sb, monkeypatch):
    sb = copy.deepcopy(full_sb)
    sb["shots"][1]["camera"] = "CAM7"
    r = _judge_sb(monkeypatch, sb)
    assert any(i.rule == "SHOT-CAM-ENUM" and i.shotNo == 2 and not i.passed for i in r.judgeReport.items)


def test_bad_anchor(full_sb, monkeypatch):
    sb = copy.deepcopy(full_sb)
    sb["shots"][0]["chars"].append("@CHR_路人甲")
    r = _judge_sb(monkeypatch, sb)
    assert any(i.rule == "SHOT-ANCHOR-REGISTERED" and i.shotNo == 1 and not i.passed for i in r.judgeReport.items)


def test_bad_duration_and_total(full_sb, monkeypatch):
    sb = copy.deepcopy(full_sb)
    sb["shots"][3]["durationSec"] = 18
    r = _judge_sb(monkeypatch, sb)
    assert any(i.rule == "SHOT-DURATION-RANGE" and i.shotNo == 4 and not i.passed for i in r.judgeReport.items)
    assert any(i.rule == "EP-TOTAL-DURATION" and not i.passed for i in r.judgeReport.items)


def test_bad_prop_teleport(full_sb, monkeypatch):
    sb = copy.deepcopy(full_sb)
    # 第 2 镜玄铁令持有者突变且动作未声明转移
    sb["shots"][1]["propHolder"]["@PRP_玄铁令"] = "@CHR_长老"
    r = _judge_sb(monkeypatch, sb)
    assert any(i.rule == "ASSET-PROP-LEDGER-CONT" and i.shotNo == 2 and not i.passed for i in r.judgeReport.items)


def test_revise_only_rewrites_targets(full_sb, monkeypatch):
    sb = copy.deepcopy(full_sb)
    sb["shots"][4]["action"] = sb["shots"][3]["action"]     # 镜 5 相邻重复
    sb["shots"][8]["camera"] = "CAM7"                       # 镜 9 枚举越界
    frozen = {s["shotNo"]: copy.deepcopy(s) for s in sb["shots"] if s["shotNo"] not in (5, 9)}
    monkeypatch.setattr(db, "latest_artifact", lambda ref: sb)
    r = storyboard.run(task(taskType="storyboard.revise", stepKey="board.compile",
                            payload={"storyboardRef": "ref://storyboard/x/y", "shotNos": [5, 9],
                                     "humanComment": "第 9 镜别用手部特写"}))
    assert r.status == "ok"
    out = r.artifacts[0].content
    for s in out["shots"]:
        if s["shotNo"] in frozen:
            assert s == frozen[s["shotNo"]], f"镜 {s['shotNo']} 被误改"
    assert out["shots"][4]["action"] != out["shots"][3]["action"]
    assert out["shots"][8]["camera"] in {"CAM1", "CAM2", "CAM3", "CAM4"}
    # 修订后重判全绿
    r2 = _judge_sb(monkeypatch, out)
    assert r2.status == "ok", [i.model_dump() for i in r2.judgeReport.items if not i.passed]


def test_fail_closed_unknown_rule(monkeypatch):
    sb = {"targetSec": 60, "shots": [{"shotNo": 1}]}
    monkeypatch.setattr(db, "judge_rules", lambda scopes: [
        {"id": 999, "rule_code": "SHOT-NOT-IMPLEMENTED", "scope": "SHOT", "severity": "BLOCK", "fix_hint": "补求值器"}])
    report = judge.judge(sb, 1001)
    assert report.failed >= 1
    assert any(i.rule == "SHOT-NOT-IMPLEMENTED" and not i.passed for i in report.items)


def test_revise_task_type_routed():
    # R5 踩坑回归：main.ROUTES 漏注册 storyboard.revise 曾致修订信封 UNKNOWN_TASK_TYPE
    from agent_runtime.agents import ROUTES
    assert "storyboard.revise" in ROUTES and callable(ROUTES["storyboard.revise"])