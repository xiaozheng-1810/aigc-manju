"""LLM 客户端：mock 默认（确定性模板 + 固定种子）；real = DeepSeek-V4.1-Flash（OpenAI 兼容）。

切换：HUANMU_LLM=real。key 取 DEEPSEEK_API_KEY（回退 OPENAI_API_KEY）；
base 取 OPENAI_BASE_URL / DEEPSEEK_BASE_URL，默认 https://api.deepseek.com；
model 取 HUANMU_LLM_MODEL，默认 deepseek-flash（V4.1-Flash 官方 ID，支持 Json Output）。
生成走非思考模式（temperature=0 生效）；judge 走思考模式（chat_raw(thinking=True)）。
解析失败算一次失败、重试一次仍败即抛；mock 不是"假通过"：产物仍要过机械判据，判据 fail-closed。
NFR-2：key 不入日志、不入异常消息。
"""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Any

SEED = 20261208


def mode() -> str:
    return os.environ.get("HUANMU_LLM", "mock")


def seed_of(*parts: str) -> int:
    import hashlib
    h = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    return SEED + int(h[:8], 16)


def _key() -> str:
    return os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""


def _base() -> str:
    return (os.environ.get("OPENAI_BASE_URL") or os.environ.get("DEEPSEEK_BASE_URL")
            or "https://api.deepseek.com").rstrip("/")


def _model() -> str:
    return os.environ.get("HUANMU_LLM_MODEL", "deepseek-flash")


def chat_raw(system: str, user: str, *, thinking: bool = False, timeout: int = 120) -> dict[str, Any]:
    """OpenAI 兼容 /chat/completions，json_object 强制。返回 content/reasoning/usage。"""
    key = _key()
    if not key:
        raise RuntimeError("real 模式缺 DEEPSEEK_API_KEY（或 OPENAI_API_KEY），拒绝调用")
    body: dict[str, Any] = {
        "model": _model(),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
        "thinking": {"type": "enabled" if thinking else "disabled"},
    }
    if not thinking:
        body["temperature"] = 0   # 思考模式下 temperature 不生效，非思考才设
    req = urllib.request.Request(
        _base() + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.loads(r.read().decode("utf-8"))
    msg = resp["choices"][0]["message"]
    return {"content": msg.get("content") or "",
            "reasoning": msg.get("reasoning_content") or "",
            "usage": resp.get("usage") or {}}


def chat_json(task_type: str, prompt_key: str, template: dict[str, Any], *seed_parts: str) -> dict[str, Any]:
    """mock：直接返回确定性模板（同输入同输出）。
    real：结构引导生成（模板作 schema 示例），解析失败重试一次仍败即抛。"""
    if mode() == "real":
        system = "你是幻暮漫剧平台的内容子图生成器。只输出一个 JSON 对象，不要任何解释或 markdown 围栏。"
        user = (f"task_type={task_type} prompt_key={prompt_key}\n"
                "按下面 JSON 结构生成正式内容：字段名、类型与约束必须一致，示例值仅作结构参考，"
                "硬约束：dialogue.line 每句≤22字（含标点），不得超；"
                "scenes 的 sceneNo 从 1 连续；每场 beat 为单一节拍词；startState 与 endState 不得相同；"
                "dialogue.speaker 必须在该场 chars 列表内；propHolder 值仅 @CHR_ 锚点或\"地面\"；"
                "内容须符合修仙漫剧语境与字段语义：\n" + json.dumps(template, ensure_ascii=False))
        last: Exception | None = None
        for _ in range(2):
            out = chat_raw(system, user, thinking=False)
            try:
                return json.loads(out["content"])
            except json.JSONDecodeError as e:
                last = e
        raise ValueError(f"真实模型 JSON 解析两次失败: {last}")
    return json.loads(json.dumps(template, ensure_ascii=False))  # deep copy，防调用方改模板