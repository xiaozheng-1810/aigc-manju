"""P4-B5：EPISODE 4→13 的 9 条新判据正反例 + 138 目标分布验收。"""
from __future__ import annotations

import pytest

from agent_runtime import db, judge
from agent_runtime.agents import story, storyboard
from agent_runtime.envelope import TaskEnvelope
from agent_runtime.evalops import clean_sb

TASK = {
    "schemaVersion": "1.0", "taskId": "t-b5", "idempotencyKey": "b" * 64,
    "taskType": "storyboard.compile", "runNo": "RTEST-B5", "stepKey": "board.compile",
    "revisionNo": 0, "payload": {"projectId": 1001, "topic": "青霄宗", "targetSec": 60},
}


def _task(**over):
    raw = dict(TASK)
    payload = dict(TASK["payload"])
    if "payload" in over:
        payload.update(over.pop("payload"))
    raw.update(over)
    raw["payload"] = payload
    return TaskEnvelope.model_validate(raw)


@pytest.fixture
def full_sb(monkeypatch):
    script = story.run(_task(taskType="story.script", stepKey="story.script")).artifacts[0].content
    monkeypatch.setattr(db, "latest_artifact", lambda ref: script)
    r = storyboard.run(_task(payload={"targetSec": 60}))
    assert r.status == "ok"
    return r.artifacts[0].content


def _codes(sb):
    rep = judge.judge(sb, 1001)
    return {i.rule for i in rep.items if not i.passed}


def test_distribution_138():
    rules = db.judge_rules(["SHOT", "ASSET", "SCRIPT", "EPISODE"])
    by = {}
    for r in rules:
        by[r["scope"]] = by.get(r["scope"], 0) + 1
    assert by == {"SHOT": 70, "ASSET": 32, "SCRIPT": 23, "EPISODE": 13}, by


@pytest.mark.parametrize("mutate,code", [
    (lambda sb: sb.update(totalSec=999), "EP-TARGET-POS"),
    (lambda sb: sb["shots"][3].update(transition=None), "EP-TRANS-COUNT"),
    (lambda sb: sb.update(targetSec=200), "EP-DURATION-BUDGET"),
    (lambda sb: sb.update(targetSec=200), "EP-SHOT-DENSITY"),
    (lambda sb: [x.update(sceneAnchor="@SCN_山门") for x in sb["shots"]], "EP-SCENE-COVER"),
    (lambda sb: sb["shots"][0].update(durationSec=10), "EP-HOOK-DURATION"),
    (lambda sb: sb["shots"][-1].update(shotSize="ELS"), "EP-LAST-SIZE"),
    (lambda sb: [x.update(durationSec=10) for x in sb["shots"]], "EP-UNIT-DURATION"),
    (lambda sb: sb["shots"][0].update(dialogue={"speaker": "@CHR_路人", "line": "路过一句。"}), "EP-DLG-SPEAKER-REGISTERED"),
])
def test_new_rule_fires(full_sb, mutate, code):
    mutate(full_sb)
    assert code in _codes(full_sb), f"{code} 未触发"


def test_clean_fixtures_still_zero():
    for n in (3, 5):
        rep = judge.judge(clean_sb(n), 1001)
        assert rep.failed == 0, [(i.rule, i.detail) for i in rep.items if not i.passed]