"""P8/P9 质量门测试：OCR 画面文字检查 + faster-whisper 语音校对（确定性断言，不依赖网络）。"""

from __future__ import annotations

import subprocess

from media_gateway import quality as q
from media_gateway.common import FFMPEG


def _make_text_image(tmp_path, text: str):
    p = tmp_path / "frame.png"
    (tmp_path / "t.txt").write_text(text, encoding="utf-8")
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=white:s=640x360",
                    "-vf", f"drawtext=textfile=t.txt:fontsize=42:fontcolor=black:x=80:y=150",
                    "-frames:v", "1", str(p)], cwd=tmp_path, check=True)
    return p


def test_ocr_detects_unexpected_text(tmp_path):
    p = _make_text_image(tmp_path, "WARNING 999")
    texts = q.ocr_image(p)
    assert texts, "OCR 未检出文字"
    res = q.ocr_findings(texts, expected=[])
    assert not res["pass"] and res["unexpected"]


def test_ocr_allows_expected_subtitle(tmp_path):
    p = _make_text_image(tmp_path, "HELLO")
    texts = q.ocr_image(p)
    res = q.ocr_findings(texts, expected=["HELLO"])
    assert res["pass"], res


def test_ocr_missing_file_is_empty():
    assert q.ocr_image(q.MODELS / "nope-not-exist.png") == []


def test_dialogue_similarity_threshold():
    asr = {"ok": True, "text": "青霄宗外门弟子沈青梧"}
    ok = q.dialogue_check("青霄宗外门弟子沈青梧", asr, threshold=0.6)
    assert ok["pass"] and ok["similarity"] >= 0.6
    bad = q.dialogue_check("完全不同的另一句台词", asr, threshold=0.6)
    assert not bad["pass"]


def test_dialogue_missing_audio_unverified():
    r = q.dialogue_check("台词", {"ok": False, "reason": "音频文件缺失"})
    assert not r["pass"] and r["status"] == "UNVERIFIED" and r["similarity"] is None
