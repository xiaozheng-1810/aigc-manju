"""状态库只读访问（契约：Python 侧不写 SQLite，只读产物/项目/锚点）。"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent  # aigc-manju/
DB_PATH = Path(os.environ.get("HUANMU_DB", str(ROOT / "data" / "manju.db")))


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def latest_artifact(ref_uri: str) -> dict[str, Any] | None:
    with _conn() as c:
        row = c.execute(
            "SELECT content_json FROM artifact_version WHERE ref_uri=? ORDER BY version DESC LIMIT 1",
            (ref_uri,),
        ).fetchone()
    return json.loads(row["content_json"]) if row and row["content_json"] else None


def project(project_id: int) -> dict[str, Any] | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM project WHERE id=? AND is_deleted=0", (project_id,)).fetchone()
    return dict(row) if row else None


def anchors(project_id: int) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT anchor_code, anchor_type, spec_text, identity_lock, lock_enabled FROM asset_anchor WHERE project_id=? AND is_deleted=0",
            (project_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def judge_rules(scopes: list[str]) -> list[dict[str, Any]]:
    with _conn() as c:
        q = ",".join("?" for _ in scopes)
        rows = c.execute(
            f"SELECT id, rule_code, scope, severity, incident_ref, fix_hint FROM judge_rule WHERE scope IN ({q}) AND is_deleted=0 ORDER BY id",
            scopes,
        ).fetchall()
    return [dict(r) for r in rows]