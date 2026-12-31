"""幻暮 MCP server（二期 P3）：stdio JSON-RPC，纯标准库，无第三方依赖。

暴露 6 个 tool：run_create / run_gate / run_view / estimate / eval_run / produce。
produce = 外部 Agent 一次调用走完「项目→四阶段→人工门→成片」生产链（mock/real 随控制面 env）。
启动：python mcp-server/server.py（env: HUANMU_PLANE / HUANMU_API_KEY 可覆盖默认地址）。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

PLANE = os.environ.get("HUANMU_PLANE", "http://127.0.0.1:8080")
KEY = os.environ.get("HUANMU_API_KEY")
HEADERS = {"X-API-Key": KEY} if KEY else {}


def _post(base: str, path: str, obj: dict) -> dict:
    req = urllib.request.Request(
        base + path, data=json.dumps(obj).encode("utf-8"),
        headers={**HEADERS, "Content-Type": "application/json; charset=utf-8"}, method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode("utf-8"))


def _get(base: str, path: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(base + path, headers=HEADERS), timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def _gate(run_no: str, step_key: str) -> dict:
    return _post(PLANE, f"/api/runs/{run_no}/gates/{step_key}/decision", {"decision": "APPROVE"})


def run_create(args: dict) -> dict:
    return _post(PLANE, "/api/runs", {
        "projectId": args["projectId"], "stage": args["stage"],
        "budgetCredit": args.get("budgetCredit", 600)})["data"]


def run_gate(args: dict) -> dict:
    return _gate(args["runNo"], args["stepKey"])


def run_view(args: dict) -> dict:
    return _get(PLANE, f"/api/runs/{args['runNo']}")["data"]


def estimate(args: dict) -> dict:
    return _post(PLANE, "/api/studio/estimate", {
        "shotCount": args["shotCount"],
        "bestOf2Shots": args.get("bestOf2Shots", []),
        "dialogueCount": args.get("dialogueCount", 0),
        "durations": args.get("durations", [])})


def eval_run(args: dict) -> dict:
    return _post(PLANE, "/api/evals/runs", {
        "suiteCode": args.get("suiteCode", "manju-core"),
        "split": args.get("split", "ALL")})["data"]


def produce(args: dict) -> dict:
    target = float(args.get("targetSec", 24))
    proj = _post(PLANE, "/api/projects", {
        "name": args.get("name", "MCP 生产"), "topic": args["topic"],
        "genre": args.get("genre", "修仙"), "targetSec": target,
        "budgetCredit": args.get("budgetCredit", 600)})["data"]
    pid = proj["projectId"]
    m = run_create({"projectId": pid, "stage": "MARKET"})
    _gate(m["runNo"], "market.report")
    s = run_create({"projectId": pid, "stage": "STORY"})
    _gate(s["runNo"], "story.outline")
    _gate(s["runNo"], "story.script")
    cmp_ = _post(PLANE, "/api/storyboards/compile",
                 {"runNo": s["runNo"], "episodeNo": 1, "targetSec": target})["data"]
    b = run_create({"projectId": pid, "stage": "BOARD"})
    _gate(b["runNo"], "board.assets")
    _gate(b["runNo"], "board.confirm")
    md = run_create({"projectId": pid, "stage": "MEDIA"})
    _gate(md["runNo"], "media.sample")
    _gate(md["runNo"], "media.edit")
    _gate(md["runNo"], "media.final")
    view = run_view({"runNo": md["runNo"]})
    return {"projectId": pid, "storyboardId": cmp_["storyboardId"],
            "runNo": md["runNo"], "status": view["status"],
            "film": f"data/runs/{md['runNo']}/media/film.mp4"}


TOOLS = [
    {"name": "huanmu_run_create", "description": "创建四阶段运行（MARKET/STORY/BOARD/MEDIA）",
     "inputSchema": {"type": "object", "properties": {
         "projectId": {"type": "integer"}, "stage": {"type": "string"},
         "budgetCredit": {"type": "integer"}}, "required": ["projectId", "stage"]}},
    {"name": "huanmu_run_gate", "description": "人工门放行/打回",
     "inputSchema": {"type": "object", "properties": {
         "runNo": {"type": "string"}, "stepKey": {"type": "string"},
         "decision": {"type": "string", "enum": ["APPROVE", "REVISE"]}},
         "required": ["runNo", "stepKey"]}},
    {"name": "huanmu_run_view", "description": "运行视图（状态/步骤/花费）",
     "inputSchema": {"type": "object", "properties": {"runNo": {"type": "string"}}, "required": ["runNo"]}},
    {"name": "huanmu_estimate", "description": "媒体积分预估（按时长口径随供应商）",
     "inputSchema": {"type": "object", "properties": {
         "shotCount": {"type": "integer"}, "durations": {"type": "array", "items": {"type": "number"}},
         "dialogueCount": {"type": "integer"}, "bestOf2Shots": {"type": "array", "items": {"type": "integer"}}},
         "required": ["shotCount"]}},
    {"name": "huanmu_eval_run", "description": "评测套跑 + 回归门 verdict",
     "inputSchema": {"type": "object", "properties": {
         "suiteCode": {"type": "string"}, "split": {"type": "string"}}}},
    {"name": "huanmu_produce", "description": "一次调用走完项目→四阶段→人工门→成片",
     "inputSchema": {"type": "object", "properties": {
         "topic": {"type": "string"}, "targetSec": {"type": "number"},
         "name": {"type": "string"}, "genre": {"type": "string"},
         "budgetCredit": {"type": "integer"}}, "required": ["topic"]}},
]
HANDLERS = {"huanmu_run_create": run_create, "huanmu_run_gate": run_gate,
            "huanmu_run_view": run_view, "huanmu_estimate": estimate,
            "huanmu_eval_run": eval_run, "huanmu_produce": produce}


def _reply(mid, result: dict) -> None:
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": result}, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        mid, method = msg.get("id"), msg.get("method", "")
        if method == "initialize":
            _reply(mid, {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                         "serverInfo": {"name": "huanmu-mcp", "version": "0.1.0"}})
        elif method == "notifications/initialized":
            continue
        elif method == "ping":
            _reply(mid, {})
        elif method == "tools/list":
            _reply(mid, {"tools": TOOLS})
        elif method == "tools/call":
            name = msg["params"]["name"]
            args = msg["params"].get("arguments", {})
            try:
                out = HANDLERS[name](args)
                _reply(mid, {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]})
            except Exception as e:  # noqa: BLE001 - MCP 错误以 isError 回传
                _reply(mid, {"content": [{"type": "text", "text": str(e)}], "isError": True})
        elif mid is not None:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid,
                                         "error": {"code": -32601, "message": method}}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()