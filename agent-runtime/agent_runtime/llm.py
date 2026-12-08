"""LLM 客户端：mock 默认（确定性模板 + 固定种子），真实 OpenAI 兼容接口预留。
切换：HUANMU_LLM=real + OPENAI_BASE_URL + OPENAI_API_KEY（R2 不启用；key 不入日志）。
mock 不是"假通过"：产物仍要过机械判据，判据 fail-closed。
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any

SEED = 20261208


def mode() -> str:
    return os.environ.get("HUANMU_LLM", "mock")


def seed_of(*parts: str) -> int:
    h = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    return SEED + int(h[:8], 16)


def chat_json(task_type: str, prompt_key: str, template: dict[str, Any], *seed_parts: str) -> dict[str, Any]:
    """mock：直接返回确定性模板（同输入同输出）。
    real 预留：POST {base}/chat/completions，response_format=json_object，解析失败算一次失败。"""
    if mode() == "real":
        raise NotImplementedError("真实模型接入在后续轮次启用（配置位已预留）")
    return json.loads(json.dumps(template, ensure_ascii=False))  # deep copy，防调用方改模板