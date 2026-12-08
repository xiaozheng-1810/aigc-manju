"""分镜 mock Agent（R2 最小版）：
- storyboard.compile：剧本 → 3 镜 ShotSpec（简化时长分配：target/镜数，0.5 步进；完整求解器 R3）
- storyboard.judge：最小子集机械判据（时长区间/合计/封闭枚举/一镜一动作/锚点存在），fail-closed
R3 升级：12–20 镜 + 完整求解器 + 36 条判据 + 定向修订。"""
from __future__ import annotations

from .. import db
from ..envelope import Artifact, JudgeItem, JudgeReport, ResultEnvelope, TaskEnvelope
from ..llm import chat_json

SHOT_SIZES = {"ELS", "LS", "FS", "MS", "MCU", "CU", "ECU"}
CAMERAS = {"CAM1", "CAM2", "CAM3", "CAM4"}
MOVEMENTS = {"STATIC", "PAN", "TILT", "PUSH_IN", "PULL_OUT", "TRUCK", "FOLLOW"}

SHOT_TEMPLATE = [
    {"shotSize": "MS",  "camera": "CAM2", "movement": "STATIC",  "motive": "空间交代"},
    {"shotSize": "MCU", "camera": "CAM1", "movement": "PUSH_IN", "motive": "情绪推进"},
    {"shotSize": "MS",  "camera": "CAM3", "movement": "STATIC",  "motive": "信息揭示"},
]


def _compile(task: TaskEnvelope) -> ResultEnvelope:
    script_ref = task.payload.get("scriptRef") or f"ref://script/{task.runNo}/story.script"
    script = db.latest_artifact(script_ref)
    if script is None:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "UPSTREAM_MISSING", "message": script_ref})
    target = float(task.payload.get("targetSec", 24))
    scenes = script["scenes"]
    n = len(scenes)
    dur = round(target / n * 2) / 2  # 0.5 步进；R2 简化分配（3 镜 × 8s = 24s）
    shots = []
    for i, sc in enumerate(scenes):
        t = SHOT_TEMPLATE[i % len(SHOT_TEMPLATE)]
        shots.append({
            "shotNo": i + 1,
            "shotSize": t["shotSize"], "camera": t["camera"],
            "movement": t["movement"], "motive": t["motive"],
            "durationSec": dur,
            "sceneAnchor": sc["sceneAnchor"], "chars": sc["chars"],
            "action": sc["action"],
            "startState": sc["startState"], "endState": sc["endState"],
            "propHolder": sc["propHolder"],
            "dialogue": sc["dialogue"],
            "light": "主光:晨光自东" if sc["sceneAnchor"] == "@SCN_山门" else "主光:殿门天光",
            "genUnit": i + 1,
        })
    content = chat_json("storyboard", "compile", {
        "episodeNo": script.get("episodeNo", 1),
        "targetSec": target, "totalSec": round(dur * n, 1),
        "shotCount": n, "shots": shots,
        "note": "R2 最小版：3 镜简化时长分配；12–20 镜完整求解器 R3 落地",
    }, task.runNo, task.stepKey, str(task.revisionNo))
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType="storyboard", refUri=f"ref://storyboard/{task.runNo}/{task.stepKey}", content=content)],
        judgeReport=JudgeReport(total=0, failed=0, items=[]),
    )


def _judge(task: TaskEnvelope) -> ResultEnvelope:
    sb_ref = task.payload.get("storyboardRef") or f"ref://storyboard/{task.runNo}/board.compile"
    sb = db.latest_artifact(sb_ref)
    if sb is None:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "UPSTREAM_MISSING", "message": sb_ref})
    registered = {a["anchor_code"] for a in db.anchors(int(task.payload.get("projectId", 1001)))}
    items: list[JudgeItem] = []

    def check(rule: str, ok: bool, shot_no: int | None, detail: str, fix: str):
        items.append(JudgeItem(rule=rule, shotNo=shot_no, passed=ok, detail=detail, fix=fix))

    total = 0.0
    for s in sb["shots"]:
        no = s["shotNo"]
        total += s["durationSec"]
        check("SHOT-DURATION-RANGE", 4 <= s["durationSec"] <= 15, no,
              f"时长 {s['durationSec']}s", "单镜 4~15s")
        check("SHOT-SIZE-ENUM", s["shotSize"] in SHOT_SIZES, no, s["shotSize"], "景别封闭枚举")
        check("SHOT-CAM-ENUM", s["camera"] in CAMERAS, no, s["camera"], "机位 CAM1~CAM4")
        check("SHOT-MOVEMENT-ENUM", s["movement"] in MOVEMENTS, no, s["movement"], "运动封闭枚举")
        check("SHOT-ONE-ACTION", isinstance(s["action"], str) and "、" not in s["action"], no,
              s["action"], "一镜一动作")
        anchors = [s["sceneAnchor"], *s["chars"], *s["propHolder"].keys(), *s["propHolder"].values()]
        missing = [a for a in anchors if a.startswith("@") and a not in registered]
        check("SHOT-ANCHOR-REGISTERED", not missing, no, ",".join(missing) or "全部已登记", "先登记锚点再引用")
    check("EP-TOTAL-DURATION", abs(total - sb["targetSec"]) < 0.05, None,
          f"合计 {total}s / 目标 {sb['targetSec']}s", "合计严格等于目标")

    failed = [i for i in items if not i.passed]
    report = JudgeReport(total=len(items), failed=len(failed), items=items)
    content = {"storyboardRef": sb_ref, "total": len(items), "failed": len(failed),
               "failedShots": sorted({i.shotNo for i in failed if i.shotNo is not None})}
    return ResultEnvelope(
        taskId=task.taskId,
        status="ok" if not failed else "insufficient_evidence",   # fail-closed：BLOCK 不过即拦
        artifacts=[Artifact(artifactType="judge_report", refUri=f"ref://judge_report/{task.runNo}/{task.stepKey}", content=content)],
        judgeReport=report,
    )


def run(task: TaskEnvelope) -> ResultEnvelope:
    if task.taskType == "storyboard.compile":
        return _compile(task)
    if task.taskType == "storyboard.judge":
        return _judge(task)
    return ResultEnvelope(taskId=task.taskId, status="failed",
                          error={"code": "UNKNOWN_STEP", "message": task.taskType})