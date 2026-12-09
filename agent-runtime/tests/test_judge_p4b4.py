"""P4-B4：SCRIPT 6→23 的 17 条新判据正反例 + mock 剧本零失败守卫。"""
from __future__ import annotations

import copy

import pytest

from agent_runtime import db, judge
from agent_runtime.agents.story import SCRIPT

REG = {a: t for a, t in [
    ("@CHR_沈青梧", "CHR"), ("@CHR_赵衡", "CHR"), ("@CHR_长老", "CHR"),
    ("@SCN_山门", "SCN"), ("@SCN_大殿", "SCN"),
    ("@PRP_玄铁令", "PRP"), ("@PRP_断剑", "PRP"), ("@PRP_佩剑", "PRP"),
]}


@pytest.fixture(autouse=True)
def _reg(monkeypatch):
    monkeypatch.setattr(db, "anchors", lambda pid: [
        {"anchor_code": k, "anchor_type": v} for k, v in REG.items()])


def _codes(script) -> set[str]:
    rep = judge.judge_script(script, 1001)
    return {i.rule for i in rep.items if not i.passed}


def test_mock_script_zero_failed():
    rep = judge.judge_script(copy.deepcopy(SCRIPT), 1001)
    assert rep.failed == 0, [(i.rule, i.detail) for i in rep.items if not i.passed]


@pytest.mark.parametrize("mutate,code", [
    (lambda s: s["scenes"][1].update(sceneNo=9), "SCRIPT-SCENE-NO-SEQ"),
    (lambda s: s["scenes"][0].update(sceneAnchor="山门"), "SCRIPT-SCENE-ANCHOR-FORMAT"),
    (lambda s: s["scenes"][0].update(chars=["沈青梧"]), "SCRIPT-CHARS-PREFIX"),
    (lambda s: s["scenes"][0].update(chars=["@SCN_山门"]), "SCRIPT-CHARS-REGISTERED-TYPE"),
    (lambda s: s["scenes"][0].update(dialogue={"speaker": "@CHR_长老", "line": "不在场说话。"}), "SCRIPT-DIALOGUE-SPEAKER-IN-CHARS"),
    (lambda s: s["scenes"][0].update(dialogue={"speaker": "@CHR_赵衡", "line": " "}), "SCRIPT-DIALOGUE-NONEMPTY"),
    (lambda s: s["scenes"][0].update(startState=""), "SCRIPT-STATE-NONEMPTY"),
    (lambda s: s["scenes"][0].update(endState=s["scenes"][0]["startState"]), "SCRIPT-STATE-DIFF"),
    (lambda s: s["scenes"][0].update(propHolder={"玄铁令": "@CHR_赵衡"}), "SCRIPT-HOLDER-KEYS-PRP"),
    (lambda s: s["scenes"][0].update(propHolder={"@PRP_玄铁令": "赵衡手中"}), "SCRIPT-HOLDER-VAL-ENUM"),
    (lambda s: s.update(logline="卖点" * 40), "SCRIPT-LOGLINE-LEN"),
    (lambda s: s.update(title=""), "SCRIPT-TITLE-LEN"),
    (lambda s: s["scenes"][1].update(beat=s["scenes"][0]["beat"]), "SCRIPT-BEAT-DISTINCT"),
    (lambda s: s.update(scenes=s["scenes"][:1]), "SCRIPT-SCENE-COUNT"),
    (lambda s: [x.pop("dialogue", None) for x in s["scenes"][1:]], "SCRIPT-DIALOGUE-COVER"),
    (lambda s: s["scenes"][0].update(action="夺令" * 20), "SCRIPT-ACTION-LEN"),
    (lambda s: (s["scenes"][0].update(beat="打脸", action="沈青梧击落赵衡佩剑"),
                s["scenes"][2].update(beat="收尾", action="沈青梧收剑归令")), "SCRIPT-REVERSAL-LAST-THIRD"),
])
def test_new_rule_fires(mutate, code):
    s = copy.deepcopy(SCRIPT)
    mutate(s)
    assert code in _codes(s), f"{code} 未触发"


def test_existing_six_evaluated():
    rep = judge.judge_script(copy.deepcopy(SCRIPT), 1001)
    codes = {i.rule for i in rep.items}
    for old in ("SCRIPT-SCENE-ANCHOR", "SCRIPT-CHAR-REGISTERED", "SCRIPT-ONE-BEAT-PER-SCENE",
                "SCRIPT-DIALOGUE-LEN", "SCRIPT-NO-META-LEAK", "SCRIPT-REVERSAL-POSITION"):
        assert old in codes