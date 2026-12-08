"""R6-1/2：pytest 参数化加载 DB 14 条用例（只读），机判优先 + NA 走 mock judge。"""

import json

import pytest

from agent_runtime import db, evalops

CASES = db.eval_cases(evalops.SUITE)


def _parsed(c):
    return {**c, "input": json.loads(c["input_json"]), "expect": json.loads(c["expect_json"])}


@pytest.mark.parametrize("case", CASES, ids=[c["case_code"] for c in CASES])
def test_case_mech_verdict(case):
    c = _parsed(case)
    out = evalops.run_case(c)
    if c["input"]["target"] == "tone":
        assert out["mechVerdict"] == "NA"
        j = evalops.judge_case(c, out["raw"])
        assert j["passed"] is True and 0 <= j["score"] <= 1
        return
    assert out["mechVerdict"] == "PASS", out["raw"]
    if c["input"]["target"] == "judge":
        # NEG 必须真拦到（raw 有失败项），POS 必须真全绿——防「假通过」
        assert (out["raw"]["failed"] > 0) == (c["polarity"] == "NEG")


def test_suite_shape():
    assert len(CASES) == 14
    assert {c["polarity"] for c in CASES} == {"POS", "NEG"}
    assert {c["split"] for c in CASES} == {"DEV", "HOLDOUT"}
    assert sum(c["split"] == "HOLDOUT" for c in CASES) >= 4


def test_judge_mock_deterministic():
    c = _parsed(next(c for c in CASES if c["case_code"] == "TONE-POS-DEV"))
    raw = evalops.run_case(c)["raw"]
    assert evalops.judge_case(c, raw) == evalops.judge_case(c, raw)