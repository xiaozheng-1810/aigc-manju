"""R6-5/6/7：规则块元数据 Pydantic 完整性 + 装配器预算/置首尾/热生效。"""

import shutil

import pytest
from pydantic import ValidationError

from agent_runtime import skills

MD_FILES = sorted(skills.L1_DIR.glob("*.md"))


@pytest.mark.parametrize("md", MD_FILES, ids=[m.stem for m in MD_FILES])
def test_front_matter_complete(md):
    meta = skills.SkillMeta.model_validate(skills.parse_front_matter(md.read_text(encoding="utf-8")))
    assert meta.source and meta.license and meta.applies_to
    assert meta.block_code == md.stem


def test_missing_license_rejected(tmp_path):
    lines = MD_FILES[0].read_text(encoding="utf-8").splitlines()
    (tmp_path / "x.md").write_text("\n".join(l for l in lines if not l.startswith("license:")), encoding="utf-8")
    with pytest.raises(ValidationError):
        skills.load_blocks(tmp_path)


def test_assemble_storyboard_order_and_budget():
    asm = skills.assemble("storyboard")
    assert asm["head"] == "shot-one-action"
    assert asm["included"][0] == "shot-one-action"
    for code in ("shot-one-action", "camera-motivation", "duration-rhythm"):
        assert code in asm["included"]
    assert asm["totalChars"] <= asm["budgetChars"] == 12000
    assert asm["trimmed"] == []
    # 关键规则置首尾：首块自检问句在尾部复现一次
    tail = skills._tail_line({"body": next(b["body"] for b in skills.load_blocks()
                                           if b["meta"].block_code == "shot-one-action")})
    assert asm["system"].endswith(tail)
    assert asm["system"].count(tail) == 2


def test_assemble_tiny_budget_trims_but_keeps_head():
    asm = skills.assemble("storyboard", budget_chars=600)
    assert asm["trimmed"] and asm["head"] == "shot-one-action"
    assert asm["included"][0] == "shot-one-action"
    assert asm["totalChars"] <= 600


def test_md_edit_changes_fingerprint(tmp_path):
    for m in MD_FILES:
        shutil.copy(m, tmp_path / m.name)
    before = skills.assemble("storyboard", root=tmp_path)["promptFp"]
    target = tmp_path / "shot-one-action.md"
    target.write_text(target.read_text(encoding="utf-8") + "\n- 新增：夜戏光源必须命名。\n", encoding="utf-8")
    after = skills.assemble("storyboard", root=tmp_path)
    assert after["promptFp"] != before          # 改一个 md 下次装配即生效
    assert "夜戏光源必须命名" in after["system"]


def test_family_mapping():
    assert skills.family_of("storyboard.compile") == "storyboard"
    assert skills.family_of("story.script") == "script"
    assert skills.family_of("asset.register") == "asset"
    assert skills.family_of("market.report") is None