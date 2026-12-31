"""R8-T1 即梦 CLI 适配器：IMAGE(Seedream) / VIDEO(Seedance) / AUDIO(TTS) 真供应商。

实测规则（2026-12-08 手动链路摸出，见 docs/task-list.md T1）：
① Seedance 全系 t2v 时长下限 4s 整数步进 → 向上取整 max(4, ceil(durationSec))；
② 生成后版权校验失败 errorCode=20115 → 泛化提示词（去专有名词）重试一次；
③ 报价阶段 error 5006（非会员 VIP 门）→ 模型兜底链换档（2.0 mini → 1.0 Fast）；
④ 计价按时长：Seedance 1.0 Fast 720p 实测 20 积分/10s = 2/s（价表 jimeng-video per_sec）；
⑤ 即梦水印在右下，一致性抽帧避开该区域（vision 侧口径）。
AUDIO：voice ls 选音色（HUANMU_JIMENG_VOICE 可覆盖）→ node create audio --mode tts →
下载后 ffmpeg 转 16k mono wav（与 mock 产物同口径）；价表 jimeng-audio per_line。
element 主体参考：HUANMU_JIMENG_ELEMENTS={"faceKey":"nodeId"} 命中时 IMAGE 走 i2i、
VIDEO 走 m2v，--ref node:<id> + 正文 {{node:<id>}} 占位（引用契约见 skill identity-and-references）。
信封/账本/幂等/预占零改动：render 同步阻塞在 worker executor 内，Semaphore 封顶并发。
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
from pathlib import Path

from .common import FFPROBE, ffmpeg
from .providers import MockProvider

CANVAS_NAME = "幻暮网关"
MODEL_CHAIN = {"IMAGE": ["seedream_5.5", "seedream_5.0_lite"],
               "VIDEO": ["seedance_2.0_mini", "seedance_pro_fast"]}
MODEL_MIN_SEC = {"seedance_2.0_mini": 4, "seedance_pro_fast": 5}   # 规则①：下限随模型（实测 ms 校验）
RESOLUTION = {"IMAGE": "2K", "VIDEO": "720p"}
# 规则②：专有名词 → 泛化描述（实测 20115 触发词表）
SANITIZE = {"沈青梧": "白衣剑修", "赵衡": "黑衣剑修", "长老": "灰袍长者",
            "青霄宗": "古老宗门", "玄铁令": "令牌", "断剑": "长剑"}
_canvas_cache: str | None = None
_voice_cache: tuple[str, str] | None = None


class JimengError(RuntimeError):
    def __init__(self, code, message, payload=None):
        diag = ""
        err = (payload or {}).get("error") or {}
        ds = err.get("diagnostics") or (payload or {}).get("diagnostics") or []
        if ds:
            diag = " | " + "; ".join(str(x.get("detail", x)) if isinstance(x, dict) else str(x) for x in ds)
        super().__init__(f"jimeng[{code}] {message}{diag}")
        self.code, self.payload = code, payload or {}


def _cli(args: list[str], timeout: int = 600) -> dict:
    p = subprocess.run([os.getenv("HUANMU_JIMENG_CLI") or "dreamina-canvas", *args, "--non-interactive", "--format", "json"],
                       capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    try:
        out = json.loads(p.stdout or p.stderr)
    except json.JSONDecodeError as e:
        raise JimengError(-1, f"CLI 回执不可解析: {p.stdout[-200:]}{p.stderr[-200:]}") from e
    if not out.get("ok"):
        err = out.get("error") or {}
        raise JimengError(err.get("code"), err.get("message"), out)
    return out.get("data") or {}


def canvas_id() -> str:
    global _canvas_cache
    if _canvas_cache:
        return _canvas_cache
    env = os.environ.get("HUANMU_JIMENG_CANVAS")
    if env:
        _canvas_cache = env
        return env
    cur = _cli(["canvas", "current"]).get("currentCanvas")
    if cur and cur.get("canvas"):
        _canvas_cache = cur["canvas"]["projectId"]
    else:
        _canvas_cache = _cli(["canvas", "create", CANVAS_NAME, "--use"])["project"]["projectId"]
    return _canvas_cache


def sanitize(prompt: str) -> str:
    for k, v in SANITIZE.items():
        prompt = prompt.replace(k, v)
    return re.sub(r"@[A-Za-z0-9_一-鿿]+", "", prompt)


def clip_seconds(duration_sec: float) -> int:
    return max(4, math.ceil(duration_sec))          # 规则①


def _prompt(t: dict) -> str:
    return (f"修仙漫剧风格：{t.get('sceneLabel', '')}，{t.get('charsLabel', '')}，"
            "清冷晨光，电影感构图，单一动作。")


def _quote_item_error(q: dict) -> int | None:
    items = q.get("items") or []
    return items[0].get("error", {}).get("code") if items and items[0].get("error") else None


def element_ref(t: dict) -> str | None:
    """faceKey → element 主体节点 ID（env JSON 映射）；未配置返回 None 走纯文生。"""
    raw = os.environ.get("HUANMU_JIMENG_ELEMENTS")
    if not raw or not t.get("faceKey"):
        return None
    try:
        return (json.loads(raw) or {}).get(t["faceKey"])
    except json.JSONDecodeError:
        return None


def voice_pick() -> tuple[str, str]:
    """TTS 音色：env 覆盖优先；否则 voice ls 目录取首个带 voiceId 条目（缓存留痕）。"""
    global _voice_cache
    env = os.environ.get("HUANMU_JIMENG_VOICE")
    if env:
        return env, os.environ.get("HUANMU_JIMENG_VOICE_NAME", env)
    if _voice_cache:
        return _voice_cache
    data = _cli(["voice", "ls"])
    items = list(data.get("items") or [])
    for m in (data.get("models") or {}).values():
        items += list((m or {}).get("items") or [])
    for it in items:
        if it.get("voiceId"):
            _voice_cache = (it["voiceId"], it.get("voiceName") or it["voiceId"])
            return _voice_cache
    raise JimengError(-1, "voice ls 目录无可用音色")


def _probe_dur(path: Path) -> float:
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                       capture_output=True, text=True, timeout=60)
    return round(float(p.stdout.strip()), 2) if p.returncode == 0 and p.stdout.strip() else 0.0


class ReviewRequired(RuntimeError):
    """提交结果不确定时禁止再次运行节点。"""


def check_quote(channel, quote):
    cap = os.getenv("HUANMU_CAP_" + channel)
    if cap is not None:
        amount = quote.get("totalMaxCredits")
        if type(amount) is not int or not 0 <= amount <= int(cap) or _quote_item_error(quote):
            raise ReviewRequired(f"{channel} 报价不可用或超过单笔上限")


def _run_wait(node_id: str, proj: str, t: dict, **meta) -> dict:
    save = t.get("_checkpoint", lambda **kw: None)
    save(phase="SUBMITTING", nodeId=node_id, jimengProjectId=proj, submitId=None, **meta)
    run = _cli(["node", "run", "--node-id", node_id, "--project-id", proj], timeout=560)
    sid = (run.get("submission") or {}).get("submitId") or ((run.get("items") or [{}])[0].get("submitId"))
    if sid:
        save(phase="SUBMITTED", submitId=sid)
        return _wait(sid, proj)
    return ((run.get("node") or {}).get("resources") or [{}])[0]


def _wait(sid, proj):
    result = _cli(["operation", "wait", sid, "--project-id", proj], timeout=560)
    return (result.get("resources") or [{}])[0]


def _resume(state):
    if state["phase"] == "READY":
        return {"resourceId": state["jimengResourceId"]}
    if state["phase"] == "SUBMITTED" and state.get("submitId"):
        res = _wait(state["submitId"], state["jimengProjectId"])
        if (res.get("state") or res.get("status")) in ("success", "succeeded", "SUCCEEDED"):
            return res
    raise ReviewRequired("平台受理结果未知，请核查节点后处理")


def _credits(res: dict, res_id: str, proj: str):
    """即梦侧积分快照：wait 回执缺 creditsAmount 时按 skill 定向补查 resource get（只读）。"""
    c = res.get("creditsAmount")
    if c is not None:
        return c
    return _cli(["resource", "get", res_id, "--project-id", proj]).get("creditsAmount")


def _generate(channel: str, t: dict, prompt: str) -> tuple[str, dict, int | None]:
    """保存→报价(5006 换档)→run→20115 泛化重试一次。返回 (resourceId, 回执, 实际秒数)。"""
    proj = canvas_id()
    elem = element_ref(t)
    mode = ("i2i" if channel == "IMAGE" else "m2v") if elem else ("t2i" if channel == "IMAGE" else "t2v")
    ref_args = ["--ref", f"node:{elem}"] if elem else []
    if elem:
        prompt = f"以 {{{{node:{elem}}}}} 为角色主体参考，" + prompt
    node_id = None
    for model in MODEL_CHAIN[channel]:
        dur = max(MODEL_MIN_SEC.get(model, 4), math.ceil(t["durationSec"])) if channel == "VIDEO" else None
        args = ["node", "create" if node_id is None else "edit", channel.lower(),
                "--project-id", proj, "--mode", mode,
                "--model", model, "--resolution", RESOLUTION[channel],
                "--ratio", "16:9", "--count", "1", "--prompt", prompt,
                "--title", f"网关镜{t['shotNo']}", *ref_args]
        if node_id:
            args += ["--node-id", node_id]
        if dur:
            args += ["--duration", str(dur)]
        data = _cli(args)
        node_id = data["node"]["nodeId"]
        q = _cli(["node", "quote", "--node-id", node_id, "--project-id", proj])
        if _quote_item_error(q) == 5006:            # 规则③：VIP 门换档
            continue
        check_quote(channel, q)
        break
    else:
        raise JimengError(5006, "模型兜底链全部 VIP 受限")
    for attempt in range(2):
        res = _run_wait(node_id, proj, t, durationSec=dur)
        state = res.get("state") or res.get("status")
        if state in ("success", "succeeded", "SUCCEEDED"):
            return res["resourceId"], res, dur
        if res.get("errorCode") == 20115 and attempt == 0 and not os.getenv("HUANMU_SINGLE_ATTEMPT"):   # 规则②：版权门泛化重试
            prompt = sanitize(prompt)
            _cli(["node", "edit", channel.lower(), "--node-id", node_id, "--project-id", proj,
                  "--mode", mode, "--prompt", prompt, *ref_args])
            continue
        raise JimengError(res.get("errorCode"), res.get("message") or f"生成终态 {state} waitRes={res}", res)
    raise JimengError(20115, "版权校验重试后仍失败")


class JimengProvider(MockProvider):
    """即梦真供应商：render = 提交+等待+下载，同步阻塞于 worker executor。"""

    real = True

    def render(self, d: Path, t: dict) -> dict:
        state = t.get("_state", {})
        if state.get("phase"):
            proj = state["jimengProjectId"]
            res = _resume(state)
            dur = state.get("durationSec")
            voice_id, voice_name = state.get("voiceId"), state.get("voiceName")
        elif self.channel == "AUDIO":
            res, voice_id, voice_name, proj = self._audio(d, t)
        elif self.channel in ("IMAGE", "VIDEO"):
            _, res, dur = _generate(self.channel, t, _prompt(t))
            proj = canvas_id()
        else:
            raise NotImplementedError(self.channel)
        res_id = res["resourceId"]
        if "_checkpoint" in t:
            t["_checkpoint"](phase="READY", jimengResourceId=res_id, jimengProjectId=proj)
        if self.channel == "AUDIO":
            return self._download_audio(d, t, res, voice_id, voice_name, proj)
        if self.channel == "IMAGE":
            base = f"shot{t['shotNo']}" + (f"-{t['cand']}" if t.get("cand") is not None else "") + ".png"
            _cli(["resource", "download", res_id, "--project-id", proj,
                  "--output", str(d / base)])
            return {"file": base, "faceKey": t.get("faceKey"),
                    "jimengResourceId": res_id, "jimengCredits": _credits(res, res_id, proj)}
        base = f"shot{t['shotNo']}.mp4"
        _cli(["resource", "download", res_id, "--project-id", proj,
              "--output", str(d / base)])
        ffmpeg(["-sseof", "-0.2", "-i", base, "-update", "1", "-frames:v", "1",
                f"last{t['shotNo']}.png"], d)
        return {"file": base, "lastFrame": f"last{t['shotNo']}.png",
                "jimengResourceId": res_id, "jimengCredits": _credits(res, res_id, proj),
                "durationSec": dur}

    def _audio(self, d: Path, t: dict) -> tuple:
        """TTS：台词 → node create audio --mode tts → 下载转 16k mono wav（mock 同口径）。"""
        line = ((t.get("dialogue") or {}).get("line") or "").strip()
        if not line:
            raise JimengError(2, "AUDIO 任务缺台词 line")
        voice_id, voice_name = voice_pick()
        proj = canvas_id()
        args = ["node", "create", "audio", "--project-id", proj, "--mode", "tts",
                "--voice-id", voice_id, "--prompt", line, "--title", f"网关镜{t['shotNo']}配音"]
        node_id = _cli(args)["node"]["nodeId"]
        q = _cli(["node", "quote", "--node-id", node_id, "--project-id", proj])
        if _quote_item_error(q) == 5006:
            raise JimengError(5006, "TTS 音色 VIP 受限（HUANMU_JIMENG_VOICE 换非会员音色）")
        check_quote("AUDIO", q)
        for attempt in range(2):
            res = _run_wait(node_id, proj, t, voiceId=voice_id, voiceName=voice_name)
            state = res.get("state") or res.get("status")
            if state in ("success", "succeeded", "SUCCEEDED"):
                break
            if res.get("errorCode") == 20115 and attempt == 0 and not os.getenv("HUANMU_SINGLE_ATTEMPT"):
                line = sanitize(line)
                _cli(["node", "edit", "audio", "--node-id", node_id, "--project-id", proj,
                      "--mode", "tts", "--voice-id", voice_id, "--prompt", line])
                continue
            raise JimengError(res.get("errorCode"), res.get("message") or f"TTS 终态 {state}", res)
        else:
            raise JimengError(20115, "TTS 版权校验重试后仍失败")
        return res, voice_id, voice_name, proj

    def _download_audio(self, d, t, res, voice_id, voice_name, proj):
        src = d / f"shot{t['shotNo']}.dl"
        _cli(["resource", "download", res["resourceId"], "--project-id", proj, "--output", str(src)])
        base = f"shot{t['shotNo']}.wav"
        ffmpeg(["-i", src.name, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", base], d)
        return {"file": base, "durationSec": _probe_dur(d / base),
                "jimengResourceId": res["resourceId"],
                "jimengCredits": _credits(res, res["resourceId"], proj),
                "voiceId": voice_id, "voiceName": voice_name}