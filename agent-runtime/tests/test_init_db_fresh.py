"""P1 回归：全新库首启 init-db 后 seed 基线/绑定/价表/锚点齐全（防 P4 迁移先灌导致误跳 seed）。"""
from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_fresh_db_seeds_bindings_and_baseline(tmp_path):
    db = tmp_path / "fresh.db"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "init-db.py"), "--db", str(db)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    c = sqlite3.connect(db)
    n_rule = c.execute("SELECT COUNT(*) FROM judge_rule").fetchone()[0]
    n_bind = c.execute("SELECT COUNT(*) FROM task_type_binding").fetchone()[0]
    n_price = c.execute("SELECT COUNT(*) FROM price_table").fetchone()[0]
    n_anchor = c.execute("SELECT COUNT(*) FROM asset_anchor").fetchone()[0]
    types = {t for (t,) in c.execute("SELECT DISTINCT task_type FROM task_type_binding")}
    assert n_rule == 138, n_rule
    assert n_bind == 31 and types == {"storyboard", "script", "asset"}, (n_bind, types)
    assert n_price >= 8, n_price
    assert n_anchor > 0, n_anchor
    # 幂等：二跑不增行
    r2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "init-db.py"), "--db", str(db)],
                        capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr
    assert c.execute("SELECT COUNT(*) FROM judge_rule").fetchone()[0] == 138
    assert c.execute("SELECT COUNT(*) FROM task_type_binding").fetchone()[0] == 31
