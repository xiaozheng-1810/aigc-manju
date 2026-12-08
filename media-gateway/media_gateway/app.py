"""幻暮 media-gateway：出图/出片/声音/剪辑四通道（R2：IMAGE/VIDEO/EDIT mock 落地，AUDIO 预留）。
- mock 供应商：FFmpeg 本地渲染占位首帧与镜头视频（确定性，同输入同输出）
- 剪辑：concat 拼接 + drawtext 台词字幕 + AIGC 角标 → 真实可播放 film.mp4
- 幂等：data/runs/<runNo>/media/tasks.json 按 idempotencyKey 去重，重复提交返回已有 submitId
- 不写状态库：价表只读；账本(gen_task)/预算(budget_token)由 Java 控制面写
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import vision

ROOT = Path(__file__).resolve().parent.parent.parent
FFMPEG = os.environ.get("HUANMU_FFMPEG", r"D:\dev\software\FFmpeg\ffmpeg.exe")
FFPROBE = os.environ.get("HUANMU_FFPROBE", r"D:\dev\software\FFmpeg\ffprobe.exe")
FONT = "C\\\\:/Windows/Fonts/msyh.ttc"   # 滤镜选项层需双反斜杠转义盘符冒号（6.1.1 实测）
DB = ROOT / "data" / "manju.db"
W, H, FPS = 640, 360, 24

app = FastAPI(title="huanmu-media-gateway")


def run_dir(run_no: str) -> Path:
    d = ROOT / "data" / "runs" / run_no / "media"
    d.mkdir(parents=True, exist_ok=True)
    return d


def price(channel: str, provider: str = None) -> float:
    prov = provider or ("mock-image" if channel == "IMAGE" else "mock-video" if channel == "VIDEO" else "mock-edit")
    with sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True) as c:
        row = c.execute(
            "SELECT credit_per_unit FROM price_table WHERE provider=? AND channel=? AND is_deleted=0 ORDER BY effective_from DESC LIMIT 1",
            (prov, channel)).fetchone()
    if row is None:
        raise HTTPException(400, f"价表缺失: {prov}/{channel}")
    return float(row[0])


def ffmpeg(args: list[str], cwd: Path) -> None:
    p = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args],
                       cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=180)
    if p.returncode != 0:
        raise HTTPException(500, f"ffmpeg 失败: {p.stderr[-400:]}")


def ledger(d: Path) -> dict:
    f = d / "tasks.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def save_ledger(d: Path, data: dict) -> None:
    (d / "tasks.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def drawtext(textfile: str, **kw) -> str:
    opts = {"fontfile": FONT, "textfile": textfile, "fontcolor": "white"}
    opts.update(kw)
    return "drawtext=" + ":".join(f"{k}={v}" for k, v in opts.items())


# ---------- 模型 ----------

class ShotIn(BaseModel):
    shotNo: int
    durationSec: float = Field(ge=1, le=30)
    sceneLabel: str = ""
    charsLabel: str = ""
    dialogue: dict | None = None
    faceKey: str | None = None      # R4：首帧贴哪张锚点脸；None/unknown=无脸（无法验证分支）


class EstimateReq(BaseModel):
    shotCount: int = Field(ge=1)
    bestOf2Shots: list[int] = []


class SubmitReq(BaseModel):
    runNo: str
    mode: str = "FULL"           # SAMPLE / FULL
    shots: list[ShotIn]
    keys: dict[str, str]         # "shotNo:CHANNEL" -> idempotencyKey（Java 派生）


class EditReq(BaseModel):
    runNo: str
    shots: list[ShotIn]
    aigcLabel: str = "AI生成"


# ---------- 端点 ----------

@app.get("/health")
def health():
    return {"ok": True, "service": "media-gateway", "mode": "mock"}


@app.post("/media/estimate")
def estimate(req: EstimateReq):
    img_n = req.shotCount + len(req.bestOf2Shots)
    vid_n = req.shotCount
    img, vid = price("IMAGE"), price("VIDEO")
    return {
        "estCredit": int(img_n * img + vid_n * vid),
        "breakdown": {
            "image": {"count": img_n, "provider": "mock-image", "unitCredit": img},
            "video": {"count": vid_n, "provider": "mock-video", "unitCredit": vid},
        },
    }


@app.post("/media/submit")
def submit(req: SubmitReq):
    d = run_dir(req.runNo)
    book = ledger(d)
    tasks = []
    palette = [("0x16213e", "0x1a3a5c"), ("0x1a1a2e", "0x3a2a4d"), ("0x0f3460", "0x16213e"),
               ("0x2c2c34", "0x4a3b2a"), ("0x1e3a2f", "0x2a4a3a")]
    for s in req.shots:
        shot_tasks = []
        for channel, ext in (("IMAGE", "png"), ("VIDEO", "mp4")):
            key = req.keys.get(f"{s.shotNo}:{channel}")
            if not key:
                raise HTTPException(400, f"缺幂等键: {s.shotNo}:{channel}")
            if key in book:                                   # 幂等：已提交直接返回，不重复生成/扣费
                shot_tasks.append(book[key])
                continue
            c0, c1 = palette[(s.shotNo - 1) % len(palette)]
            base = f"shot{s.shotNo}.{ext}"
            label = f"shot{s.shotNo}.txt"
            (d / label).write_text(f"镜 {s.shotNo} · {s.sceneLabel}\n{s.charsLabel}", encoding="utf-8")
            src = f"gradients=s={W}x{H}:c0={c0}:c1={c1}:n=2:d={s.durationSec}:r={FPS}"
            dt = drawtext(label, fontsize="28", x="(w-text_w)/2", y="(h-text_h)/2",
                          line_spacing="14", box="1", boxcolor="black@0.35", boxborderw="14")
            if channel == "IMAGE":
                # 尾帧链（R4-3）：上一镜尾帧真实文件做底；首帧贴锚点脸（R4-4）
                prev = d / f"last{s.shotNo - 1}.png"
                face = vision.face_file(s.faceKey) if s.faceKey else None
                if prev.exists():
                    args = ["-i", prev.name]
                else:
                    args = ["-f", "lavfi", "-i", src]
                if face and face.exists():
                    args += ["-i", str(face)]
                    filt = f"[0:v]{dt}[bg];[1:v]scale=240:-1[f];[bg][f]overlay=(W-w)/2:(H-h)/2[v]"
                    args += ["-filter_complex", filt, "-map", "[v]"]
                else:
                    args += ["-vf", dt]
                ffmpeg([*args, "-frames:v", "1", base], d)
            else:
                ffmpeg(["-f", "lavfi", "-i", src, "-vf", dt,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                        "-pix_fmt", "yuv420p", "-t", str(s.durationSec), base], d)
                # 截尾帧供下一镜做参考（真实文件链）
                ffmpeg(["-sseof", "-0.2", "-i", base, "-update", "1",
                        "-frames:v", "1", f"last{s.shotNo}.png"], d)
            rec = {"shotNo": s.shotNo, "channel": channel, "submitId": f"mock-{key[:10]}",
                   "status": "SUCCEEDED", "file": base,
                   "estCredit": int(price(channel)), "actualCredit": int(price(channel))}
            if channel == "IMAGE":
                rec["faceKey"] = s.faceKey
            else:
                rec["lastFrame"] = f"last{s.shotNo}.png"
            book[key] = rec
            shot_tasks.append(rec)
        save_ledger(d, book)
        tasks.extend(shot_tasks)
    return {"tasks": tasks, "dir": str(d)}


@app.post("/media/edit")
def edit(req: EditReq):
    d = run_dir(req.runNo)
    # 1) concat 拼接（同编码参数，-c copy）
    lines = []
    t = 0.0
    subs = []
    for s in req.shots:
        vf = d / f"shot{s.shotNo}.mp4"
        if not vf.exists():
            raise HTTPException(400, f"镜头视频缺失: {vf.name}（先提交出片）")
        lines.append(f"file '{vf.name}'")
        if s.dialogue and s.dialogue.get("line"):
            speaker = str(s.dialogue.get("speaker", "")).replace("@CHR_", "")
            sf = d / f"sub{s.shotNo}.txt"
            sf.write_text(f"{speaker}：{s.dialogue['line']}" if speaker else s.dialogue["line"], encoding="utf-8")
            subs.append((sf.name, t, t + s.durationSec))
        t += s.durationSec
    (d / "concat.txt").write_text("\n".join(lines), encoding="utf-8")
    ffmpeg(["-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "joined.mp4"], d)

    # 2) 字幕烧录 + AIGC 角标（一次重编码）
    (d / "aigc.txt").write_text(req.aigcLabel, encoding="utf-8")
    chain = [drawtext(name, fontsize="22", x="(w-text_w)/2", y="h-th-22",
                      box="1", boxcolor="black@0.5", boxborderw="8",
                      enable=f"between(t\\,{a}\\,{b})") for name, a, b in subs]
    chain.append(drawtext("aigc.txt", fontsize="18", fontcolor="white@0.85",
                          x="w-tw-14", y="12", box="1", boxcolor="black@0.35", boxborderw="6"))
    ffmpeg(["-i", "joined.mp4", "-vf", ",".join(chain),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "film.mp4"], d)

    # 3) ffprobe 验证时长
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", "film.mp4"],
                       cwd=d, capture_output=True, text=True, timeout=60)
    duration = float(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip() else t
    return {"path": str(d / "film.mp4"), "durationSec": round(duration, 2), "expectedSec": t,
            "subtitleCount": len(subs), "aigcLabel": req.aigcLabel}


# ---------- R4：三视图登记 / 身份度量 ----------

class ViewsReq(BaseModel):
    runNo: str
    key: str                  # 资产 slug，如 chr_shenqingwu
    anchorCode: str           # @CHR_沈青梧
    label: str = ""


class IdentityReq(BaseModel):
    runNo: str
    shotNo: int
    anchors: list[str]
    refs: dict[str, str] = {}   # anchorCode → 参考正脸绝对路径（登记过的 FRONT 视图优先）


@app.post("/media/views")
def views(req: ViewsReq):
    d = run_dir(req.runNo) / "views"
    d.mkdir(parents=True, exist_ok=True)
    face = vision.face_file(req.anchorCode)
    out = []
    for view in ("FRONT", "SIDE", "BACK"):
        name = f"{req.key}-{view}.png"
        tf = f"{req.key}-{view}.txt"
        (d / tf).write_text(f"{req.label or req.anchorCode}\n{view}", encoding="utf-8")
        dt = drawtext(tf, fontsize="26", x="(w-text_w)/2", y="h-th-24",
                      box="1", boxcolor="black@0.35", boxborderw="10")
        src = f"gradients=s={W}x{H}:c0=0x16213e:c1=0x1a3a5c:n=2:d=1:r={FPS}"
        if view == "FRONT" and face and face.exists():
            ffmpeg(["-f", "lavfi", "-i", src, "-i", str(face),
                    "-filter_complex", f"[0:v]{dt}[bg];[1:v]scale=240:-1[f];[bg][f]overlay=(W-w)/2:(H-h)/2[v]",
                    "-map", "[v]", "-frames:v", "1", name], d)
        else:
            ffmpeg(["-f", "lavfi", "-i", src, "-vf", dt, "-frames:v", "1", name], d)
        out.append({"view": view, "ref": f"views/{name}"})
    return {"views": out, "dir": str(run_dir(req.runNo))}


@app.post("/media/identity")
def identity(req: IdentityReq):
    d = run_dir(req.runNo)
    frame = d / f"shot{req.shotNo}.png"
    refs = {}
    for a in req.anchors:
        if a in req.refs:
            refs[a] = Path(req.refs[a])
        else:
            f = vision.face_file(a)
            if f is None:
                raise HTTPException(400, f"锚点无参考脸: {a}")
            refs[a] = f
    results = vision.check_identity(frame, refs)
    return {"shotNo": req.shotNo, "results": results,
            "threshold": vision.COS_THRESHOLD}