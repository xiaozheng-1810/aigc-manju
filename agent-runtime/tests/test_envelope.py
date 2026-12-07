"""信封模型与 JSON Schema 的一致性 + 中文往返测试。"""
import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest
from pydantic import ValidationError

from agent_runtime.envelope import ResultEnvelope, TaskEnvelope, canonical_json, sha256_fp

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA = json.loads((ROOT / "contracts" / "task-envelope.schema.json").read_text(encoding="utf-8"))

TASK = {
    "schemaVersion": "1.0",
    "taskId": "t-abc123def456",
    "idempotencyKey": "b" * 64,
    "taskType": "echo",
    "runNo": "R20261208-0001",
    "stepKey": "market.report",
    "revisionNo": 0,
    "upstreamRefs": [],
    "budget": {"creditLimit": 600, "creditLeft": 600},
    "payload": {"topic": "青霄宗·废柴觉醒", "hero": "沈青梧"},
}


def test_pydantic_accepts_schema_valid():
    t = TaskEnvelope.model_validate(TASK)
    assert t.payload["hero"] == "沈青梧"


def test_pydantic_rejects_missing_idempotency_key():
    bad = dict(TASK)
    bad.pop("idempotencyKey")
    with pytest.raises(ValidationError):
        TaskEnvelope.model_validate(bad)


def test_pydantic_rejects_wrong_version():
    bad = dict(TASK, schemaVersion="2.0")
    with pytest.raises(ValidationError):
        TaskEnvelope.model_validate(bad)


def test_pydantic_output_passes_jsonschema():
    t = TaskEnvelope.model_validate(TASK)
    jsonschema.validate(json.loads(t.model_dump_json()), SCHEMA)


def test_subprocess_roundtrip_chinese():
    """真实子进程往返：stdin 任务信封 -> stdout 结果信封，中文无乱码。"""
    proc = subprocess.run(
        [sys.executable, "-m", "agent_runtime.main"],
        input=canonical_json(TASK) + "\n",
        capture_output=True, text=True, encoding="utf-8",
        cwd=Path(__file__).resolve().parent.parent, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    result = ResultEnvelope.model_validate_json(proc.stdout.strip())
    assert result.status == "ok"
    assert result.artifacts[0].content["echo"]["hero"] == "沈青梧"
    assert result.artifacts[0].refUri == "ref://echo/R20261208-0001/market.report"


def test_subprocess_rejects_bad_envelope():
    proc = subprocess.run(
        [sys.executable, "-m", "agent_runtime.main"],
        input='{"schemaVersion":"0.9","taskId":"t-x"}\n',
        capture_output=True, text=True, encoding="utf-8",
        cwd=Path(__file__).resolve().parent.parent, timeout=60,
    )
    assert proc.returncode == 1
    result = ResultEnvelope.model_validate_json(proc.stdout.strip())
    assert result.status == "failed" and result.error.code == "ENVELOPE_INVALID"


def test_fp_stability():
    assert sha256_fp({"a": 1, "b": 2}) == sha256_fp({"b": 2, "a": 1})
    assert canonical_json({"k": "中文"}) == '{"k":"中文"}'


def test_full_result_dump_passes_jsonschema():
    """Pydantic 全量 dump（含 null 可选字段）必须过 JSON Schema —— 防两侧契约漂移。"""
    schema = json.loads((ROOT / "contracts" / "result-envelope.schema.json").read_text(encoding="utf-8"))
    r = ResultEnvelope(taskId="t-abc123def456", status="ok")
    jsonschema.validate(json.loads(r.model_dump_json()), schema)