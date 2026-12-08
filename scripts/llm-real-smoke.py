"""R8 真实模型冒烟：DeepSeek-V4.1-Flash 文本生成 + 思考模式 judge。
用法：python scripts/llm-real-smoke.py（需本机 DEEPSEEK_API_KEY；消耗少量 tokens）。
只读验证形状与留档字段，不写库、不碰 mock 回归基线。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent-runtime"))
os.environ["HUANMU_LLM"] = "real"
os.environ["HUANMU_EVAL_JUDGE"] = "deepseek"   # 模块级常量，import 前设

from agent_runtime import evalops, llm  # noqa: E402

TPL = {"shots": [{"shotNo": 1, "durationSec": 4.0, "sceneLabel": "@SCN_山门",
                 "charsLabel": "@CHR_沈青梧", "dialogue": "沈青梧：玄铁令在此，谁敢拦我？"}]}

out = llm.chat_json("storyboard.generate", "smoke-r8", TPL)
assert isinstance(out, dict) and out, f"生成形状不对: {out}"
print(f"LLM REAL PASS  keys={list(out)[:6]}")

case = {"case_code": "SMOKE-TONE-POS", "polarity": "POS",
        "input": {"line": "玄铁令在此。谁敢拦我，先问过手中断剑！", "speaker": "@CHR_沈青梧"},
        "expect": {"passed": True}}
j = evalops.judge_case(case, case["input"])
assert 0.0 <= j["score"] <= 1.0 and j["rawJudge"], j
assert j["passed"] is True, f"POS 台词判定不一致: {j}"
print(f"JUDGE REAL PASS  score={j['score']} passed={j['passed']} model={j['model']}")
print("RESULT: ALL PASS")