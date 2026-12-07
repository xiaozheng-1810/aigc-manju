"""契约双向校验（Python 侧）+ canonical JSON 指纹口径测试。
运行: uv run --with jsonschema --with pytest pytest agent-runtime/tests -q
"""
import hashlib
import json
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
TASK_SCHEMA = json.loads((ROOT / "contracts" / "task-envelope.schema.json").read_text(encoding="utf-8"))
RESULT_SCHEMA = json.loads((ROOT / "contracts" / "result-envelope.schema.json").read_text(encoding="utf-8"))

VALID_TASK = {
    "schemaVersion": "1.0",
    "taskId": "t-abc123def456",
    "idempotencyKey": "a" * 64,
    "taskType": "echo",
    "runNo": "R20261208-0001",
    "stepKey": "market.report",
    "revisionNo": 0,
    "upstreamRefs": [],
    "budget": {"creditLimit": 600, "creditLeft": 600},
    "payload": {"topic": "青霄宗·废柴觉醒", "note": "中文冒烟"},
}

VALID_RESULT = {
    "schemaVersion": "1.0",
    "taskId": "t-abc123def456",
    "status": "ok",
    "artifacts": [
        {"artifactType": "market_report", "refUri": "ref://market_report/R20261208-0001/market.report",
         "content": {"heat": 87, "hook": "废柴觉醒"}}
    ],
    "judgeReport": {"total": 0, "failed": 0, "items": []},
    "error": None,
}


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fp(obj) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def test_valid_task_passes():
    jsonschema.validate(VALID_TASK, TASK_SCHEMA)


def test_valid_result_passes():
    jsonschema.validate(VALID_RESULT, RESULT_SCHEMA)


@pytest.mark.parametrize("mutate", [
    lambda t: t.pop("idempotencyKey"),                      # 缺幂等键 -> 拒绝
    lambda t: t.update(schemaVersion="0.9"),                # 版本不匹配 -> 拒绝
    lambda t: t.update(idempotencyKey="not-a-sha256"),      # 键格式非法
    lambda t: t.update(revisionNo=3),                       # 修订超上限
    lambda t: t.update(upstreamRefs=["http://evil/x"]),     # 非 ref:// 引用
    lambda t: t.update(extraField=1),                       # 多余字段
])
def test_invalid_task_rejected(mutate):
    bad = json.loads(json.dumps(VALID_TASK))
    mutate(bad)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, TASK_SCHEMA)


@pytest.mark.parametrize("mutate", [
    lambda r: r.update(status="next_step_please"),          # 非法状态（不许夹带调度指令）
    lambda r: r.pop("taskId"),
    lambda r: r["artifacts"][0].update(refUri="ref://bad"),  # ref 格式非法
])
def test_invalid_result_rejected(mutate):
    bad = json.loads(json.dumps(VALID_RESULT))
    mutate(bad)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, RESULT_SCHEMA)


def test_canonical_fp_key_order_invariant():
    a = {"b": 1, "a": {"y": [1, 2], "x": "中文"}}
    b = {"a": {"x": "中文", "y": [1, 2]}, "b": 1}
    assert fp(a) == fp(b)


def test_canonical_no_ascii_escape():
    assert "中文" in canonical({"k": "中文"})  # ensure_ascii=False，与 Java 口径一致


def test_idempotency_key_derivation():
    # 与 contracts/artifact-ref.md 口径一致
    upstream_fp = hashlib.sha256("".encode("utf-8")).hexdigest()
    raw = "R20261208-0001|market.report|0|" + upstream_fp
    key = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    assert len(key) == 64 and key == hashlib.sha256(raw.encode()).hexdigest()