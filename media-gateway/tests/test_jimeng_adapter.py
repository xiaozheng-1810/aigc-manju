"""R8-T1 即梦适配器单测：不打网络、不烧积分。fake _cli 驱动五条实测规则。"""
from __future__ import annotations

import pytest

from media_gateway import jimeng


@pytest.fixture(autouse=True)
def _canvas(monkeypatch):
    monkeypatch.setattr(jimeng, "_canvas_cache", "proj-test")
    monkeypatch.setattr(jimeng, "_voice_cache", None)
    monkeypatch.setattr(jimeng, "ffmpeg", lambda *a, **k: None)
    monkeypatch.delenv("HUANMU_JIMENG_VOICE", raising=False)
    monkeypatch.delenv("HUANMU_JIMENG_ELEMENTS", raising=False)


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
        if head == ("voice", "ls"):
            return {"models": {"legacy_tts": {"items": [{"voiceId": "v_qingleng", "voiceName": "清冷青年"}]}}}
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


def test_audio_tts_voice_download_wav(monkeypatch, tmp_path):
    calls = _fake(monkeypatch, quote_seq=[None], run_seq=[("success", None)])
    monkeypatch.setattr(jimeng, "_probe_dur", lambda p: 2.4)
    out = jimeng.JimengProvider("AUDIO", "jimeng-audio", 4).render(
        tmp_path, {"shotNo": 1, "durationSec": 4, "dialogue": {"line": "令牌在此，谁敢上前。"}})
    assert out["file"] == "shot1.wav" and out["durationSec"] == 2.4
    assert out["voiceId"] == "v_qingleng" and out["voiceName"] == "清冷青年"
    create = [c for c in calls if c[:2] == ["node", "create"]][0]
    assert create[2] == "audio" and create[create.index("--mode") + 1] == "tts"
    assert create[create.index("--voice-id") + 1] == "v_qingleng"
    assert create[create.index("--prompt") + 1] == "令牌在此，谁敢上前。"
    assert "--count" not in create and "--model" not in create   # 默认 tts 入口不传 model/count
    dl = [c for c in calls if c[:2] == ["resource", "download"]][0]
    assert dl[-1].endswith("shot1.dl")


def test_audio_env_voice_override(monkeypatch, tmp_path):
    calls = _fake(monkeypatch, quote_seq=[None], run_seq=[("success", None)])
    monkeypatch.setattr(jimeng, "_probe_dur", lambda p: 1.0)
    monkeypatch.setenv("HUANMU_JIMENG_VOICE", "v_env")
    out = jimeng.JimengProvider("AUDIO", "jimeng-audio", 4).render(
        tmp_path, {"shotNo": 2, "durationSec": 4, "dialogue": {"line": "退下。"}})
    assert out["voiceId"] == "v_env"
    assert not [c for c in calls if c[:2] == ["voice", "ls"]]   # env 覆盖不查目录


def test_audio_missing_line_refuses(monkeypatch, tmp_path):
    _fake(monkeypatch, quote_seq=[], run_seq=[])
    with pytest.raises(jimeng.JimengError, match="缺台词"):
        jimeng.JimengProvider("AUDIO", "jimeng-audio", 4).render(tmp_path, {"shotNo": 1})


def test_element_ref_switches_mode_and_ref(monkeypatch, tmp_path):
    monkeypatch.setenv("HUANMU_JIMENG_ELEMENTS", '{"shenqingwu": "node_el"}')
    calls = _fake(monkeypatch, quote_seq=[None], run_seq=[("success", None)])
    jimeng.JimengProvider("IMAGE", "jimeng-image", 2).render(
        tmp_path, {"shotNo": 1, "durationSec": 4, "faceKey": "shenqingwu", "sceneLabel": "山门"})
    create = [c for c in calls if c[:2] == ["node", "create"]][0]
    assert create[create.index("--mode") + 1] == "i2i"
    assert create[create.index("--ref") + 1] == "node:node_el"
    assert "{{node:node_el}}" in create[create.index("--prompt") + 1]
    calls2 = _fake(monkeypatch, quote_seq=[None], run_seq=[("success", None)])
    jimeng.JimengProvider("VIDEO", "jimeng-video", 1).render(
        tmp_path, {"shotNo": 1, "durationSec": 4, "faceKey": "shenqingwu"})
    create2 = [c for c in calls2 if c[:2] == ["node", "create"]][0]
    assert create2[create2.index("--mode") + 1] == "m2v"
    assert create2[create2.index("--ref") + 1] == "node:node_el"


def test_element_bad_json_falls_back_t2i(monkeypatch, tmp_path):
    monkeypatch.setenv("HUANMU_JIMENG_ELEMENTS", "{bad json")
    calls = _fake(monkeypatch, quote_seq=[None], run_seq=[("success", None)])
    jimeng.JimengProvider("IMAGE", "jimeng-image", 2).render(
        tmp_path, {"shotNo": 1, "durationSec": 4, "faceKey": "shenqingwu"})
    create = [c for c in calls if c[:2] == ["node", "create"]][0]
    assert create[create.index("--mode") + 1] == "t2i" and "--ref" not in create