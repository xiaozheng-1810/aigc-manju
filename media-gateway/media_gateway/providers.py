"""R5-1 Provider 四通道抽象：IMAGE / VIDEO / AUDIO / EDIT 统一「提交-查询-回填」。

mock 默认；real（seedance / gpt-image）配置位预留：环境变量
HUANMU_PROVIDER_IMAGE / HUANMU_PROVIDER_VIDEO / HUANMU_PROVIDER_AUDIO / HUANMU_PROVIDER_EDIT
取 mock（默认）或 real 名；real 实现二期接真实 key，当前 submit 即抛 NotImplementedError（不假通过）。
"""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from . import vision
from .common import FPS, H, W, drawtext, ffmpeg, price

PALETTE = [("0x16213e", "0x1a3a5c"), ("0x1a1a2e", "0x3a2a4d"), ("0x0f3460", "0x16213e"),
           ("0x2c2c34", "0x4a3b2a"), ("0x1e3a2f", "0x2a4a3a")]


class MockProvider:
    """mock 供应商：FFmpeg 真实渲染占位素材；concurrency 供 WorkerPool 做 Semaphore 上限。"""

    real = False

    def __init__(self, channel: str, name: str, concurrency: int):
        self.channel, self.name, self.concurrency = channel, name, concurrency

    def render(self, d: Path, t: dict) -> dict:
        """t: {key, shotNo, channel, durationSec, sceneLabel, charsLabel, faceKey, bestOf2, cand}"""
        no = t["shotNo"]
        if self.channel == "IMAGE":
            return self._image(d, t)
        if self.channel == "VIDEO":
            return self._video(d, t)
        if self.channel == "AUDIO":
            return self._audio(d, t)
        raise ValueError(f"EDIT 通道走 /media/edit 整片任务，不经逐镜 render: {no}")

    def _image(self, d: Path, t: dict) -> dict:
        no, cand = t["shotNo"], t.get("cand")
        suffix = f"-{cand}" if cand is not None else ""
        base = f"shot{no}{suffix}.png"
        label = f"shot{no}{suffix}.txt"
        (d / label).write_text(f"镜 {no}{suffix} · {t.get('sceneLabel', '')}\n{t.get('charsLabel', '')}",
                               encoding="utf-8")
        c0, c1 = PALETTE[(no - 1) % len(PALETTE)]
        src = f"gradients=s={W}x{H}:c0={c0}:c1={c1}:n=2:d=1:r={FPS}"
        dt = drawtext(label, fontsize="28", x="(w-text_w)/2", y="(h-text_h)/2",
                      line_spacing="14", box="1", boxcolor="black@0.35", boxborderw="14")
        prev = d / f"last{no - 1}.png"          # 尾帧链（R4-3）
        face = vision.face_file(t.get("faceKey")) if t.get("faceKey") else None
        args = ["-i", prev.name] if prev.exists() else ["-f", "lavfi", "-i", src]
        if face and face.exists():
            args += ["-i", str(face)]
            args += ["-filter_complex", f"[0:v]{dt}[bg];[1:v]scale=240:-1[f];[bg][f]overlay=(W-w)/2:(H-h)/2[v]",
                     "-map", "[v]"]
        else:
            args += ["-vf", dt]
        ffmpeg([*args, "-frames:v", "1", base], d)
        return {"file": base, "faceKey": t.get("faceKey")}

    def _video(self, d: Path, t: dict) -> dict:
        no = t["shotNo"]
        base = f"shot{no}.mp4"
        label = f"shot{no}.txt"
        if not (d / label).exists():
            (d / label).write_text(f"镜 {no} · {t.get('sceneLabel', '')}\n{t.get('charsLabel', '')}",
                                   encoding="utf-8")
        c0, c1 = PALETTE[(no - 1) % len(PALETTE)]
        src = f"gradients=s={W}x{H}:c0={c0}:c1={c1}:n=2:d={t['durationSec']}:r={FPS}"
        dt = drawtext(label, fontsize="28", x="(w-text_w)/2", y="(h-text_h)/2",
                      line_spacing="14", box="1", boxcolor="black@0.35", boxborderw="14")
        ffmpeg(["-f", "lavfi", "-i", src, "-vf", dt,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-t", str(t["durationSec"]), base], d)
        ffmpeg(["-sseof", "-0.2", "-i", base, "-update", "1", "-frames:v", "1", f"last{no}.png"], d)
        return {"file": base, "lastFrame": f"last{no}.png"}

    def _audio(self, d: Path, t: dict) -> dict:
        no = t["shotNo"]
        base = f"shot{no}.wav"
        line = (t.get("dialogue") or {}).get("line", "")
        dur = min(max(1.0, len(line) * 0.35), t["durationSec"])
        ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                "-t", f"{dur:.2f}", "-c:a", "pcm_s16le", base], d)
        return {"file": base, "durationSec": round(dur, 2)}


class RealProviderStub(MockProvider):
    """real 配置位：seedance / gpt-image 等；二期接 key，当前明确拒绝（不假通过）。"""

    real = True

    def render(self, d: Path, t: dict) -> dict:
        raise NotImplementedError(f"real provider {self.name} 待接真实 key（二期），当前拒绝提交")


REAL_NAMES = {"IMAGE": "gpt-image", "VIDEO": "seedance", "AUDIO": "mock-audio", "EDIT": "mock-edit"}
CONCURRENCY = {"IMAGE": 2, "VIDEO": 1, "AUDIO": 4, "EDIT": 1}


def provider_for(channel: str) -> MockProvider:
    env = os.environ.get(f"HUANMU_PROVIDER_{channel}", "mock")
    if env == "mock":
        return MockProvider(channel, f"mock-{channel.lower()}", CONCURRENCY[channel])
    if env == "jimeng":
        from .jimeng import JimengProvider
        return JimengProvider(channel, f"jimeng-{channel.lower()}", CONCURRENCY[channel])
    return RealProviderStub(channel, env, CONCURRENCY[channel])


def best_of2_score(run_no: str, shot_no: int, cand: int) -> int:
    """mock 取优打分：确定性哈希（同输入同分，可复现）。"""
    h = hashlib.sha256(f"{run_no}|{shot_no}|{cand}".encode()).hexdigest()
    return int(h[:4], 16) % 100


def choose_best(run_no: str, shot_no: int, files: list[str]) -> int:
    scores = [best_of2_score(run_no, shot_no, i) for i in range(len(files))]
    return scores.index(max(scores))


def promote_candidate(d: Path, shot_no: int, cand: int) -> None:
    shutil.copyfile(d / f"shot{shot_no}-{cand}.png", d / f"shot{shot_no}.png")