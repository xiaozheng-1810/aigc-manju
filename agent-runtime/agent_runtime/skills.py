"""R6-5/6/7 知识注入：skills/L1 规则块 Pydantic 元数据校验 + 装配器。

装配口径：task_type 绑定（必带/候选）→ 优先级升序 → 字符预算裁剪（先裁候选低优先级，
再裁必带低优先级，但置首块永不裁）→ 关键规则置首尾（首块全文置首，其自检问句复置尾）。
md 每次装配现读（改一个 md 下次任务即生效）；指纹 = 装配后 system 全文 sha256（canonical 口径）。
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from . import db
from .envelope import AssemblyManifest, Artifact, ResultEnvelope, TaskEnvelope, sha256_fp

ROOT = Path(__file__).resolve().parents[2]
L1_DIR = ROOT / "skills" / "L1"

# taskType 前缀 -> 绑定键
FAMILY = {"storyboard": "storyboard", "story": "script", "script": "script", "asset": "asset"}


class SkillMeta(BaseModel):
    """YAML front-matter 完整性校验（R6-5）：来源/许可/适用边界/失效条件缺一不可（invalid_when 可空但键必须在）。"""

    block_code: str = Field(min_length=1)
    level: str = Field(pattern=r"^L[12]$")
    domain: str = Field(min_length=1)
    priority: int = Field(ge=1, le=999)
    source: str = Field(min_length=1)
    license: str = Field(min_length=1)
    applies_to: str = Field(min_length=1)
    invalid_when: str = ""

    @field_validator("source", "license", "applies_to")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("元数据字段不可空白")
        return v


def parse_front_matter(text: str) -> dict[str, Any]:
    if not text.startswith("---"):
        raise ValueError("缺少 YAML front-matter")
    end = text.find("\n---", 3)
    if end < 0:
        raise ValueError("front-matter 未闭合")
    meta: dict[str, Any] = {}
    for line in text[3:end].strip().splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip()
    if "priority" in meta:
        meta["priority"] = int(meta["priority"])
    return meta


def load_blocks(root: Path | None = None) -> list[dict[str, Any]]:
    """现读 md（热生效）；元数据不过 Pydantic 即抛（fail-closed，不装残缺规则）。"""
    out = []
    for f in sorted((root or L1_DIR).glob("*.md")):
        text = f.read_text(encoding="utf-8")
        meta = SkillMeta.model_validate(parse_front_matter(text))
        body = text[text.find("\n---", 3) + 4:].strip()
        out.append({"meta": meta, "body": body, "text": text,
                    "fp": hashlib.sha256(text.encode("utf-8")).hexdigest(), "path": f})
    return out


def family_of(task_type: str) -> str | None:
    return FAMILY.get(task_type.split(".")[0])


def assemble(task_type: str, budget_chars: int | None = None, root: Path | None = None) -> dict[str, Any]:
    fam = family_of(task_type) or task_type
    bindings = db.bindings(fam)
    if not bindings:
        raise ValueError(f"task_type 无绑定: {fam}")
    blocks = {b["meta"].block_code: b for b in load_blocks(root)}
    budget = budget_chars if budget_chars is not None else min(b["budget_chars"] for b in bindings)

    picked: list[dict[str, Any]] = []
    for b in sorted(bindings, key=lambda x: (blocks[x["block_code"]]["meta"].priority, x["block_code"])):
        blk = blocks.get(b["block_code"])
        if blk is None:
            raise ValueError(f"绑定指向缺失规则块: {b['block_code']}")
        picked.append({"code": b["block_code"], "required": bool(b["required"]),
                       "priority": blk["meta"].priority, "body": blk["body"]})

    head = next((p for p in picked if p["required"]), picked[0])

    def total(ps: list[dict[str, Any]]) -> int:
        return len("\n\n".join(p["body"] for p in ps)) + len(_tail_line(head)) + 2

    trimmed: list[str] = []
    # 裁剪：候选从低优先级（priority 大）先裁，再裁必带低优先级；置首块永不裁
    for required in (False, True):
        pool = sorted([p for p in picked if p["required"] == required and p is not head],
                      key=lambda p: -p["priority"])
        for p in pool:
            if total(picked) <= budget:
                break
            picked.remove(p)
            trimmed.append(p["code"])
    if total(picked) > budget:
        raise ValueError(f"必带规则超预算且置首块不可裁: budget={budget}")

    order = [head] + [p for p in picked if p is not head]
    system = "\n\n".join(p["body"] for p in order) + "\n\n" + _tail_line(head)
    return {"system": system, "included": [p["code"] for p in order], "trimmed": trimmed,
            "totalChars": len(system), "promptFp": sha256_fp(system),
            "head": head["code"], "budgetChars": budget}


def _tail_line(head: dict[str, Any]) -> str:
    for line in head["body"].splitlines():
        if line.startswith("自检问题"):
            return line
    return head["body"].splitlines()[-1]


def manifest_of(asm: dict[str, Any]) -> AssemblyManifest:
    return AssemblyManifest(included=asm["included"], trimmed=asm["trimmed"],
                            totalChars=asm["totalChars"], promptFp=asm["promptFp"])


def agent_assemble(task: TaskEnvelope) -> ResultEnvelope:
    """taskType=skills.assemble：payload{taskType, budgetChars?, preview?}；预览不落 assembly_log（Java 侧按 preview 跳过）。"""
    p = task.payload
    asm = assemble(p.get("taskType", "storyboard"), p.get("budgetChars"))
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType="skill_assembly",
                            refUri=f"ref://skill_assembly/{task.runNo}/{task.stepKey}", content=asm)],
        assemblyManifest=manifest_of(asm),
    )