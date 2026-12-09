"""P4-B2a：SHOT 30→50 的 20 条新判据正反例 + 夹具零失败回归守卫。"""
from __future__ import annotations

import copy

import pytest

from agent_runtime import judge
from agent_runtime.evalops import clean_sb


def _sb(n: int = 5) -> dict:
    return clean_sb(n)


def _codes(sb: dict, project: int = 1001) -> set[str]:
    rep = judge.judge(sb, project)
    return {i.rule for i in rep.items if not i.passed}


def test_clean_fixtures_zero_failed():
    # 回归守卫：clean 夹具（含 B1 公式修正后的 genUnit）必须零失败，否则评测期望翻转
    for n in (3, 5):
        rep = judge.judge(clean_sb(n), 1001)
        assert rep.failed == 0, [(i.rule, i.detail) for i in rep.items if not i.passed]


@pytest.mark.parametrize("mutate,code", [
    (lambda sb: sb["shots"][1].update(shotNo=9), "SHOT-NO-SEQ"),
    (lambda sb: sb.update(totalSec=999), "SHOT-TOTAL-MATCH"),
    (lambda sb: sb.update(shotCount=99), "SHOT-COUNT-MATCH"),
    (lambda sb: sb["shots"][4].update(genUnit=7), "SHOT-GENUNIT-CONTIGUOUS"),
    (lambda sb: sb.update(mode="TURBO"), "SHOT-BOARD-MODE-ENUM"),
    (lambda sb: sb.update(episodeNo=0), "SHOT-EPISODE-NO-POS"),
    (lambda sb: sb["shots"][0].update(dialogue={"speaker": "@CHR_沈青梧", "line": "  "}), "SHOT-DLG-LINE-NONEMPTY"),
    (lambda sb: sb["shots"][0].update(propHolder={"玄铁令": "@CHR_沈青梧"}), "SHOT-HOLDER-KEYS-PRP"),
    (lambda sb: sb["shots"][0].update(chars=["沈青梧"]), "SHOT-CHARS-PREFIX"),
    (lambda sb: sb["shots"][0].update(chars=["@SCN_山门"]), "SHOT-CHARS-REGISTERED-TYPE"),
    (lambda sb: sb["shots"][1].update(endState=sb["shots"][1]["startState"]), "SHOT-STATE-DIFF"),
    (lambda sb: [x.update(shotSize="MS") for x in sb["shots"]], "SHOT-SIZE-VARIETY"),
    (lambda sb: [x.update(movement="STATIC") for x in sb["shots"]], "SHOT-MOV-VARIETY"),
    (lambda sb: [x.update(movement="PUSH_IN") for x in sb["shots"]], "SHOT-STATIC-RATIO"),
    (lambda sb: [x.update(dialogue={"speaker": "@CHR_沈青梧", "line": "测试台词。"}) for x in sb["shots"]], "SHOT-DLG-RATIO"),
    (lambda sb: [x.update(shotSize="CU") for x in sb["shots"]], "SHOT-CU-RATIO"),
    (lambda sb: sb["shots"][0]["dialogue"].update(line="这一剑替我父亲还给你"), "SHOT-DLG-PUNCT"),
    (lambda sb: [x.update(shotSize="MS") for x in sb["shots"][:4]], "SHOT-NO-4-SAME-SIZE"),
    (lambda sb: [x.update(durationSec=15) for x in sb["shots"]], "SHOT-DURATION-MEAN"),
    (lambda sb: [x.update(camera="CAM1") for x in sb["shots"]], "SHOT-CAM-MIX"),
])
def test_new_rule_fires(mutate, code):
    sb = _sb()
    mutate(sb)
    assert code in _codes(sb), f"{code} 未触发"


def test_warn_not_blocking():
    sb = _sb()
    for x in sb["shots"]:
        x.update(shotSize="CU", camera="CAM1", movement="PUSH_IN")
    rep = judge.judge(sb, 1001)
    failed_codes = {i.rule for i in rep.items if not i.passed}
    blocking = {i.rule for i in judge.blocking_failed(rep)}
    assert not (failed_codes & blocking), f"WARN 被当 BLOCK: {failed_codes & blocking}"


def test_simplified_skips_variety():
    sb = _sb(3)
    sb["mode"] = "SIMPLIFIED"
    for x in sb["shots"]:
        x.update(shotSize="MCU", movement="PUSH_IN", camera="CAM1")
    codes = _codes(sb)
    for guarded in ("SHOT-SIZE-VARIETY", "SHOT-MOV-VARIETY", "SHOT-STATIC-RATIO", "SHOT-DLG-RATIO"):
        assert guarded not in codes