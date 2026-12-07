"""入口：stdin 读一行任务信封 -> Pydantic 校验 -> 路由子图 -> stdout 写一行结果信封。
日志只走 stderr；stdout 除结果信封外不输出任何内容（契约要求）。
拒绝执行的情形：信封非法 / schemaVersion 不匹配 / idempotencyKey 缺失 / 未知 task_type。
"""
from __future__ import annotations

import json
import sys

from pydantic import ValidationError

from .agents import ROUTES
from .envelope import ErrorInfo, ResultEnvelope, TaskEnvelope


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def main() -> int:
    # Windows 下强制 UTF-8，防中文乱码（契约：信封 IO UTF-8 无 BOM）
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    line = sys.stdin.readline()
    if not line.strip():
        log("empty stdin")
        return 2
    try:
        raw = json.loads(line)
    except json.JSONDecodeError as e:
        log(f"invalid json: {e}")
        return 2

    task_id = raw.get("taskId", "t-unknown") if isinstance(raw, dict) else "t-unknown"
    try:
        task = TaskEnvelope.model_validate(raw)
    except ValidationError as e:
        log(f"envelope rejected: {e}")
        result = ResultEnvelope(
            taskId=task_id,
            status="failed",
            error=ErrorInfo(code="ENVELOPE_INVALID", message=str(e)[:500]),
        )
        sys.stdout.write(result.model_dump_json() + "\n")
        return 1

    handler = ROUTES.get(task.taskType)
    if handler is None:
        result = ResultEnvelope(
            taskId=task.taskId,
            status="failed",
            error=ErrorInfo(code="UNKNOWN_TASK_TYPE", message=task.taskType),
        )
        sys.stdout.write(result.model_dump_json() + "\n")
        return 1

    log(f"dispatch {task.taskId} type={task.taskType} rev={task.revisionNo}")
    try:
        result = handler(task)
    except Exception as e:  # noqa: BLE001 —— 任何异常都要回信封，不能让 Java 侧只看到退出码
        log(f"agent error: {e}")
        result = ResultEnvelope(
            taskId=task.taskId,
            status="failed",
            error=ErrorInfo(code="AGENT_ERROR", message=str(e)[:500]),
        )
    sys.stdout.write(result.model_dump_json() + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())