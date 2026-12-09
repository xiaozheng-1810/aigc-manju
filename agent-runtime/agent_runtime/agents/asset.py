"""资产 Agent（R2 最小版 + P4-B3 判据接线）：登记清单产物 + 资产族机械判据（fail-closed）。"""
from __future__ import annotations

from .. import db, judge
from ..envelope import Artifact, ResultEnvelope, TaskEnvelope


def run(task: TaskEnvelope) -> ResultEnvelope:
    project_id = int(task.payload.get("projectId", 1001))
    anchors = db.anchors(project_id)
    if not anchors:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "NO_ANCHORS", "message": f"project {project_id} 无登记锚点"})
    report = judge.judge_assets(project_id)
    blocking = judge.blocking_failed(report)
    if blocking:
        return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                              error={"code": "ASSET_JUDGE_RED",
                                     "message": "; ".join(f"{i.rule}:{i.detail}" for i in blocking[:5])},
                              judgeReport=report)
    content = {
        "projectId": project_id,
        "anchors": anchors,
        "note": "R2 最小版：锚点登记清单；三视图参考图与视觉度量 R4 落地",
    }
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType="asset_manifest", refUri=f"ref://asset_manifest/{task.runNo}/{task.stepKey}", content=content)],
        judgeReport=report,
    )