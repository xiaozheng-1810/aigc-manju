"""T3 转换层：真模型越界台词的 22 字兜底截断（标点优先、硬截兜底、mock 不变）。"""
from agent_runtime.agents.storyboard import _fit_line


def test_short_unchanged():
    assert _fit_line("杂役也配拿玄铁令？") == ("杂役也配拿玄铁令？", False)


def test_exact_limit_unchanged():
    s = "字" * 22
    assert _fit_line(s) == (s, False)


def test_punctuation_cut():
    line = "杂役也配拿玄铁令？青霄宗的门面岂容你这杂役放肆。"
    out, rep = _fit_line(line)
    assert rep and len(out) <= 22 and out.endswith("？")


def test_hard_cut_without_punctuation():
    line = "字" * 30
    out, rep = _fit_line(line)
    assert rep and out == "字" * 22


def test_cut_keeps_min_eight():
    line = "一二三四五六七，" + "字" * 30
    out, rep = _fit_line(line)
    assert rep and len(out) >= 8 and len(out) <= 22