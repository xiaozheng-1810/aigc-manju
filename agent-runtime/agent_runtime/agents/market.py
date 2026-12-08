"""市场阶段 mock Agent：题材热度 / 爆款拆解 / 切入点（确定性）。"""
from __future__ import annotations

from ..envelope import Artifact, JudgeReport, ResultEnvelope, TaskEnvelope
from ..llm import chat_json


def run(task: TaskEnvelope) -> ResultEnvelope:
    topic = task.payload.get("topic", "修仙逆袭")
    if task.stepKey == "market.research":
        content = chat_json("market", "research", {
            "topic": topic,
            "pool": ["修仙逆袭", "宗门打脸", "废柴觉醒", "上古传承"],
            "sampleCount": 120,
            "note": "mock 调研：同题材近 30 天样本",
        }, task.runNo, task.stepKey)
        art_type = "market_research"
    else:
        content = chat_json("market", "report", {
            "topic": topic,
            "heat": 87,
            "competitors": [
                {"title": "《剑出青云》", "hook": "首镜 3 秒受辱冲突", "episodes": 80},
                {"title": "《废柴长老》", "hook": "身份反转后置", "episodes": 62},
                {"title": "《玄铁令》", "hook": "信物驱动剧情", "episodes": 45},
            ],
            "entryPoint": "受辱→觉醒→打脸 三节拍，信物（玄铁令）贯穿，反转位后 1/3",
            "recommendDurationSec": 24,
        }, task.runNo, task.stepKey)
        art_type = "market_report"
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType=art_type, refUri=f"ref://{art_type}/{task.runNo}/{task.stepKey}", content=content)],
        judgeReport=JudgeReport(total=0, failed=0, items=[]),
    )