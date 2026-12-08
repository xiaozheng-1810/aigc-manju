"""noop Agent：纯人工门步骤（board.confirm 等）占位执行，无产物。"""
from __future__ import annotations

from ..envelope import ResultEnvelope, TaskEnvelope


def run(task: TaskEnvelope) -> ResultEnvelope:
    return ResultEnvelope(taskId=task.taskId, status="ok")