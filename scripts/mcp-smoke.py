"""P3 验收：外部 Agent 经 MCP stdio 完成一次生产 + estimate + eval（需 :8080 + :8001 mock）。
用法：python scripts/mcp-smoke.py"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fail = 0


def check(name, cond):
    global fail
    print(("PASS  " if cond else "FAIL  ") + name)
    if not cond:
        fail += 1


proc = subprocess.Popen([sys.executable, str(ROOT / "mcp-server" / "server.py")],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
_id = 0


def rpc(method, params=None):
    global _id
    _id += 1
    msg = {"jsonrpc": "2.0", "id": _id, "method": method}
    if params is not None:
        msg["params"] = params
    proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())


def call(name, args):
    r = rpc("tools/call", {"name": name, "arguments": args})
    check(f"{name} 非 isError", not r["result"].get("isError"))
    return json.loads(r["result"]["content"][0]["text"])


init = rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                          "clientInfo": {"name": "smoke", "version": "0"}})
check("initialize 握手", init["result"]["serverInfo"]["name"] == "huanmu-mcp")
proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
proc.stdin.flush()
tools = rpc("tools/list")["result"]["tools"]
check("6 个 tool 暴露", len(tools) == 6)

prod = call("huanmu_produce", {"topic": "外门弟子沈青梧受辱后觉醒上古剑脉，宗门大比夺回玄铁令",
                               "targetSec": 24, "name": "MCP 冒烟生产"})
check("MCP 一次生产 SUCCEEDED", prod["status"] == "SUCCEEDED")
check("成片落盘", (ROOT / prod["film"]).exists())

est = call("huanmu_estimate", {"shotCount": 2, "durations": [5, 5]})
check("mock estimate 62（2图12+2镜19）", est["estCredit"] == 62)

ev = call("huanmu_eval_run", {"suiteCode": "manju-core", "split": "ALL"})
check("eval verdict PASS", ev["verdict"] == "PASS")

proc.stdin.close()
proc.wait(timeout=10)
print(f"RESULT: {'ALL PASS' if fail == 0 else str(fail) + ' FAIL'}")
sys.exit(0 if fail == 0 else 1)