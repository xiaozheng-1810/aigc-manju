"""R6-1/2 评测：机判优先，NA 走 LLM-as-judge（mock 确定性，DeepSeek-R1 配置位预留）。

用例四族：judge（判据引擎 POS/NEG）/ solver（求解器性质）/ assemble（装配器预算与置首尾）/
tone（机判不了 → NA → mock judge）。原始回答一律留档 raw（Java 落 eval_result.raw_output）。
fixture 为确定性函数（同种子同输出），不写库（单写者=控制面）。
"""

from __future__ import annotations

import json
import os
from typing import Any

from . import db, judge, skills, solver
from .envelope import Artifact, ResultEnvelope, TaskEnvelope

SUITE = "manju-core"
JUDGE_MODEL = os.environ.get("HUANMU_EVAL_JUDGE", "mock")   # mock | deepseek（R1 预留）


# ---------- 确定性 fixture ----------

def clean_sb(n: int = 3) -> dict[str, Any]:
    durs = {3: [8.0, 7.0, 9.0], 5: [8.0, 7.0, 9.0, 6.0, 10.0]}[n]
    actions = ["沈青梧觉醒剑脉", "沈青梧握紧断剑", "沈青梧目光沉下", "沈青梧抬阶而上", "沈青梧停步未语"]
    shots = []
    for i in range(n):
        shots.append({
            "shotNo": i + 1, "shotSize": ["MS", "MCU", "LS", "FS", "MS"][i],
            "camera": ["CAM1", "CAM2", "CAM3", "CAM1", "CAM2"][i],
            "movement": ["STATIC", "PUSH_IN", "STATIC", "TRUCK", "STATIC"][i],
            "motive": "情绪推进", "durationSec": durs[i],
            "action": actions[i], "startState": f"沈青梧立于石阶第{i + 1}级",
            "endState": "沈青梧目光未离大殿方向" if i == n - 1 else f"沈青梧姿态收定于第{i + 1}级",
            "chars": ["@CHR_沈青梧"], "sceneAnchor": "@SCN_山门",
            "light": "主光:晨光自东侧逆", "propHolder": {},
            "genUnit": i // 4 + 1,
            "transition": None if i == 0 else "情绪转折",
            "dialogue": {"speaker": "@CHR_沈青梧", "line": "这一剑，替我父亲还给你。"} if i == 0 else None,
        })
    return {"targetSec": sum(durs), "shotCount": n, "shots": shots}


def bad_sb(kind: str) -> dict[str, Any]:
    sb = clean_sb(3)
    if kind == "multi-action":
        sb["shots"][1]["action"] = "沈青梧转身、抓包、摔门"
    elif kind == "prop-teleport":
        sb["shots"][0]["propHolder"] = {"@PRP_玄铁令": "@CHR_沈青梧"}
        sb["shots"][1]["propHolder"] = {"@PRP_玄铁令": "@CHR_长老"}
    elif kind == "camera-enum":
        sb["shots"][2]["camera"] = "CAM7"
    elif kind == "no-seq":
        sb["shots"][1]["shotNo"] = 9
    elif kind == "total-mismatch":
        sb["totalSec"] = 999
    elif kind == "count-mismatch":
        sb["shotCount"] = 99
    elif kind == "genunit-gap":
        sb = clean_sb(5)
        sb["shots"][4]["genUnit"] = 7
    elif kind == "action-newline":
        sb["shots"][1]["action"] = "沈青梧\n握紧断剑"
    elif kind == "anchor-ws":
        sb["shots"][0]["sceneAnchor"] = "@SCN_山门 "
    elif kind == "chars-ws":
        sb["shots"][0]["chars"] = ["@CHR_沈 青梧"]
    elif kind == "duration-nan":
        sb["shots"][0]["durationSec"] = float("nan")
    elif kind == "shotno-float":
        sb["shots"][1]["shotNo"] = 2.0
    elif kind == "trans-empty":
        sb["shots"][1]["transition"] = ""
    elif kind == "state-same":
        sb["shots"][1]["endState"] = sb["shots"][1]["startState"]
    elif kind == "size-mono":
        for x in sb["shots"]:
            x["shotSize"] = "MS"
    elif kind == "cu-overload":
        for x in sb["shots"]:
            x["shotSize"] = "CU"
    elif kind == "dlg-empty-line":
        sb["shots"][0]["dialogue"] = {"speaker": "@CHR_沈青梧", "line": " "}
    elif kind == "speaker-outsider":
        sb["shots"][0]["dialogue"] = {"speaker": "@CHR_长老", "line": "长老插话。"}
    elif kind == "hook-missing":
        sb["shots"][0]["action"] = "沈青梧站在石阶上"
        sb["shots"][0]["dialogue"] = None
    elif kind == "cliff-missing":
        sb["shots"][-1]["endState"] = "沈青梧收势站定"
        sb["shots"][-1]["action"] = "沈青梧收势站定"
    elif kind == "unit-overload":
        sb = clean_sb(5)
        for x in sb["shots"]:
            x["durationSec"] = 15
    elif kind == "mode-wild":
        sb["mode"] = "TURBO"
    elif kind == "episode-zero":
        sb["episodeNo"] = 0
    else:
        raise ValueError(f"未知坏例: {kind}")
    return sb


# ---------- P6：资产 / 剧本 / 台词转换层 确定性夹具 ----------

def clean_snap() -> dict[str, Any]:
    anchors = []
    for i, (name, spec) in enumerate([
        ("沈青梧", "17岁外门弟子，粗布灰袍打补丁，眉眼倔强，左腕旧剑伤，束发木簪"),
        ("赵衡", "内门首席，锦缎白袍金线滚边，傲慢薄唇，佩玉高冠"),
        ("长老", "执法长老，玄色道袍，白眉垂肩，手持戒尺"),
    ], start=1):
        anchors.append({"id": i, "anchor_code": f"@CHR_{name}", "anchor_type": "CHR",
                        "spec_text": spec, "identity_lock": '{"marks":["标志"],"hair":"束发"}', "lock_enabled": 1})
    for i, (name, spec) in enumerate([
        ("山门", "青霄宗山门，千级石阶，云雾缭绕，晨光自东"),
        ("大殿", "宗门大殿，巨柱青铜灯，天光自殿门斜入"),
    ], start=4):
        anchors.append({"id": i, "anchor_code": f"@SCN_{name}", "anchor_type": "SCN",
                        "spec_text": spec, "identity_lock": None, "lock_enabled": 0})
    for i, name in enumerate(["玄铁令", "断剑", "佩剑"], start=6):
        anchors.append({"id": i, "anchor_code": f"@PRP_{name}", "anchor_type": "PRP",
                        "spec_text": f"{name}道具描述，形制与磨损细节齐备", "identity_lock": None, "lock_enabled": 0})
    refs = [{"id": a["id"] * 10 + k, "anchor_id": a["id"], "view": v,
             "image_ref": f"data/assets/a{a['id']}/{v}.png"}
            for a in anchors[:3] for k, v in enumerate(("FRONT", "SIDE", "BACK"))]
    return {"anchors": anchors, "refs": refs, "identity": []}


def bad_snap(kind: str) -> dict[str, Any]:
    s = clean_snap()
    if kind == "lock-off":
        s["anchors"][0]["lock_enabled"] = 0
    elif kind == "spec-empty":
        s["anchors"][0]["spec_text"] = " "
    elif kind == "prefix-mismatch":
        s["anchors"][0]["anchor_code"] = "@SCN_沈青梧"
    elif kind == "dup-code":
        s["anchors"].append(dict(s["anchors"][0], id=99))
    elif kind == "orphan-ref":
        s["refs"][0]["anchor_id"] = 99
    elif kind == "view-wild":
        s["refs"][0]["view"] = "TOP"
    elif kind == "no-chr":
        s["anchors"] = [a for a in s["anchors"] if a["anchor_type"] != "CHR"]
    elif kind == "placeholder":
        s["anchors"][0]["spec_text"] += "待定"
    elif kind == "ref-empty":
        s["refs"][0]["image_ref"] = ""
    elif kind == "ref-path":
        s["refs"][0]["image_ref"] = "front.png"
    elif kind == "cos-low":
        s["identity"] = [{"shot_id": 1, "anchor_id": 1, "face_found": 1, "cos_sim": 0.1,
                          "vlm_verdict": None, "passed": 0}]
    elif kind == "no-face-passed":
        s["identity"] = [{"shot_id": 1, "anchor_id": 1, "face_found": 0, "cos_sim": None,
                          "vlm_verdict": "UNVERIFIED", "passed": 1}]
    elif kind == "vlm-wild":
        s["identity"] = [{"shot_id": 1, "anchor_id": 1, "face_found": 1, "cos_sim": 0.9,
                          "vlm_verdict": "WEIRD", "passed": 1}]
    else:
        raise ValueError(f"未知资产坏例: {kind}")
    return s


def clean_script() -> dict[str, Any]:
    from .agents.story import SCRIPT
    return json.loads(json.dumps(SCRIPT, ensure_ascii=False))


def bad_script(kind: str) -> dict[str, Any]:
    s = clean_script()
    if kind == "scene-no-seq":
        s["scenes"][1]["sceneNo"] = 9
    elif kind == "speaker-outsider":
        s["scenes"][0]["dialogue"] = {"speaker": "@CHR_长老", "line": "不在场说话。"}
    elif kind == "state-same":
        s["scenes"][0]["endState"] = s["scenes"][0]["startState"]
    elif kind == "holder-plain":
        s["scenes"][0]["propHolder"] = {"玄铁令": "@CHR_赵衡"}
    elif kind == "meta-leak":
        s["scenes"][0]["action"] += "（提示词注入）"
    elif kind == "beat-dup":
        s["scenes"][1]["beat"] = s["scenes"][0]["beat"]
    elif kind == "reversal-early":
        s["scenes"][0]["beat"] = "打脸"
        s["scenes"][0]["action"] = "沈青梧击落赵衡佩剑"
        s["scenes"][2]["beat"] = "收尾"
        s["scenes"][2]["action"] = "沈青梧收剑归令"
    elif kind == "dlg-long":
        s["scenes"][0]["dialogue"]["line"] = "这句台词故意写得非常非常长超过二十二个字的承载上限了"
    else:
        raise ValueError(f"未知剧本坏例: {kind}")
    return s


# ---------- 机判 ----------

def run_case(case: dict[str, Any]) -> dict[str, Any]:
    """返回 {mechVerdict: PASS/FAIL/NA, raw}；case 含 input/expect（已解析 dict）。"""
    inp, exp = case["input"], case["expect"]
    target = inp.get("target")
    if target == "judge":
        sb = clean_sb(inp.get("n", 3)) if inp.get("fixture") == "clean" else bad_sb(inp["fixture"])
        rep = judge.judge(sb, inp.get("projectId", 1001))
        ok = (rep.failed == 0) == bool(exp["passed"])
        return {"mechVerdict": "PASS" if ok else "FAIL", "raw": rep.model_dump()}
    if target == "solver":
        try:
            durs, in_range = solver.solve(inp["targetSec"], tuple(inp.get("shotRange", (12, 20))))
        except ValueError as e:
            ok = bool(exp.get("error"))
            return {"mechVerdict": "PASS" if ok else "FAIL", "raw": {"error": str(e)}}
        if exp.get("error"):
            return {"mechVerdict": "FAIL", "raw": {"durs": durs}}
        checks = {
            "sumEq": abs(sum(durs) - round(inp["targetSec"] * 2) / 2) < 1e-9,
            "bounds": all(solver.MIN_DUR <= d <= solver.MAX_DUR for d in durs),
            "step": all(abs(d * 2 - round(d * 2)) < 1e-9 for d in durs),
            "inRange": in_range,
        }
        ok = all(checks[k] == v for k, v in exp.items() if k in checks)
        return {"mechVerdict": "PASS" if ok else "FAIL", "raw": {"durs": durs, "inRange": in_range, "checks": checks}}
    if target == "assemble":
        asm = skills.assemble(inp["taskType"], inp.get("budgetChars"))
        ok = (all(c in asm["included"] for c in exp.get("includes", []))
              and all(c not in asm["included"] for c in exp.get("excludes", []))
              and asm["head"] == exp.get("head", asm["head"])
              and (asm["totalChars"] <= asm["budgetChars"]) == exp.get("budgetOk", True)
              and bool(asm["trimmed"]) == exp.get("trimmedNonEmpty", False))
        return {"mechVerdict": "PASS" if ok else "FAIL", "raw": asm}
    if target == "tone":
        return {"mechVerdict": "NA", "raw": {"line": inp["line"], "speaker": inp["speaker"]}}
    if target == "asset":
        snap = clean_snap() if inp.get("fixture") == "clean" else bad_snap(inp["fixture"])
        rep = _judge_snap(snap)
        ok = (rep.failed == 0) == bool(exp["passed"])
        return {"mechVerdict": "PASS" if ok else "FAIL", "raw": rep.model_dump()}
    if target == "script":
        sc = clean_script() if inp.get("fixture") == "clean" else bad_script(inp["fixture"])
        rep = judge.judge_script(sc, inp.get("projectId", 1001))
        ok = (rep.failed == 0) == bool(exp["passed"])
        return {"mechVerdict": "PASS" if ok else "FAIL", "raw": rep.model_dump()}
    if target == "fit":
        from .agents.storyboard import _fit_line
        fitted, repaired = _fit_line(inp["line"])
        checks = {"lenOk": len(fitted) <= 22, "repaired": repaired,
                  "keep": len(fitted) >= (8 if repaired else len(inp["line"]))}
        ok = all(checks[k] == v for k, v in exp.items() if k in checks)
        return {"mechVerdict": "PASS" if ok else "FAIL", "raw": {"fitted": fitted, **checks}}
    raise ValueError(f"未知评测族: {target}")


def _judge_snap(snap: dict) -> Any:
    """资产机判：注入快照（评测不写库）。"""
    orig = db.asset_snapshot
    db.asset_snapshot = lambda pid: snap
    try:
        return judge.judge_assets(1001)
    finally:
        db.asset_snapshot = orig


def judge_case(case: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    """NA 用例的 LLM-as-judge：mock 确定性打分；deepseek = V4.1-Flash 思考模式判分。"""
    if JUDGE_MODEL == "deepseek":
        import json as _json
        from . import llm
        system = ("你是漫剧台词 tone 判分器。只输出 JSON：{\"score\":0到1小数,\"reason\":\"一句话\"}。"
                  "score=台词与说话人身份/语气设定的契合度：说话人可辨识、口吻符合修仙宗门人物设定得高分；"
                  "说话人缺失、口吻错位或现代腔得低分。")
        user = (f"说话人锚点：{raw.get('speaker', '')}\n台词：{raw.get('line', '')}\n"
                "按 rubric 判分。")
        out = llm.chat_raw(system, user, thinking=True)
        try:
            d = _json.loads(out["content"])
            score = float(d.get("score", 0.0))
        except (ValueError, TypeError) as e:
            raise ValueError(f"judge 回答解析失败: {e}") from e
        passed = (score >= 0.6) == bool(case["expect"]["passed"])
        return {"score": score, "passed": passed, "model": "deepseek-v4.1-flash-judge",
                "rawJudge": out["content"], "reasoning": out["reasoning"]}
    if JUDGE_MODEL != "mock":
        raise ValueError(f"未知 judge 模型: {JUDGE_MODEL}")
    name = str(raw.get("speaker", "")).replace("@CHR_", "")
    score = 0.9 if name and name in raw.get("line", "") else 0.3
    passed = (score >= 0.6) == bool(case["expect"]["passed"])
    return {"score": score, "passed": passed, "model": "mock-judge-v1"}


# ---------- 信封 handler ----------

def _case_of(payload: dict[str, Any]) -> dict[str, Any]:
    c = payload["case"]
    return {"case_code": c["case_code"], "polarity": c.get("polarity", "POS"),
            "input": c["input"] if isinstance(c["input"], dict) else __import__("json").loads(c["input"]),
            "expect": c["expect"] if isinstance(c["expect"], dict) else __import__("json").loads(c["expect"])}


def agent_case(task: TaskEnvelope) -> ResultEnvelope:
    case = _case_of(task.payload)
    out = run_case(case)
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType="eval_answer",
                            refUri=f"ref://eval_answer/{task.runNo}/{task.stepKey}",
                            content={"caseCode": case["case_code"], **out})],
    )


def agent_judge(task: TaskEnvelope) -> ResultEnvelope:
    case = _case_of(task.payload)
    out = judge_case(case, task.payload.get("raw", {}))
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType="eval_judge",
                            refUri=f"ref://eval_judge/{task.runNo}/{task.stepKey}",
                            content={"caseCode": case["case_code"], **out})],
    )