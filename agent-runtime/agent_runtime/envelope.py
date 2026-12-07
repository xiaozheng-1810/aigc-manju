"""任务/结果信封 Pydantic 模型 —— 与 contracts/*.schema.json 同一口径（schemaVersion 1.0）。
入口先校验，idempotencyKey 缺失直接拒绝执行。"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SHA256_RE = r"^[0-9a-f]{64}$"
REF_RE = r"^ref://[a-z0-9_-]+/[^/]+/[^/]+$"


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    creditLimit: int = Field(ge=0, default=0)
    creditLeft: int = Field(ge=0, default=0)


class TaskEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schemaVersion: Literal["1.0"]
    taskId: str = Field(min_length=1, max_length=64)
    idempotencyKey: str = Field(pattern=SHA256_RE)
    taskType: str = Field(min_length=1, max_length=64)
    runNo: str = Field(min_length=1, max_length=64)
    stepKey: str = Field(min_length=1, max_length=64)
    revisionNo: int = Field(ge=0, le=2)
    upstreamRefs: list[str] = Field(default_factory=list)
    budget: Budget = Field(default_factory=Budget)
    payload: dict[str, Any] = Field(default_factory=dict)


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    artifactType: str = Field(max_length=32)
    refUri: str = Field(pattern=REF_RE)
    content: Any


class JudgeItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule: str
    shotNo: int | None = None
    passed: bool
    detail: str = ""
    fix: str = ""


class JudgeReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total: int = Field(ge=0, default=0)
    failed: int = Field(ge=0, default=0)
    items: list[JudgeItem] = Field(default_factory=list)


class AssemblyManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    included: list[str] = Field(default_factory=list)
    trimmed: list[str] = Field(default_factory=list)
    totalChars: int = Field(ge=0, default=0)
    promptFp: str = Field(pattern=SHA256_RE)


class ErrorInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    message: str


class ResultEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schemaVersion: Literal["1.0"] = "1.0"
    taskId: str = Field(min_length=1, max_length=64)
    status: Literal["ok", "insufficient_evidence", "failed"]
    artifacts: list[Artifact] = Field(default_factory=list)
    judgeReport: JudgeReport | None = None
    assemblyManifest: AssemblyManifest | None = None
    error: ErrorInfo | None = None


def canonical_json(obj: Any) -> str:
    """跨语言指纹口径：键排序 + 紧凑分隔符 + 非 ASCII 原样 UTF-8。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_fp(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()