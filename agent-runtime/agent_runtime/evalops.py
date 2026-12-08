"""R6-1/2 评测：机判优先，NA 走 LLM-as-judge（mock 确定性，DeepSeek-R1 配置位预留）。

用例四族：judge（判据引擎 POS/NEG）/ solver（求解器性质）/ assemble（装配器预算与置首尾）/
tone（机判不了 → NA → mock judge）。原始回答一律留档 raw（Java 落 eval_result.raw_output）。
fixture 为确定性函数（同种子同输出），不写库（单写者=控制面）。
"""

from __future__ import annotations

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
            "genUnit": 1 if n == 3 or i < 3 else 2,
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
    else:
        raise ValueError(f"未知坏例: {kind}")
    return sb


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
    raise ValueError(f"未知评测族: {target}")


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