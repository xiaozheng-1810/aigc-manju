"""R8 真实链路单测：不打网络。real 缺 key 拒绝、解析重试、judge 留档、mock 默认不变。"""
from __future__ import annotations

import pytest

from agent_runtime import evalops, llm


def test_real_without_key_refuses(monkeypatch):
    monkeypatch.setenv("HUANMU_LLM", "real")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        llm.chat_json("storyboard.generate", "k", {"a": 1})


def test_real_parse_retry_then_ok(monkeypatch):
    monkeypatch.setenv("HUANMU_LLM", "real")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    calls = {"n": 0}

    def fake_raw(system, user, *, thinking=False, timeout=120):
        calls["n"] += 1
        return {"content": "不是JSON" if calls["n"] == 1 else '{"shots":[]}',
                "reasoning": "", "usage": {}}

    monkeypatch.setattr(llm, "chat_raw", fake_raw)
    assert llm.chat_json("storyboard.generate", "k", {"shots": []}) == {"shots": []}
    assert calls["n"] == 2


def test_real_parse_fail_twice_raises(monkeypatch):
    monkeypatch.setenv("HUANMU_LLM", "real")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    monkeypatch.setattr(llm, "chat_raw", lambda *a, **k: {"content": "坏", "reasoning": "", "usage": {}})
    with pytest.raises(ValueError, match="两次失败"):
        llm.chat_json("storyboard.generate", "k", {})


def test_mock_default_unchanged(monkeypatch):
    monkeypatch.delenv("HUANMU_LLM", raising=False)
    tpl = {"shots": [{"shotNo": 1}]}
    out = llm.chat_json("storyboard.generate", "k", tpl)
    assert out == tpl and out is not tpl


def test_judge_deepseek_archives_raw(monkeypatch):
    monkeypatch.setattr(evalops, "JUDGE_MODEL", "deepseek")
    monkeypatch.setattr(llm, "chat_raw", lambda *a, **k: {
        "content": '{"score":0.85,"reason":"身份清晰"}', "reasoning": "思维链", "usage": {}})
    case = {"expect": {"passed": True}}
    out = evalops.judge_case(case, {"speaker": "@CHR_沈青梧", "line": "沈青梧握紧玄铁令。"})
    assert out["score"] == 0.85 and out["passed"] is True
    assert out["model"] == "deepseek-v4.1-flash-judge"
    assert out["rawJudge"] and out["reasoning"] == "思维链"


def test_judge_deepseek_neg_expect(monkeypatch):
    monkeypatch.setattr(evalops, "JUDGE_MODEL", "deepseek")
    monkeypatch.setattr(llm, "chat_raw", lambda *a, **k: {
        "content": '{"score":0.2,"reason":"现代腔"}', "reasoning": "", "usage": {}})
    out = evalops.judge_case({"expect": {"passed": False}}, {"speaker": "@CHR_沈青梧", "line": "OK 搞定"})
    assert out["passed"] is True   # 判分低 + 期望不通过 = 判定一致