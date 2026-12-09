"""P4-B3：ASSET 8→32 的 24 条新判据正反例 + 分阶段证据 gating + 身份度量族。"""
from __future__ import annotations

import copy

import pytest

from agent_runtime import db, judge


def _snap() -> dict:
    anchors = []
    for i, (name, spec) in enumerate([
        ("沈青梧", "17岁外门弟子，粗布灰袍打补丁，眉眼倔强，左腕旧剑伤，束发木簪"),
        ("赵衡", "内门首席，锦缎白袍金线滚边，傲慢薄唇，佩玉高冠"),
        ("长老", "执法长老，玄色道袍，白眉垂肩，手持戒尺"),
    ], start=1):
        anchors.append({"id": i, "anchor_code": f"@CHR_{name}", "anchor_type": "CHR",
                        "spec_text": spec, "identity_lock": '{"marks":["标志"],"hair":"束发"}', "lock_enabled": 1})
    for i, (name, spec) in enumerate([
        ("山门", "青霄宗山门，千级石阶，云雾缭绕，晨光自东"),
        ("大殿", "宗门大殿，巨柱青铜灯，天光自殿门斜入"),
    ], start=4):
        anchors.append({"id": i, "anchor_code": f"@SCN_{name}", "anchor_type": "SCN",
                        "spec_text": spec, "identity_lock": None, "lock_enabled": 0})
    for i, name in enumerate(["玄铁令", "断剑", "佩剑"], start=6):
        anchors.append({"id": i, "anchor_code": f"@PRP_{name}", "anchor_type": "PRP",
                        "spec_text": f"{name}道具描述，形制与磨损细节齐备", "identity_lock": None, "lock_enabled": 0})
    refs = [{"id": a["id"] * 10 + k, "anchor_id": a["id"], "view": v,
             "image_ref": f"data/assets/a{a['id']}/{v}.png"}
            for a in anchors[:3] for k, v in enumerate(("FRONT", "SIDE", "BACK"))]
    return {"anchors": anchors, "refs": refs, "identity": []}


@pytest.fixture
def snap(monkeypatch):
    s = _snap()
    monkeypatch.setattr(db, "asset_snapshot", lambda pid: s)
    return s


def _codes(snap) -> set[str]:
    rep = judge.judge_assets(1001)
    return {i.rule for i in rep.items if not i.passed}


def test_clean_snap_zero_failed(snap):
    rep = judge.judge_assets(1001)
    assert rep.failed == 0, [(i.rule, i.detail) for i in rep.items if not i.passed]


def test_stage_gating_no_refs(snap):
    snap["refs"] = []
    rep = judge.judge_assets(1001)
    codes = {i.rule for i in rep.items}
    assert not (codes & judge.ASSET_STAGE_GATED)
    assert rep.failed == 0


@pytest.mark.parametrize("mutate,code", [
    (lambda s: s["anchors"][0].update(anchor_type="NPC"), "ASSET-ANCHOR-TYPE-ENUM"),
    (lambda s: s["anchors"][0].update(anchor_code="@SCN_沈青梧"), "ASSET-ANCHOR-PREFIX-MATCH"),
    (lambda s: s["anchors"][0].update(anchor_code="@CHR_沈 青梧"), "ASSET-ANCHOR-CODE-NO-WS"),
    (lambda s: s["anchors"].append(dict(s["anchors"][0], id=99)), "ASSET-ANCHOR-CODE-UNIQUE"),
    (lambda s: s["anchors"][0].update(spec_text="  "), "ASSET-SPEC-NONEMPTY"),
    (lambda s: s["anchors"][0].update(spec_text=" 灰袍弟子 "), "ASSET-SPEC-TRIM"),
    (lambda s: s["anchors"][0].update(spec_text=s["anchors"][0]["spec_text"] + "待定"), "ASSET-NO-PLACEHOLDER"),
    (lambda s: s["refs"][0].update(image_ref=""), "ASSET-TRIVIEW-REF-NONEMPTY"),
    (lambda s: s["refs"][0].update(image_ref="front.png"), "ASSET-TRIVIEW-REF-PATH"),
    (lambda s: s["refs"].append({"id": 900, "anchor_id": 4, "view": "FRONT", "image_ref": "data/x.png"}), "ASSET-REF-ONLY-CHR"),
    (lambda s: s["anchors"][3].update(lock_enabled=1), "ASSET-SCN-PRP-LOCK-OFF"),
    (lambda s: s["refs"][0].update(anchor_id=99), "ASSET-TRIVIEW-ANCHOR-ACTIVE"),
    (lambda s: s.update(anchors=[a for a in s["anchors"] if a["anchor_type"] != "CHR"]), "ASSET-CHR-EXISTS"),
    (lambda s: s.update(anchors=[a for a in s["anchors"] if a["anchor_type"] != "SCN"]), "ASSET-SCN-EXISTS"),
    (lambda s: s["anchors"][0].update(spec_text="袍" * 201), "ASSET-SPEC-LEN"),
    (lambda s: s["anchors"][0].update(identity_lock="x" * 201), "ASSET-LOCK-LEN"),
    (lambda s: s["anchors"][0].update(spec_text="少年弟子，眉目倔强，束发木簪，左腕旧剑伤痕，神色沉沉"), "ASSET-CHR-SPEC-OUTFIT"),
    (lambda s: s["anchors"][3].update(spec_text="青霄宗山门，千级石阶，云雾缭绕，晨雾自东缓缓漫过石栏"), "ASSET-SCN-SPEC-LIGHT"),
    (lambda s: s["anchors"][0].update(identity_lock='{"marks":[],"hair":"束发"}'), "ASSET-LOCK-MARKS"),
    (lambda s: s["anchors"][0].update(identity_lock='{"marks":["x"],"hair":""}'), "ASSET-LOCK-HAIR"),
    (lambda s: s["anchors"][0].update(spec_text=s["anchors"][0]["spec_text"] + "提示词"), "ASSET-SPEC-NO-META"),
    (lambda s: s["anchors"][1].update(spec_text=s["anchors"][0]["spec_text"]), "ASSET-SPEC-DISTINCT"),
    (lambda s: s.update(anchors=s["anchors"][:4]), "ASSET-ANCHOR-COUNT-MIN"),
    (lambda s: s["refs"][0].update(view="TOP"), "ASSET-TRIVIEW-VIEW-ENUM"),
])
def test_new_rule_fires(snap, mutate, code):
    mutate(snap)
    assert code in _codes(snap), f"{code} 未触发"


@pytest.mark.parametrize("row,code", [
    ({"shot_id": 1, "anchor_id": 1, "face_found": 1, "cos_sim": 0.1, "vlm_verdict": None, "passed": 0}, "ASSET-FACE-COS-THRESH"),
    ({"shot_id": 1, "anchor_id": 1, "face_found": 0, "cos_sim": None, "vlm_verdict": "UNVERIFIED", "passed": 1}, "ASSET-NO-FACE-UNVERIFIED"),
    ({"shot_id": 1, "anchor_id": 1, "face_found": 1, "cos_sim": 0.9, "vlm_verdict": "WEIRD", "passed": 1}, "ASSET-OUTFIT-CONT"),
])
def test_identity_rules(snap, row, code):
    snap["identity"] = [row]
    assert code in _codes(snap)


def test_identity_clean(snap):
    snap["identity"] = [
        {"shot_id": 1, "anchor_id": 1, "face_found": 1, "cos_sim": 0.9, "vlm_verdict": None, "passed": 1},
        {"shot_id": 2, "anchor_id": 1, "face_found": 0, "cos_sim": None, "vlm_verdict": "UNVERIFIED", "passed": 0},
    ]
    rep = judge.judge_assets(1001)
    assert rep.failed == 0