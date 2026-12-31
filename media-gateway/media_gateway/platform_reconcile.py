"""P12 真实计费对账：本地账本（tasks.json）↔ 即梦平台账本（dreamina-canvas 只读查询）。

平台侧只用只读命令：
- `resource get <resourceId> --project-id <proj>` → 平台单资源实扣快照 creditsAmount；
- `auth account --format json`（由调用方/脚本直接查）→ 账户可用积分余额。

口径：资源快照与任务金额逐笔比较，不能据此推算全账户净支出。
本地账本 actualCredit 由 workers 以 jimengCredits 回填；对账按 resourceId 逐条比对。

本模块仅执行只读查询：供给网关端点与脚本调用；CLI 可用 env HUANMU_JIMENG_CLI 覆盖。
"""
from __future__ import annotations

import os

from . import jimeng
from .common import ledger, run_dir


def platform_credits_for(resource_id: str, project_id: str | None = None) -> int | None:
    """只读查平台单资源实扣（creditsAmount）；查不到/CLI 不可用返回 None（不假通过）。"""
    try:
        proj = project_id or os.getenv("HUANMU_JIMENG_CANVAS")
        if not proj:
            current = jimeng._cli(["canvas", "current"]).get("currentCanvas") or {}
            proj = current["canvas"]["projectId"]
        out = jimeng._cli(["resource", "get", resource_id, "--project-id", proj])
    except Exception:  # noqa: BLE001 - 查询失败/CLI 缺失按无数据，交由调用方判定
        return None
    c = out.get("creditsAmount")
    if c is None:
        res = out.get("resource") or out
        c = res.get("creditsAmount") if isinstance(res, dict) else None
    return c if type(c) is int and c >= 0 else None


def reconcile_platform(run_no: str, *, fetch=platform_credits_for) -> dict:
    """仅可逐笔证明的非空真实账本可通过验收。"""
    book = ledger(run_dir(run_no))
    rows, mismatches, missing = [], [], []
    seen = set()
    total_local = total_platform = expected = verified = 0
    for key, rec in book.items():
        rid = rec.get("jimengResourceId")
        local = rec.get("actualCredit")
        row = dict(key=key, channel=rec.get("channel"), resourceId=rid, localActual=local,
                   platform=None, mismatch=False)
        rows.append(row)
        if not rid and (rec.get("channel") == "EDIT" or
                        (rec.get("provider") or "").startswith("mock-")):
            row["skipped"] = True
            continue
        expected += 1
        if type(local) is int and local >= 0:
            total_local += local
        if not rid:
            reason = "missing-resource"
        elif rid in seen:
            reason = "duplicate-resource"
        else:
            seen.add(rid)
            try:
                amount = fetch(rid, rec.get("jimengProjectId"))
            except (TimeoutError, OSError):
                amount = None
            row["platform"] = amount
            if type(amount) is not int or amount < 0:
                reason = "missing-platform"
            else:
                total_platform += amount
                if rec.get("status") != "SUCCEEDED" or type(local) is not int or local < 0:
                    reason = "incomplete-local"
                elif local != amount:
                    reason = "amount-mismatch"
                else:
                    verified += 1
                    continue
        row.update(reason=reason, mismatch=True)
        mismatches.append(key)
        if reason != "amount-mismatch":
            missing.append(key)
    return dict(runNo=run_no, rows=rows, mismatches=mismatches, missing=missing,
                expected=expected, verified=verified, applicable=expected > 0,
                totalLocal=total_local, totalPlatform=total_platform,
                diff=total_platform - total_local, ok=expected > 0 and expected == verified)


def account_balance() -> int | None:
    """账户可用积分余额（只读）；失败返回 None。"""
    try:
        data = jimeng._cli(["auth", "account"])
        for k in ("availableCredits", "balance", "credits"):
            if isinstance(data, dict) and data.get(k) is not None:
                return int(data[k])
    except Exception:  # noqa: BLE001
        return None
    return None
