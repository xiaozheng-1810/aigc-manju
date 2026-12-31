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
    c = sqlite3.connect(f"{DB_PATH.resolve().as_uri()}?mode=ro", uri=True)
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


def asset_snapshot(project_id: int) -> dict[str, Any]:
    """P4-B3：资产判据输入快照（锚点含 id / 参考图 / 身份度量行）。"""
    with _conn() as c:
        anchors = [dict(r) for r in c.execute(
            "SELECT id, anchor_code, anchor_type, spec_text, identity_lock, lock_enabled "
            "FROM asset_anchor WHERE project_id=? AND is_deleted=0", (project_id,)).fetchall()]
        refs = [dict(r) for r in c.execute(
            "SELECT ri.id, ri.anchor_id, ri.view, ri.image_ref FROM asset_ref_image ri "
            "JOIN asset_anchor a ON a.id=ri.anchor_id WHERE a.project_id=? AND ri.is_deleted=0",
            (project_id,)).fetchall()]
        identity = [dict(r) for r in c.execute(
            "SELECT ic.shot_id, ic.anchor_id, ic.face_found, ic.cos_sim, ic.vlm_verdict, ic.passed "
            "FROM identity_check ic JOIN shot_spec ss ON ss.id=ic.shot_id "
            "JOIN storyboard sb ON sb.id=ss.storyboard_id JOIN wf_run wr ON wr.id=sb.run_id "
            "WHERE wr.project_id=?", (project_id,)).fetchall()]
    return {"anchors": anchors, "refs": refs, "identity": identity}


def judge_rules(scopes: list[str]) -> list[dict[str, Any]]:
    with _conn() as c:
        q = ",".join("?" for _ in scopes)
        rows = c.execute(
            f"SELECT id, rule_code, scope, severity, incident_ref, fix_hint FROM judge_rule WHERE scope IN ({q}) AND is_deleted=0 ORDER BY id",
            scopes,
        ).fetchall()
    return [dict(r) for r in rows]


def bindings(task_type: str) -> list[dict[str, Any]]:
    """R6-6：task_type 绑定（必带/候选 + 字符预算），只读。"""
    with _conn() as c:
        rows = c.execute(
            "SELECT b.block_code, t.required, t.budget_chars FROM task_type_binding t "
            "JOIN skill_block b ON b.id=t.block_id AND b.is_deleted=0 "
            "WHERE t.task_type=? AND t.is_deleted=0 ORDER BY b.priority, b.block_code",
            (task_type,),
        ).fetchall()
    return [dict(r) for r in rows]


def eval_cases(suite_code: str, split: str | None = None) -> list[dict[str, Any]]:
    """R6-1：评测用例只读加载（pytest 参数化 / Java 派发共用口径）。"""
    with _conn() as c:
        q = ("SELECT c.id, c.case_code, c.polarity, c.split, c.input_json, c.expect_json "
             "FROM eval_case c JOIN eval_suite s ON s.id=c.suite_id "
             "WHERE s.suite_code=? AND c.is_deleted=0 AND s.is_deleted=0")
        args: list[Any] = [suite_code]
        if split and split != "ALL":
            q += " AND c.split=?"
            args.append(split)
        rows = c.execute(q + " ORDER BY c.id", args).fetchall()
    return [dict(r) for r in rows]