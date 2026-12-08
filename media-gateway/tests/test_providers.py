"""R5-1/4：四通道 mock provider + best-of-2 确定性取优 + real 配置位拒绝。"""

import asyncio

import pytest

from media_gateway import providers
from media_gateway.common import ledger, run_dir


def test_audio_channel_renders_wav(tmp_path):
    p = providers.MockProvider("AUDIO", "mock-audio", 4)
    rec = p.render(tmp_path, {"shotNo": 1, "durationSec": 8, "dialogue": {"line": "宗门大比，我接了"}})
    wav = tmp_path / rec["file"]
    assert wav.exists() and wav.stat().st_size > 1000
    assert rec["durationSec"] <= 8


def test_video_channel_tail_frame(tmp_path):
    p = providers.MockProvider("VIDEO", "mock-video", 1)
    rec = p.render(tmp_path, {"shotNo": 1, "durationSec": 2, "sceneLabel": "山门", "charsLabel": "沈青梧"})
    assert (tmp_path / rec["file"]).exists()
    assert (tmp_path / rec["lastFrame"]).exists()


def test_best_of2_deterministic():
    a = [providers.best_of2_score("R1", 2, c) for c in (0, 1)]
    b = [providers.best_of2_score("R1", 2, c) for c in (0, 1)]
    assert a == b
    assert providers.choose_best("R1", 2, ["x.png", "y.png"]) == a.index(max(a))


def test_real_stub_refuses_not_fake_pass():
    p = providers.RealProviderStub("VIDEO", "seedance", 1)
    with pytest.raises(NotImplementedError):
        p.render(run_dir("RTEST-REAL"), {"shotNo": 1})


def test_provider_config_slot(monkeypatch):
    monkeypatch.setenv("HUANMU_PROVIDER_VIDEO", "seedance")
    p = providers.provider_for("VIDEO")
    assert p.real and p.name == "seedance"
    monkeypatch.delenv("HUANMU_PROVIDER_VIDEO")
    assert providers.provider_for("VIDEO").name == "mock-video"


def test_edit_channel_price_zero():
    from media_gateway.common import price
    assert price("EDIT") == 0