"""P4-B2b：SHOT 50→70 的 20 条新判据正反例（clean 夹具零失败由 test_judge_p4b2 守卫覆盖）。"""
from __future__ import annotations

import pytest

from agent_runtime import judge
from agent_runtime.evalops import clean_sb


def _codes(sb: dict, project: int = 1001) -> set[str]:
    rep = judge.judge(sb, project)
    return {i.rule for i in rep.items if not i.passed}


@pytest.mark.parametrize("mutate,code", [
    (lambda sb: sb["shots"][0]["dialogue"].update(speaker="  "), "SHOT-DLG-SPEAKER-NONEMPTY"),
    (lambda sb: sb["shots"][0].update(propHolder={"@PRP_玄铁令": ""}), "SHOT-HOLDER-VAL-NONEMPTY"),
    (lambda sb: sb["shots"][1].update(transition=""), "SHOT-TRANS-STR-TYPE"),
    (lambda sb: sb["shots"][1].update(action="沈青梧\n握紧断剑"), "SHOT-ACTION-NO-NEWLINE"),
    (lambda sb: sb["shots"][1].update(startState="沈青梧\n立于石阶"), "SHOT-STATE-NO-NEWLINE"),
    (lambda sb: sb["shots"][0].update(sceneAnchor="@SCN_山门 "), "SHOT-SCENE-ANCHOR-NO-WS"),
    (lambda sb: sb["shots"][0].update(chars=["@CHR_沈 青梧"]), "SHOT-CHARS-NO-WS"),
    (lambda sb: sb["shots"][0].update(durationSec=float("nan")), "SHOT-DURATION-FINITE"),
    (lambda sb: sb["shots"][1].update(shotNo=2.0), "SHOT-SHOTNO-INT"),
    (lambda sb: sb["shots"][0].update(genUnit=1.0), "SHOT-GENUNIT-INT"),
    (lambda sb: [sb["shots"][i].update(sceneAnchor="@SCN_大殿") for i in range(4)], "SHOT-SCENE-BALANCE"),
    (lambda sb: sb["shots"][0].update(shotSize="ECU"), "SHOT-OPEN-SIZE"),
    (lambda sb: sb["shots"][-1].update(shotSize="ELS"), "SHOT-CLOSE-NOT-ELS"),
    (lambda sb: sb["shots"][1].update(motive="信息揭示"), "SHOT-PUSHIN-MOTIVE"),
    (lambda sb: sb["shots"][1].update(shotSize="CU", chars=["@CHR_沈青梧", "@CHR_赵衡", "@CHR_长老"]), "SHOT-CU-SUBJECT-SINGLE"),
    (lambda sb: sb["shots"][1].update(camera=sb["shots"][0]["camera"], shotSize=sb["shots"][0]["shotSize"]), "SHOT-NO-ADJ-SAME-CAM"),
    (lambda sb: [x.update(transition="空间切换") for x in sb["shots"][1:]], "SHOT-TRANS-EMO-RATIO"),
    (lambda sb: [x.update(shotSize="CU") for x in sb["shots"]], "SHOT-MS-RATIO"),
    (lambda sb: [x.update(durationSec=d) for x, d in zip(sb["shots"], [4, 4, 4, 4, 15])], "SHOT-DURATION-SPREAD"),
    (lambda sb: sb["shots"][2].update(sceneAnchor="@SCN_大殿"), "SHOT-SCENE-CONTIGUOUS"),
])
def test_new_rule_fires(mutate, code):
    sb = clean_sb(5)
    mutate(sb)
    assert code in _codes(sb), f"{code} 未触发"


def test_simplified_skips_b2b_guards():
    sb = clean_sb(3)
    sb["mode"] = "SIMPLIFIED"
    for x in sb["shots"]:
        x.update(shotSize="MCU", movement="PUSH_IN", camera="CAM1",
                 dialogue={"speaker": "@CHR_沈青梧", "line": "演示台词。"})
    codes = _codes(sb)
    for guarded in ("SHOT-OPEN-SIZE", "SHOT-NO-ADJ-SAME-CAM", "SHOT-TRANS-EMO-RATIO", "SHOT-MS-RATIO"):
        assert guarded not in codes