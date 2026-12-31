"""P12 平台账本对账：本地账本 ↔ 平台账本逐资源比对（fake fetch，不打网络）。"""
from __future__ import annotations

from media_gateway import common, platform_reconcile


def _book(tmp_path, monkeypatch, recs):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    d = common.run_dir("RRECON-1")
    common.save_ledger(d, recs)


def test_reconcile_all_match(tmp_path, monkeypatch):
    recs = {
        "k-img": {"shotNo": 1, "channel": "IMAGE", "status": "SUCCEEDED", "actualCredit": 3,
                  "jimengResourceId": "r1"},
        "k-vid": {"shotNo": 1, "channel": "VIDEO", "status": "SUCCEEDED", "actualCredit": 10,
                  "jimengResourceId": "r2"},
    }
    _book(tmp_path, monkeypatch, recs)
    plat = {"r1": 3, "r2": 10}
    out = platform_reconcile.reconcile_platform("RRECON-1", fetch=lambda rid, pid=None: plat.get(rid))
    assert out["ok"] is True and out["mismatches"] == []
    assert out["totalLocal"] == 13 and out["totalPlatform"] == 13 and out["diff"] == 0


def test_reconcile_mismatch_detected(tmp_path, monkeypatch):
    recs = {
        "k-vid": {"shotNo": 1, "channel": "VIDEO", "status": "SUCCEEDED", "actualCredit": 8,
                  "jimengResourceId": "r2"},   # 修复前账本快照 est=actual=8，平台实扣 10
    }
    _book(tmp_path, monkeypatch, recs)
    out = platform_reconcile.reconcile_platform("RRECON-1", fetch=lambda rid, pid=None: 10)
    assert out["ok"] is False and out["mismatches"] == ["k-vid"]
    assert out["diff"] == 2 and out["rows"][0]["platform"] == 10


def test_reconcile_missing_platform_data_is_not_passed(tmp_path, monkeypatch):
    recs = {"k-vid": {"shotNo": 1, "channel": "VIDEO", "status": "SUCCEEDED", "actualCredit": 10,
                      "jimengResourceId": "r2"}}
    _book(tmp_path, monkeypatch, recs)
    out = platform_reconcile.reconcile_platform("RRECON-1", fetch=lambda rid, pid=None: None)
    assert out["ok"] is False and out["rows"][0]["mismatch"] is True


def test_reconcile_skips_mock_tasks(tmp_path, monkeypatch):
    recs = {
        "mock-img": {"provider": "mock-image", "shotNo": 1, "channel": "IMAGE", "status": "SUCCEEDED", "actualCredit": 12},
        "k-aud": {"shotNo": 1, "channel": "AUDIO", "status": "SUCCEEDED", "actualCredit": 1,
                  "jimengResourceId": "r3"},
    }
    _book(tmp_path, monkeypatch, recs)
    out = platform_reconcile.reconcile_platform("RRECON-1", fetch=lambda rid, pid=None: 1)
    assert out["ok"] is True
    skipped = [r for r in out["rows"] if r.get("skipped")]
    assert len(skipped) == 1 and skipped[0]["key"] == "mock-img"


def test_account_balance_none_when_cli_fails(monkeypatch):
    monkeypatch.setattr(platform_reconcile.jimeng, "_cli", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no cli")))
    assert platform_reconcile.account_balance() is None


def test_platform_credits_none_when_cli_missing(monkeypatch):
    # CLI 缺失（FileNotFoundError）不得向上冒泡成 500：只读查询失败按 None，对账判 mismatch
    monkeypatch.setattr(platform_reconcile.jimeng, "canvas_id",
                        lambda: (_ for _ in ()).throw(FileNotFoundError("dreamina-canvas")))
    assert platform_reconcile.platform_credits_for("r1") is None

