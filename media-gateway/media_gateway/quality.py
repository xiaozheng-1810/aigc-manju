"""P8/P9 质量门：RapidOCR 画面文字检查 + faster-whisper 语音校对。

- OCR：检测画面里的文字（字幕/角标/水印/误生成文字），返回逐条文本与置信度。
- ASR：faster-whisper 转写配音，与台词原文做字符级相似度校对。
- 模型惰性加载，首次调用才占内存；模型/缓存目录在工作区 data/models/ 下（gitignore）。
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import wave
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "data" / "models"
FFMPEG = os.environ.get("HUANMU_FFMPEG") or "ffmpeg"

_ocr = None
_whisper = None

# 允许的字幕/角标文本：AI生成 角标与对白字幕；其余检出文字视为可疑
ALLOWED_MARKERS = ("AI生成",)


def _strip_punct(text: str) -> str:
    return re.sub(r"[\s，。！？、,.!?；;：:\"'“”‘’《》()（）\-—…]+", "", text or "")


def ocr_engine():
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    return _ocr


def ocr_image(path: Path, min_score: float = 0.5) -> list[dict]:
    """返回 [{text, score, box}]；文件缺失/读不出返回空列表（不假通过，由调用方判 UNVERIFIED）。"""
    if not path.is_file():
        return []
    result, _ = ocr_engine()(str(path))
    out = []
    for item in result or []:
        box, text, score = item[0], str(item[1]), float(item[2])
        if score >= min_score and text.strip():
            out.append({"text": text.strip(), "score": round(score, 4), "box": box})
    return out


def ocr_findings(texts: list[dict], expected: list[str] | None = None) -> dict:
    """画面文字检查：expected 里的字幕/角标允许出现，其余判为可疑文字。"""
    expected_norm = [_strip_punct(e) for e in (expected or [])]
    unexpected, matched = [], []
    for t in texts:
        norm = _strip_punct(t["text"])
        if not norm:
            continue
        if any(m in t["text"] for m in ALLOWED_MARKERS):
            matched.append(t["text"])
            continue
        if any(norm and (norm in e or e in norm) for e in expected_norm if e):
            matched.append(t["text"])
            continue
        unexpected.append(t["text"])
    return {"detected": [t["text"] for t in texts], "matched": matched,
            "unexpected": unexpected, "pass": len(unexpected) == 0}


def whisper_engine():
    global _whisper
    if _whisper is None:
        os.environ.setdefault("HF_HOME", str(MODELS / "hf"))
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from faster_whisper import WhisperModel
        _whisper = WhisperModel(os.environ.get("HUANMU_WHISPER_MODEL", "tiny"),
                                device="cpu", compute_type="int8")
    return _whisper


def _decode_wav(path: Path) -> tuple[list[float], int]:
    """ffmpeg 解码为 16k 单声道 s16le wav → float32 样本（绕开 faster-whisper 自带 av 解码兼容坑）。"""
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "in16k.wav"
        subprocess.run([FFMPEG, "-y", "-v", "error", "-i", str(path),
                        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
                       check=True, capture_output=True, timeout=120)
        with wave.open(str(wav), "rb") as w:
            frames = w.readframes(w.getnframes())
            import numpy as np
            audio = (np.frombuffer(frames, dtype=np.int16).astype("float32") / 32768.0)
            return audio.tolist(), w.getframerate()


def transcribe(path: Path) -> dict:
    """faster-whisper 转写；文件缺失返回 ok=False。"""
    if not path.is_file():
        return {"ok": False, "text": "", "reason": "音频文件缺失"}
    audio, _ = _decode_wav(path)
    import numpy as np
    segments, info = whisper_engine().transcribe(np.asarray(audio, dtype="float32"),
                                                 language="zh", vad_filter=False)
    text = "".join(s.text for s in segments).strip()
    return {"ok": True, "text": text, "language": info.language,
            "duration": round(float(info.duration), 2)}


def dialogue_similarity(ref_line: str, asr_text: str) -> float:
    a, b = _strip_punct(ref_line), _strip_punct(asr_text)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return round(SequenceMatcher(None, a, b).ratio(), 4)


def dialogue_check(ref_line: str, asr: dict, threshold: float = 0.6) -> dict:
    """语音校对：转写文本与台词原文的字符相似度，低于阈值判 FAIL。"""
    if not asr.get("ok"):
        return {"pass": False, "status": "UNVERIFIED", "similarity": None,
                "reason": asr.get("reason", "无法转写")}
    sim = dialogue_similarity(ref_line, asr.get("text", ""))
    passed = sim >= threshold
    return {"pass": passed, "status": "PASS" if passed else "FAIL",
            "similarity": sim, "threshold": threshold,
            "reason": None if passed else "转写与台词差异过大"}
