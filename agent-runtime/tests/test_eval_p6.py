"""P6 验收：20 套评测全绿 + HOLDOUT 切分有效 + 每套含 HOLDOUT。"""
from __future__ import annotations

import json

from agent_runtime import db, evalops


def _suites():
    with db._conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT id, suite_code FROM eval_suite WHERE is_deleted=0 ORDER BY id").fetchall()]


def _cases(suite_id):
    with db._conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT case_code, polarity, split, input_json, expect_json FROM eval_case "
            "WHERE suite_id=? AND is_deleted=0", (suite_id,)).fetchall()]


def test_twenty_suites_all_green():
    suites = _suites()
    assert len(suites) == 20, [s["suite_code"] for s in suites]
    bad = []
    for s in suites:
        for c in _cases(s["id"]):
            case = {"case_code": c["case_code"], "polarity": c["polarity"],
                    "input": json.loads(c["input_json"]), "expect": json.loads(c["expect_json"])}
            out = evalops.run_case(case)
            if out["mechVerdict"] == "NA":
                j = evalops.judge_case(case, out["raw"])
                ok = bool(j["passed"])  # judge 的 passed 已表示"判分与期望一致"
            else:
                ok = out["mechVerdict"] == "PASS"
            if not ok:
                bad.append((s["suite_code"], c["case_code"], out["mechVerdict"]))
    assert not bad, bad


def test_holdout_split_present_every_suite():
    for s in _suites():
        cases = _cases(s["id"])
        assert any(c["split"] == "HOLDOUT" for c in cases), s["suite_code"]
        assert any(c["split"] == "DEV" for c in cases) or s["suite_code"] == "holdout-mix", s["suite_code"]


def test_holdout_only_subset():
    with db._conn() as c:
        n_all = c.execute("SELECT COUNT(*) FROM eval_case WHERE is_deleted=0").fetchone()[0]
        n_ho = c.execute("SELECT COUNT(*) FROM eval_case WHERE is_deleted=0 AND split='HOLDOUT'").fetchone()[0]
    assert 0 < n_ho < n_all