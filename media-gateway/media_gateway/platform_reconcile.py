"""P12 真实计费对账：本地账本（tasks.json）↔ 即梦平台账本（dreamina-canvas 只读查询）。

平台侧只用只读命令：
- `resource get <resourceId> --project-id <proj>` → 平台单资源实扣快照 creditsAmount；
- `account --format json`（由调用方/脚本直接查）→ 账户可用积分余额。

口径（与 HANDOFF §7 一致）：creditsAmount 是实扣快照，不是净花费之外的预扣；
本地账本 actualCredit 由 workers 以 jimengCredits 回填；对账按 resourceId 逐条比对。

本模块无网络副作用：供给网关端点与脚本调用；CLI 可用 env HUANMU_JIMENG_CLI 覆盖。
"""
from __future__ import annotations

import os
from pathlib import Path

from . import jimeng
from .common import ledger, run_dir


def platform_credits_for(resource_id: str, project_id: str | None = None) -> int | None:
    """只读查平台单资源实扣（creditsAmount）；查不到/CLI 不可用返回 None（不假通过）。"""
    try:
        proj = project_id or jimeng.canvas_id()
        out = jimeng._cli(["resource", "get", resource_id, "--project-id", proj])
    except Exception:  # noqa: BLE001 - 查询失败/CLI 缺失按无数据，交由调用方判定
        return None
    c = out.get("creditsAmount")
    if c is None:
        res = out.get("resource") or out
        c = res.get("creditsAmount") if isinstance(res, dict) else None
    return int(c) if isinstance(c, (int, float)) else None


def reconcile_platform(run_no: str, *, fetch=platform_credits_for) -> dict:
    """本地账本逐任务对平台账本。返回 {runNo, rows[], mismatches, totalLocal, totalPlatform, ok}。

    fetch(resourceId, projectId) 由调用方注入（测试用 fake，生产用 dreamina-canvas 只读）。
    没有 jimengResourceId 的任务（mock/EDIT）跳过并记 skipped；平台查不到 → platform=None, mismatch=True（不假通过）。
    """
    d = run_dir(run_no)
    book = ledger(d)
    rows, mismatches = [], []
    total_local = 0
    total_platform = 0
    for key, rec in book.items():
        rid = rec.get("jimengResourceId")
        if not rid:
            rows.append({"key": key, "channel": rec.get("channel"), "localActual": rec.get("actualCredit"),
                         "platform": None, "mismatch": False, "skipped": True})
            continue
        local_actual = rec.get("actualCredit")
        plat = fetch(rid, rec.get("jimengProjectId"))
        mismatch = plat is None or local_actual != plat
        if isinstance(local_actual, (int, float)):
            total_local += int(local_actual)
        if isinstance(plat, (int, float)):
            total_platform += int(plat)
        row = {"key": key, "channel": rec.get("channel"), "resourceId": rid,
               "localActual": local_actual, "platform": plat, "mismatch": mismatch}
        rows.append(row)
        if mismatch:
            mismatches.append(key)
    return {"runNo": run_no, "rows": rows, "mismatches": mismatches,
            "totalLocal": total_local, "totalPlatform": total_platform,
            "diff": total_platform - total_local, "ok": not mismatches}


def account_balance() -> int | None:
    """账户可用积分余额（只读）；失败返回 None。"""
    try:
        data = jimeng._cli(["account"])
        for k in ("availableCredits", "balance", "credits"):
            if isinstance(data, dict) and data.get(k) is not None:
                return int(data[k])
    except Exception:  # noqa: BLE001
        return None
    return None
