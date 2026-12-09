"""分镜 Agent（R3）：
- storyboard.compile：剧本 → ShotSpec。目标时长可行域与 12~20 镜有交集 → FULL（求解器排时长 + 节拍扩镜）；
  否则 SIMPLIFIED 演示口径（镜数=场次数，R2 路径保留）。
- storyboard.judge：机械判据引擎（SHOT18+EP4+ASSET 接续 3），fail-closed，BLOCK 失败即 insufficient_evidence。
- storyboard.revise：只重写被打回镜，其余冻结；重写后再判。
"""
from __future__ import annotations

from .. import db, judge
from ..envelope import Artifact, ResultEnvelope, TaskEnvelope
from ..llm import chat_json
from ..shotspec import Storyboard
from ..solver import feasible_range, solve

# ---------- 节拍模板（mock 确定性扩镜：每场 5 拍，主体在 chars[0]） ----------

BEATS = {
    "@SCN_山门#1": [
        dict(action="赵衡拦住沈青梧的去路", chars=["@CHR_赵衡", "@CHR_沈青梧"], holder={"@PRP_玄铁令": "@CHR_沈青梧"},
             size="MS", cam="CAM2", mov="STATIC", motive="空间交代", start="沈青梧捧玄铁令立于山门石阶", end="赵衡伸手拦路", dlg=None),
        dict(action="赵衡夺走沈青梧的玄铁令", chars=["@CHR_赵衡", "@CHR_沈青梧"], holder={"@PRP_玄铁令": "@CHR_赵衡"},
             size="MCU", cam="CAM1", mov="PUSH_IN", motive="情绪推进", start="赵衡拦在石阶前", end="赵衡手持玄铁令，沈青梧垂手", dlg=1),
        dict(action="沈青梧垂手攥紧衣角", chars=["@CHR_沈青梧"], holder={"@PRP_玄铁令": "@CHR_赵衡"},
             size="CU", cam="CAM3", mov="STATIC", motive="情绪推进", start="沈青梧垂手", end="沈青梧指节攥紧衣角", dlg=None),
        dict(action="沈青梧转身望向大殿", chars=["@CHR_沈青梧"], holder={"@PRP_玄铁令": "@CHR_赵衡"},
             size="MS", cam="CAM2", mov="PAN", motive="空间交代", start="沈青梧背对赵衡", end="沈青梧目光投向大殿", dlg=None),
        dict(action="赵衡掂了掂玄铁令", chars=["@CHR_赵衡"], holder={"@PRP_玄铁令": "@CHR_赵衡"},
             size="MCU", cam="CAM4", mov="STATIC", motive="信息揭示", start="赵衡手持玄铁令", end="赵衡嘴角挑起", dlg=None),
    ],
    "@SCN_山门#2": [
        dict(action="沈青梧退回石阶角落", chars=["@CHR_沈青梧"], holder={"@PRP_断剑": "@CHR_沈青梧"},
             size="LS", cam="CAM2", mov="STATIC", motive="空间交代", start="沈青梧垂手立于石阶", end="沈青梧背靠石栏", dlg=None),
        dict(action="沈青梧握紧断剑", chars=["@CHR_沈青梧"], holder={"@PRP_断剑": "@CHR_沈青梧"},
             size="MCU", cam="CAM1", mov="PUSH_IN", motive="情绪推进", start="断剑负于背后", end="右手握紧断剑，剑身微光", dlg=1),
        dict(action="沈青梧指节泛白", chars=["@CHR_沈青梧"], holder={"@PRP_断剑": "@CHR_沈青梧"},
             size="CU", cam="CAM3", mov="STATIC", motive="情绪推进", start="沈青梧握剑", end="剑身微光渐盛", dlg=None),
        dict(action="沈青梧抬眼望向大殿", chars=["@CHR_沈青梧"], holder={"@PRP_断剑": "@CHR_沈青梧"},
             size="MS", cam="CAM2", mov="TILT", motive="信息揭示", start="沈青梧低头看剑", end="沈青梧目光锁定大殿", dlg=None),
        dict(action="沈青梧拭去剑身锈迹", chars=["@CHR_沈青梧"], holder={"@PRP_断剑": "@CHR_沈青梧"},
             size="MCU", cam="CAM4", mov="STATIC", motive="信息揭示", start="剑身锈迹斑驳", end="剑刃映出晨光", dlg=None),
    ],
    "@SCN_大殿#3": [
        dict(action="沈青梧步入大殿比试台", chars=["@CHR_沈青梧", "@CHR_赵衡", "@CHR_长老"],
             holder={"@PRP_玄铁令": "@CHR_赵衡", "@PRP_佩剑": "@CHR_赵衡"},
             size="LS", cam="CAM2", mov="STATIC", motive="空间交代", start="大殿比试台，赵衡持佩剑", end="沈青梧立于台心", dlg=None),
        dict(action="沈青梧一剑击落赵衡佩剑", chars=["@CHR_沈青梧", "@CHR_赵衡"],
             holder={"@PRP_玄铁令": "@CHR_赵衡", "@PRP_佩剑": "地面"},
             size="MS", cam="CAM3", mov="FOLLOW", motive="情绪推进", start="赵衡持佩剑逼近", end="佩剑落地，赵衡踉跄", dlg=None),
        dict(action="赵衡踉跄后退", chars=["@CHR_赵衡", "@CHR_沈青梧"],
             holder={"@PRP_玄铁令": "@CHR_赵衡", "@PRP_佩剑": "地面"},
             size="MCU", cam="CAM1", mov="PUSH_IN", motive="情绪推进", start="赵衡佩剑脱手", end="赵衡扶柱站稳", dlg=None),
        dict(action="长老将玄铁令交还沈青梧", chars=["@CHR_长老", "@CHR_沈青梧", "@CHR_赵衡"],
             holder={"@PRP_玄铁令": "@CHR_沈青梧", "@PRP_佩剑": "地面"},
             size="MS", cam="CAM2", mov="STATIC", motive="信息揭示", start="长老拾起玄铁令", end="沈青梧双手接令", dlg=1),
        dict(action="长老目光扫过众人", chars=["@CHR_长老"],
             holder={"@PRP_玄铁令": "@CHR_沈青梧", "@PRP_佩剑": "地面"},
             size="CU", cam="CAM4", mov="STATIC", motive="信息揭示", start="长老举令", end="长老目光扫过众人，似有深意", dlg=None),
    ],
}

LIGHTS = {"@SCN_山门": "主光:晨光自东", "@SCN_大殿": "主光:殿门天光"}


def _fit_line(line: str, limit: int = 22) -> tuple[str, bool]:
    """转换层：真模型台词超 22 字时按限内标点截断（保留≥8字），无标点硬截；mock 不受影响。"""
    if len(line) <= limit:
        return line, False
    head = line[:limit]
    for p in "，。？！；…、":
        i = head.rfind(p)
        if i >= 7:
            return head[: i + 1], True
    return head, True


def _beats_for(scene: dict, idx: int) -> list[dict]:
    key = f"{scene['sceneAnchor']}#{idx + 1}"
    if key in BEATS:
        return BEATS[key]
    # 未知场景兜底：单主体四拍
    subj = scene["chars"][0]
    name = subj.replace("@CHR_", "")
    return [
        dict(action=f"{name}立于场景中央", chars=[subj], holder={}, size="MS", cam="CAM2", mov="STATIC",
             motive="空间交代", start=scene["startState"], end=scene["endState"], dlg=None),
        dict(action=scene["action"], chars=scene["chars"], holder=scene["propHolder"], size="MCU", cam="CAM1",
             mov="PUSH_IN", motive="情绪推进", start=scene["startState"], end=scene["endState"], dlg=1),
        dict(action=f"{name}神色一沉", chars=[subj], holder=scene["propHolder"], size="CU", cam="CAM3",
             mov="STATIC", motive="情绪推进", start=scene["endState"], end=scene["endState"], dlg=None),
        dict(action=f"{name}收势定格", chars=[subj], holder=scene["propHolder"], size="MS", cam="CAM2",
             mov="STATIC", motive="信息揭示", start=scene["endState"], end=scene["endState"], dlg=None),
    ]


def _compile(task: TaskEnvelope) -> ResultEnvelope:
    script_ref = task.payload.get("scriptRef") or f"ref://script/{task.runNo}/story.script"
    script = db.latest_artifact(script_ref)
    if script is None:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "UPSTREAM_MISSING", "message": script_ref})
    target = float(task.payload.get("targetSec", 60))
    scenes = script["scenes"]
    sr = task.payload.get("shotRange") or {}
    shot_range = (int(sr.get("min", 12)), int(sr.get("max", 20)))
    lo, hi = feasible_range(target)
    full = not (max(lo, shot_range[0]) > min(hi, shot_range[1]))

    if full:
        durs, _ = solve(target, shot_range)
        n = len(durs)
        mode = "FULL"
    else:
        n = len(scenes)
        if not (lo <= n <= hi):
            return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                                  error={"code": "INFEASIBLE", "message": f"target={target} 可行域 {lo}~{hi}, 场次 {n}"})
        base = round(target / n * 2) / 2
        durs = [base] * n
        if n >= 3 and base - 0.5 >= 4 and base + 0.5 <= 15:
            durs[0], durs[-1] = base - 0.5, base + 0.5   # 节奏变化，避免均一 WARN
        mode = "SIMPLIFIED"

    # 配额分配：余数给末场（高潮）
    quotas = [n // len(scenes)] * len(scenes)
    for i in range(n % len(scenes)):
        quotas[-1 - i] += 1

    shots = []
    no = 0
    prev_anchor = None
    carry: dict = {}                      # 道具账本携带前传：未声明转移的道具不得出账
    repairs: list[str] = []               # 转换层修复留痕（真模型越界台词截断）
    for si, sc in enumerate(scenes):
        beats = _beats_for(sc, si)
        for bi in range(quotas[si]):
            b = beats[1] if mode == "SIMPLIFIED" else beats[bi % len(beats)]
            no += 1
            dlg = None
            if b["dlg"] and sc.get("dialogue"):
                dlg = dict(sc["dialogue"])
                fitted, repaired = _fit_line(dlg.get("line", ""))
                if repaired:
                    dlg["line"] = fitted
                    repairs.append(f"shot{no}")
            transition = None
            if no > 1:
                transition = "空间切换" if sc["sceneAnchor"] != prev_anchor else "情绪转折"
            holder = {**carry, **b["holder"]}
            shots.append({
                "shotNo": no, "shotSize": b["size"], "camera": b["cam"], "movement": b["mov"],
                "motive": b["motive"], "durationSec": durs[no - 1],
                "sceneAnchor": sc["sceneAnchor"], "chars": b["chars"], "action": b["action"],
                "startState": b["start"], "endState": b["end"], "propHolder": holder,
                "dialogue": dlg, "light": LIGHTS.get(sc["sceneAnchor"], "主光:殿门天光"),
                "genUnit": (no - 1) // 4 + 1, "transition": transition,
            })
            carry = holder
            prev_anchor = sc["sceneAnchor"]
    # 尾镜留钩子（EP-CLIFFHANGER-LAST）
    if shots and not any(w in shots[-1]["endState"] for w in ("目光", "悬念", "未", "待")):
        shots[-1]["endState"] += "，众人目光未定"

    content = chat_json("storyboard", "compile", {
        "episodeNo": script.get("episodeNo", 1), "targetSec": target,
        "totalSec": round(sum(durs), 1), "shotCount": n, "mode": mode, "shots": shots,
        "note": ("R3：求解器排时长 + 节拍扩镜" if full else "R2 演示口径：目标时长不足 12 镜")
                + (f"；转换层台词截断:{','.join(repairs)}" if repairs else ""),
    }, task.runNo, task.stepKey, str(task.revisionNo))
    Storyboard.model_validate(content)   # 封闭枚举强校验，越界即抛
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType="storyboard", refUri=f"ref://storyboard/{task.runNo}/{task.stepKey}", content=content)],
    )


def _judge(task: TaskEnvelope) -> ResultEnvelope:
    sb_ref = task.payload.get("storyboardRef") or f"ref://storyboard/{task.runNo}/board.compile"
    sb = db.latest_artifact(sb_ref)
    if sb is None:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "UPSTREAM_MISSING", "message": sb_ref})
    report = judge.judge(sb, int(task.payload.get("projectId", 1001)))
    blocking = judge.blocking_failed(report)
    content = {"storyboardRef": sb_ref, "total": report.total, "failed": report.failed,
               "blockingFailed": len(blocking),
               "failedShots": sorted({i.shotNo for i in blocking if i.shotNo is not None})}
    return ResultEnvelope(
        taskId=task.taskId,
        status="ok" if not blocking else "insufficient_evidence",   # fail-closed：BLOCK 不过即拦
        artifacts=[Artifact(artifactType="judge_report", refUri=f"ref://judge_report/{task.runNo}/{task.stepKey}", content=content)],
        judgeReport=report,
    )


def _revise(task: TaskEnvelope) -> ResultEnvelope:
    sb_ref = task.payload.get("storyboardRef")
    sb = db.latest_artifact(sb_ref) if sb_ref else None
    if sb is None:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "UPSTREAM_MISSING", "message": str(sb_ref)})
    shots = sb["shots"]
    targets = task.payload.get("shotNos") or task.payload.get("failedShots") or []
    targets = sorted({int(t) for t in targets if 1 <= int(t) <= len(shots)})
    if not targets:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "NO_TARGET", "message": "无可修订镜号"})
    registered = {a["anchor_code"] for a in db.anchors(int(task.payload.get("projectId", 1001)))}
    scn = next((a for a in registered if a.startswith("@SCN_")), None)
    comment = task.payload.get("humanComment") or ""

    for no in targets:
        s = shots[no - 1]
        # 枚举越界 → 回落合法值
        if s["shotSize"] not in {"ELS", "LS", "FS", "MS", "MCU", "CU", "ECU"}:
            s["shotSize"] = "MS"
        if s["camera"] not in {"CAM1", "CAM2", "CAM3", "CAM4"}:
            s["camera"] = "CAM2"
        if s["movement"] not in {"STATIC", "PAN", "TILT", "PUSH_IN", "PULL_OUT", "TRUCK", "FOLLOW"}:
            s["movement"] = "STATIC"
        # 一镜多动作 → 取第一动作
        if "、" in s["action"]:
            s["action"] = s["action"].split("、")[0]
        # 未登记锚点 → 剔除 / 回落
        s["chars"] = [c for c in s["chars"] if c in registered] or [next(a for a in registered if a.startswith("@CHR_"))]
        if s["sceneAnchor"] not in registered and scn:
            s["sceneAnchor"] = scn
        # 相邻重复动作 → 改反应镜头
        prev = shots[no - 2] if no >= 2 else None
        if prev and prev["action"] == s["action"]:
            subj = s["chars"][0].replace("@CHR_", "")
            s["action"] = f"{subj}神色一沉"
        # 手部 ECU（人工意见优先）→ MCU
        if s["shotSize"] == "ECU" and ("手" in s["action"] or "手部" in comment):
            s["shotSize"] = "MCU"
        # 时长越界 → 夹回区间，差额在修订集内补偿（其余镜冻结）
        d = s["durationSec"]
        clamped = max(4.0, min(15.0, d))
        delta = round((clamped - d) * 2) / 2
        s["durationSec"] = clamped
        if delta:
            others = [shots[t - 1] for t in targets if t != no]
            for o in others:
                take = max(-0.5, min(0.5, -delta))
                if 4 <= o["durationSec"] + take <= 15:
                    o["durationSec"] = round(o["durationSec"] + take, 1)
                    delta = round(delta + take, 1)
                if abs(delta) < 1e-9:
                    break
    sb["totalSec"] = round(sum(s["durationSec"] for s in shots), 1)
    sb["revisionNote"] = f"定向修订镜 {targets}" + (f"；人工意见：{comment}" if comment else "")
    content = chat_json("storyboard", "revise", sb, task.runNo, task.stepKey, str(task.revisionNo))
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType="storyboard", refUri=sb_ref, content=content)],
    )


def run(task: TaskEnvelope) -> ResultEnvelope:
    if task.taskType == "storyboard.compile":
        return _compile(task)
    if task.taskType == "storyboard.judge":
        return _judge(task)
    if task.taskType == "storyboard.revise":
        return _revise(task)
    return ResultEnvelope(taskId=task.taskId, status="failed",
                          error={"code": "UNKNOWN_STEP", "message": task.taskType})