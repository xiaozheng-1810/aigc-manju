"""资产 mock Agent（R2 最小版）：登记清单产物。三视图参考图 / 身份锁度量 R4 落地。"""
from __future__ import annotations

from .. import db
from ..envelope import Artifact, JudgeReport, ResultEnvelope, TaskEnvelope


def run(task: TaskEnvelope) -> ResultEnvelope:
    project_id = int(task.payload.get("projectId", 1001))
    anchors = db.anchors(project_id)
    if not anchors:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "NO_ANCHORS", "message": f"project {project_id} 无登记锚点"})
    content = {
        "projectId": project_id,
        "anchors": anchors,
        "note": "R2 最小版：锚点登记清单；三视图参考图与视觉度量 R4 落地",
    }
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType="asset_manifest", refUri=f"ref://asset_manifest/{task.runNo}/{task.stepKey}", content=content)],
        judgeReport=JudgeReport(total=0, failed=0, items=[]),
    )