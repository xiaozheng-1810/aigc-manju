"""网关公共工具：FFmpeg / 账本 / 价表 / 目录（app 与 providers 共用，避免循环导入）。"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(os.getenv("HUANMU_MEDIA_ROOT") or Path(__file__).resolve().parents[2])
FFMPEG = os.environ.get("HUANMU_FFMPEG", r"D:\dev\software\FFmpeg\ffmpeg.exe")
FFPROBE = os.environ.get("HUANMU_FFPROBE", r"D:\dev\software\FFmpeg\ffprobe.exe")
FONT = os.environ.get("HUANMU_FONT", "C\\\\:/Windows/Fonts/msyh.ttc")   # 滤镜选项层需双反斜杠转义盘符冒号（6.1.1 实测）；容器经 HUANMU_FONT 注入
DB = Path(os.environ.get("HUANMU_DB", str(ROOT / "data" / "manju.db")))
W, H, FPS = 640, 360, 24


def run_dir(run_no: str) -> Path:
    if not run_no or not all(c.isalnum() or c in "_-" for c in run_no):
        raise ValueError("invalid runNo")
    d = ROOT / "data" / "runs" / run_no / "media"
    d.mkdir(parents=True, exist_ok=True)
    return d


def price_row(channel: str, provider: str = None) -> tuple[float, str]:
    prov = provider or {"IMAGE": "mock-image", "VIDEO": "mock-video",
                        "AUDIO": "mock-audio", "EDIT": "mock-edit"}[channel]
    with sqlite3.connect(f"{DB.resolve().as_uri()}?mode=ro", uri=True) as c:
        row = c.execute(
            "SELECT credit_per_unit, unit FROM price_table WHERE provider=? AND channel=? AND is_deleted=0 ORDER BY effective_from DESC LIMIT 1",
            (prov, channel)).fetchone()
    if row is None:
        raise HTTPException(400, f"价表缺失: {prov}/{channel}")
    return float(row[0]), row[1]


def price(channel: str, provider: str = None) -> float:
    return price_row(channel, provider)[0]


def clip_price(channel: str, provider: str, duration_sec: float) -> float:
    """R8-T2：per_sec 供应商按时长计价（Seedance 下限 4s 整数步进）；其余按件。
    jimeng-video 实测：非 VIP 时 2.0 mini 撞 5006 回退 1.0 Fast（下限 5s），估价按 5s 下限口径。"""
    import math
    rate, unit = price_row(channel, provider)
    if unit != "per_sec":
        return rate
    floor = 5 if provider == "jimeng-video" else 4
    return rate * max(floor, math.ceil(duration_sec))


def ffmpeg(args: list[str], cwd: Path) -> None:
    p = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args],
                       cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=180)
    if p.returncode != 0:
        raise HTTPException(500, f"ffmpeg 失败: {p.stderr[-400:]}")


def ledger(d: Path) -> dict:
    f = d / "tasks.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def save_ledger(d: Path, data: dict) -> None:
    tmp = d / "tasks.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(d / "tasks.json")


def drawtext(textfile: str, **kw) -> str:
    opts = {"fontfile": FONT, "textfile": textfile, "fontcolor": "white"}
    opts.update(kw)
    return "drawtext=" + ":".join(f"{k}={v}" for k, v in opts.items())