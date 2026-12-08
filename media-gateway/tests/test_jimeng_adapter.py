"""R8-T1 即梦适配器单测：不打网络、不烧积分。fake _cli 驱动五条实测规则。"""
from __future__ import annotations

import pytest

from media_gateway import jimeng


@pytest.fixture(autouse=True)
def _canvas(monkeypatch):
    monkeypatch.setattr(jimeng, "_canvas_cache", "proj-test")
    monkeypatch.setattr(jimeng, "ffmpeg", lambda *a, **k: None)


def test_clip_seconds_floor4_ceil():
    assert jimeng.clip_seconds(3) == 4
    assert jimeng.clip_seconds(4.2) == 5
    assert jimeng.clip_seconds(10) == 10


def test_sanitize_names_and_anchors():
    s = jimeng.sanitize("青霄宗山门，沈青梧握玄铁令，@CHR_沈青梧 @SCN_山门")
    assert "沈青梧" not in s and "玄铁令" not in s and "@" not in s
    assert "白衣剑修" in s and "令牌" in s


def _fake(monkeypatch, quote_seq, run_seq):
    calls = []
    state = {"quote": 0, "run": 0}

    def cli(args, timeout=600):
        calls.append(args)
        head = tuple(args[:2])
        if head == ("node", "create"):
            return {"node": {"nodeId": "node_x"}}
        if head == ("node", "edit"):
            return {"node": {"nodeId": "node_x"}}
        if head == ("node", "quote"):
            i = state["quote"]; state["quote"] += 1
            code = quote_seq[i] if i < len(quote_seq) else None
            return {"items": [{"error": {"code": code}}] if code else [{}]}
        if head == ("node", "run"):
            i = state["run"]; state["run"] += 1
            st, ec = run_seq[i]
            return {"node": {"resources": [{"resourceId": "res_x", "status": st,
                                            "errorCode": ec, "creditsAmount": 8}]}}
        if head == ("resource", "download"):
            return {"path": args[-1]}
        raise AssertionError(f"unexpected cli {args}")

    monkeypatch.setattr(jimeng, "_cli", cli)
    return calls


def test_video_vip_fallback_then_copyright_retry(monkeypatch, tmp_path):
    calls = _fake(monkeypatch, quote_seq=[5006, None], run_seq=[("failed", 20115), ("success", None)])
    out = jimeng.JimengProvider("VIDEO", "jimeng-video", 1).render(
        tmp_path, {"shotNo": 1, "durationSec": 3, "sceneLabel": "青霄宗山门", "charsLabel": "沈青梧"})
    assert out["file"] == "shot1.mp4" and out["durationSec"] == 5   # 1.0 Fast 下限 5s
    creates = [c for c in calls if c[:2] == ["node", "create"]]
    assert creates[0][creates[0].index("--model") + 1] == "seedance_2.0_mini"
    edits = [c for c in calls if c[:2] == ["node", "edit"]]
    assert edits[0][edits[0].index("--model") + 1] == "seedance_pro_fast"   # 规则③换档
    assert edits[0][edits[0].index("--duration") + 1] == "5"                # 规则①下限随模型
    assert "白衣剑修" in edits[-1][edits[-1].index("--prompt") + 1]          # 规则②泛化重试
    assert "--duration" in creates[0] and creates[0][creates[0].index("--duration") + 1] == "4"


def test_image_success_first_try(monkeypatch, tmp_path):
    calls = _fake(monkeypatch, quote_seq=[None], run_seq=[("success", None)])
    out = jimeng.JimengProvider("IMAGE", "jimeng-image", 2).render(
        tmp_path, {"shotNo": 2, "cand": 1, "durationSec": 4, "sceneLabel": "大殿", "charsLabel": "长老"})
    assert out["file"] == "shot2-1.png" and out["jimengCredits"] == 8
    assert not [c for c in calls if c[:2] == ["node", "edit"]]


def test_all_vip_raises(monkeypatch, tmp_path):
    _fake(monkeypatch, quote_seq=[5006, 5006], run_seq=[])
    with pytest.raises(jimeng.JimengError, match="5006"):
        jimeng.JimengProvider("VIDEO", "jimeng-video", 1).render(
            tmp_path, {"shotNo": 1, "durationSec": 4, "sceneLabel": "s", "charsLabel": "c"})


def test_audio_channel_refuses(monkeypatch, tmp_path):
    with pytest.raises(NotImplementedError):
        jimeng.JimengProvider("AUDIO", "jimeng-audio", 4).render(tmp_path, {"shotNo": 1})