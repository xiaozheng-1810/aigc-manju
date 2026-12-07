"""echo Agent：R1 信封往返验证用。返回确定性产物，同输入同输出。"""
from __future__ import annotations

from ..envelope import Artifact, JudgeReport, ResultEnvelope, TaskEnvelope


def run(task: TaskEnvelope) -> ResultEnvelope:
    content = {
        "echo": task.payload,
        "taskType": task.taskType,
        "stepKey": task.stepKey,
        "revisionNo": task.revisionNo,
        "note": "echo 确定性产物",
    }
    return ResultEnvelope(
        taskId=task.taskId,
        status="ok",
        artifacts=[
            Artifact(
                artifactType="echo",
                refUri=f"ref://echo/{task.runNo}/{task.stepKey}",
                content=content,
            )
        ],
        judgeReport=JudgeReport(total=0, failed=0, items=[]),
    )