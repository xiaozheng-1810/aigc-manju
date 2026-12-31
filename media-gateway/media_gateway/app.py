"""幻暮 media-gateway：mock 媒体供应商网关（R2 起）+ R5 四通道异步任务池。

提交-查询-回填：submit 落 PENDING 账本即返回 → worker 池按供应商 Semaphore 渲染 →
Java 轮询 /media/query 指数退避回填实扣；悬挂任务 query/submit 时重投兜底。
"""

from __future__ import annotations

import asyncio
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import vision
from .common import FFPROBE, clip_price, drawtext, ffmpeg, ledger, price, price_row, run_dir, save_ledger
from .providers import provider_for
from .workers import WorkerPool
from . import quality as qquality
from . import platform_reconcile

POOL = WorkerPool({ch: provider_for(ch) for ch in ("IMAGE", "VIDEO", "AUDIO", "EDIT")})


@asynccontextmanager
async def lifespan(app: FastAPI):
    POOL.start()
    yield
    await POOL.stop()


app = FastAPI(title="huanmu-media-gateway", lifespan=lifespan)


# ---------- 模型 ----------

class ShotIn(BaseModel):
    shotNo: int
    durationSec: float = Field(ge=1, le=30)
    sceneLabel: str = ""
    charsLabel: str = ""
    dialogue: dict | None = None
    faceKey: str | None = None      # R4：首帧贴哪张锚点脸；None/unknown=无脸（无法验证分支）
    bestOf2: bool = False           # R5-4：同镜两候选取优，记账两笔


class EstimateReq(BaseModel):
    shotCount: int = Field(ge=1)
    bestOf2Shots: list[int] = []
    dialogueCount: int = 0
    durations: list[float] = []      # R8-T2：per_sec 供应商按时长估价；缺省按 5s/镜


class SubmitReq(BaseModel):
    runNo: str
    mode: str = "FULL"           # SAMPLE / FULL
    shots: list[ShotIn]
    keys: dict[str, str]         # "shotNo:CHANNEL[:cand]" -> idempotencyKey（Java 派生）


class QueryReq(BaseModel):
    runNo: str
    keys: list[str] = []


class EditReq(BaseModel):
    runNo: str
    shots: list[ShotIn]
    aigcLabel: str = "AI生成"
    key: str | None = None       # R5：EDIT 通道入账本（价 0）


class ViewsReq(BaseModel):
    runNo: str
    key: str
    anchorCode: str
    label: str = ""


class IdentityReq(BaseModel):
    runNo: str
    shotNo: int
    anchors: list[str]
    refs: dict[str, str] = {}
    sampleFps: float | None = None   # P11：按帧率从镜头视频抽帧逐帧度量；缺省用首帧图
    multiFace: bool = False          # P10：多人帧逐脸关联（检全部脸，为每个锚点找最佳匹配）


class QualityReq(BaseModel):
    runNo: str
    shotNo: int
    expected: list[str] = []      # 允许出现的字幕/角标文本（OCR）
    dialogueLine: str = ""        # 台词原文（ASR 语音校对）


# ---------- 端点 ----------

@app.get("/health")
def health():
    return {"ok": True, "service": "media-gateway",
            "mode": "real" if any(p.real for p in POOL.providers.values()) else "mock",
            "providers": {ch: p.name for ch, p in POOL.providers.items()},
            "concurrency": {p.name: p.concurrency for p in POOL.providers.values()}}


@app.post("/media/estimate")
def estimate(req: EstimateReq):
    img_n = req.shotCount + len(req.bestOf2Shots)
    vid_n = req.shotCount
    aud_n = req.dialogueCount
    img, vid, aud = (price(ch, POOL.providers[ch].name) for ch in ("IMAGE", "VIDEO", "AUDIO"))
    vid_unit = price_row("VIDEO", POOL.providers["VIDEO"].name)[1]
    durs = req.durations or [5.0] * req.shotCount
    vid_total = (sum(clip_price("VIDEO", POOL.providers["VIDEO"].name, x) for x in durs)
                 if vid_unit == "per_sec" else vid_n * vid)
    return {
        "estCredit": int(img_n * img + vid_total + aud_n * aud),
        "breakdown": {
            "image": {"count": img_n, "provider": POOL.providers["IMAGE"].name, "unitCredit": img},
            "video": {"count": vid_n, "provider": POOL.providers["VIDEO"].name, "unitCredit": vid,
                      "unit": vid_unit, "estCredit": int(vid_total)},
            "audio": {"count": aud_n, "provider": POOL.providers["AUDIO"].name, "unitCredit": aud},
        },
    }


@app.post("/media/submit")
async def submit(req: SubmitReq):
    async with POOL.lock:
        return _submit(req)


def _submit(req: SubmitReq):
    if len(set(req.keys.values())) != len(req.keys):
        raise HTTPException(400, "不同任务不能使用相同幂等键")
    d = run_dir(req.runNo)
    book = ledger(d)
    tasks = []
    for s in req.shots:
        img_keys = [f"{s.shotNo}:IMAGE:{c}" for c in (0, 1)] if s.bestOf2 else [f"{s.shotNo}:IMAGE"]
        plan = [(k, "IMAGE") for k in img_keys] + [(f"{s.shotNo}:VIDEO", "VIDEO")]
        if s.dialogue and s.dialogue.get("line"):
            plan.append((f"{s.shotNo}:AUDIO", "AUDIO"))
        shot_tasks = []
        for slot, channel in plan:
            key = req.keys.get(slot)
            if not key:
                raise HTTPException(400, f"缺幂等键: {slot}")
            if key in book:                                   # 幂等：已提交直接返回，不重复生成/扣费
                rec = book[key]
                if rec["channel"] != channel or rec["shotNo"] != s.shotNo:
                    raise HTTPException(409, "幂等键已绑定其他任务")
                rec["key"] = key
                shot_tasks.append(rec)
                continue
            cand = int(slot.rsplit(":", 1)[1]) if slot.count(":") == 2 else None
            provider = POOL.providers[channel]
            rec = {"shotNo": s.shotNo, "channel": channel, "provider": provider.name,
                   "submitId": None if provider.real else f"mock-{key[:10]}",
                   "status": "PENDING", "file": None,
                   "estCredit": int(clip_price(channel, POOL.providers[channel].name, s.durationSec)),
                   "actualCredit": 0,
                   "runNo": req.runNo, "key": key,
                   "groupKeys": [req.keys[k] for k in img_keys] if cand is not None else None,
                   "params": {"shotNo": s.shotNo, "durationSec": s.durationSec,
                              "sceneLabel": s.sceneLabel, "charsLabel": s.charsLabel,
                              "faceKey": s.faceKey, "dialogue": s.dialogue, "cand": cand}}
            book[key] = rec
            shot_tasks.append(rec)
        tasks.extend(shot_tasks)
    save_ledger(d, book)
    for rec in tasks:
        POOL.enqueue(rec)
    return {"tasks": tasks, "dir": str(d)}


@app.post("/media/query")
async def query(req: QueryReq):
    POOL.requeue_stale(req.runNo)                              # 悬挂任务轮询兜底
    book = ledger(run_dir(req.runNo))
    keys = req.keys or list(book)
    return {"tasks": [dict(book[k], key=k) for k in keys if k in book]}


@app.get("/media/file")
def media_file(runNo: str, name: str):
    """T6：只读产物预览（成片/抽帧/配音）；路径锁死在本 run 的 media 目录内。"""
    d = run_dir(runNo).resolve()
    p = (d / name).resolve()
    if not p.is_relative_to(d) or not p.is_file():
        raise HTTPException(404, f"产物不存在: {runNo}/{name}")
    return FileResponse(p)


@app.post("/media/edit")
async def edit(req: EditReq):
    result = await asyncio.to_thread(_edit, req)
    if req.key:
        async with POOL.lock:
            d = run_dir(req.runNo)
            book = ledger(d)
            if req.key in book and book[req.key]["channel"] != "EDIT":
                raise HTTPException(409, "幂等键已绑定其他通道")
            book[req.key] = dict(shotNo=0, channel="EDIT", submitId=f"mock-{req.key[:10]}",
                                 status="SUCCEEDED", file="film.mp4", estCredit=0, actualCredit=0)
            save_ledger(d, book)
    return result


def _edit(req: EditReq):
    d = run_dir(req.runNo)
    lines, subs, audio, filters = [], [], [], []
    t = 0.0
    for s in req.shots:
        vf = d / f"shot{s.shotNo}.mp4"
        if not vf.exists():
            raise HTTPException(400, f"镜头视频缺失: {vf.name}（先提交出片）")
        lines.append(f"file '{vf.name}'")
        lines.append(f"outpoint {s.durationSec}")
        if s.dialogue and s.dialogue.get("line"):
            wav = d / f"shot{s.shotNo}.wav"
            if not wav.is_file():
                raise HTTPException(400, f"镜头配音缺失: {wav.name}")
            audio.append(wav.name)
            delay = round(t * 1000)
            filters.append(f"[{len(audio)}:a]atrim=duration={s.durationSec},asetpts=PTS-STARTPTS,"
                           f"adelay={delay}:all=1[voice{len(audio)}]")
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
    args = ["-i", "joined.mp4"]
    for wav in audio:
        args.extend(["-i", wav])
    if audio:
        streams = "".join(f"[voice{i+1}]" for i in range(len(audio)))
        filters.append(f"{streams}amix=inputs={len(audio)}:normalize=0,apad,atrim=duration={t}[mix]")
        args.extend(["-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[mix]", "-c:a", "aac"])
    ffmpeg([*args, "-vf", ",".join(chain), "-t", str(t),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "film.mp4"], d)

    # 3) ffprobe 验证时长
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", "film.mp4"],
                       cwd=d, capture_output=True, text=True, timeout=60)
    duration = float(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip() else t
    return {"path": str(d / "film.mp4"), "durationSec": round(duration, 2), "expectedSec": t,
            "subtitleCount": len(subs), "aigcLabel": req.aigcLabel}


# ---------- R4：三视图登记 / 身份度量 ----------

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
        src = "gradients=s=640x360:c0=0x16213e:c1=0x1a3a5c:n=2:d=1:r=24"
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
    refs = {}
    for a in req.anchors:
        if a in req.refs:
            refs[a] = Path(req.refs[a])
        else:
            f = vision.face_file(a)
            if f is None:
                raise HTTPException(400, f"锚点无参考脸: {a}")
            refs[a] = f
    if req.sampleFps and req.sampleFps > 0:
        # P11 sampleFps：从镜头视频按帧率抽帧，逐帧度量取最差（任一帧 FAIL 即 FAIL；无帧 UNVERIFIED）
        video = d / f"shot{req.shotNo}.mp4"
        if video.is_file():
            fd = d / f"frames{req.shotNo}"
            fd.mkdir(exist_ok=True)
            for old in fd.glob("f*.png"):
                old.unlink()
            ffmpeg(["-i", video.name, "-vf", f"fps={req.sampleFps}", str(fd.name) + "/f%03d.png"], d)
            frames = sorted(fd.glob("f*.png"))
            if frames:
                per_frame = []
                for f in frames:
                    r = vision.check_identity(f, refs)
                    per_frame.append({"frame": f.name, "results": r})
                agg = []
                for anchor in refs:
                    rows = [next(x for x in pf["results"] if x["anchor"] == anchor) for pf in per_frame]
                    worst = next((x for x in rows if not x["passed"]), rows[0] if rows else None)
                    if worst is not None:
                        agg.append(worst)
                return {"shotNo": req.shotNo, "results": agg, "threshold": vision.COS_THRESHOLD,
                        "sampleFps": req.sampleFps, "frames": len(frames), "perFrame": per_frame}
    frame = d / f"shot{req.shotNo}.png"
    if req.multiFace:
        results = vision.check_multi_face(frame, refs, expected=req.anchors)
        return {"shotNo": req.shotNo, "results": results,
                "threshold": vision.COS_THRESHOLD, "multiFace": True}
    results = vision.check_identity(frame, refs)
    return {"shotNo": req.shotNo, "results": results,
            "threshold": vision.COS_THRESHOLD}


# ---------- P8/P9：画面文字（OCR）与语音校对（ASR）质量门 ----------

@app.post("/media/quality")
def quality(req: QualityReq):
    """只读质量门：OCR 检出画面可疑文字 + whisper 转写比对台词；产物缺失判 UNVERIFIED 不假通过。"""
    d = run_dir(req.runNo)
    img = d / f"shot{req.shotNo}.png"
    texts = qquality.ocr_image(img)
    ocr = qquality.ocr_findings(texts, req.expected)
    ocr["status"] = "PASS" if ocr["pass"] else "FAIL"
    ocr["fileFound"] = img.is_file()
    wav = d / f"shot{req.shotNo}.wav"
    asr = qquality.transcribe(wav)
    dlg = qquality.dialogue_check(req.dialogueLine, asr) if req.dialogueLine else None
    passed = ocr["pass"] and (dlg is None or dlg["pass"])
    return {"shotNo": req.shotNo, "passed": passed, "ocr": ocr, "asr": asr, "dialogue": dlg}


# ---------- P12：真实计费对账（只读平台账本；mock 任务跳过） ----------

class PlatformReconcileReq(BaseModel):
    runNo: str


@app.post("/media/reconcile/platform")
def reconcile_platform(req: PlatformReconcileReq):
    """本地账本 ↔ 即梦平台账本逐资源对账（只读；仅对带 jimengResourceId 的真任务发平台查询）。"""
    return platform_reconcile.reconcile_platform(req.runNo)


@app.get("/media/account")
def media_account():
    """只读账户可用积分余额；CLI 不可用返回 None（不假通过）。"""
    return {"availableCredits": platform_reconcile.account_balance()}