import asyncio
import threading

from media_gateway import common, platform_reconcile as audit, app, jimeng
from media_gateway.workers import WorkerPool


def test_repeat_submit(monkeypatch, tmp_path):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(app, "clip_price", lambda *a: 3)
    calls = []
    release = threading.Event()

    class Fake:
        real = False
        concurrency = 2

        def __init__(self, name):
            self.name = name

        def render(self, d, params):
            calls.append((d, self.name))
            assert release.wait(4)
            return {"file": "fake"}

    async def run():
        pool = WorkerPool({k: Fake(k) for k in ["IMAGE", "VIDEO"]})
        monkeypatch.setattr(app, "POOL", pool)
        pool.start()
        try:
            for no in ["one", "two"]:
                req = app.SubmitReq(runNo=no, shots=[dict(shotNo=1, durationSec=2)],
                                    keys={"1:IMAGE": "a", "1:VIDEO": "b"})
                await asyncio.gather(*(app.submit(req) for _ in range(10)))
                await asyncio.sleep(.02)
                pool.requeue_stale(no)
                await app.submit(req)
        finally:
            release.set()
            await asyncio.wait_for(pool.join(), 5)
            await pool.stop()
        assert len(calls) == len(set(calls)) == 4
        assert all(t["actualCredit"] == 3 for t in common.ledger(common.run_dir("one")).values())

    asyncio.run(run())


def test_incomplete_or_duplicate_book(monkeypatch, tmp_path):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    d = common.run_dir("test")
    good = dict(jimengResourceId="r", actualCredit=3, status="SUCCEEDED")
    for book in [{}, {"a": {"provider": "mock-image"}}, {"a": good, "b": good},
                 {"a": good, "b": {"provider": "jimeng-audio"}},
                 {"a": good, "b": {"channel": "VIDEO", "status": "RUNNING"}},
                 {"a": dict(good, actualCredit=None)}]:
        common.save_ledger(d, book)
        assert not audit.reconcile_platform("test", fetch=lambda *a: 3)["ok"]


def test_resume(monkeypatch, tmp_path):
    calls = []

    def cli(args, **kw):
        calls.append(args[:2])
        if args[:2] == ["operation", "wait"]:
            return {"resources": [dict(state="success", resourceId="r", creditsAmount=3)]}
        assert args[:2] in (["resource", "download"], ["resource", "get"])
        return {"creditsAmount": 3}

    monkeypatch.setattr(jimeng, "_cli", cli)
    provider = jimeng.JimengProvider("IMAGE", "jimeng-image", 1)
    for phase in ["SUBMITTING", "SUBMITTED", "READY"]:
        state = dict(phase=phase, jimengProjectId="p", nodeId="n", submitId="sid", jimengResourceId="r")
        try:
            result = provider.render(tmp_path, dict(shotNo=1, _state=state))
            assert phase != "SUBMITTING" and result["jimengCredits"] == 3
        except jimeng.ReviewRequired:
            assert phase == "SUBMITTING"
    assert calls.count(["operation", "wait"]) == 1


def test_checkpoint_order_and_uncertain_receipt(monkeypatch, tmp_path):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(jimeng, "_canvas_cache", "proj")
    d = common.run_dir("R-queue")
    provider = jimeng.JimengProvider("IMAGE", "jimeng-image", 1)
    phases = []

    def cli(args, **kw):
        if args[:2] == ["node", "create"]:
            return {"node": {"nodeId": "node"}}
        if args[:2] == ["node", "quote"]:
            return {"items": [{}], "totalMaxCredits": 3}
        rec = common.ledger(d)["img"]
        phases.append(rec["phase"])
        if args[:2] == ["node", "run"]:
            assert rec["nodeId"] == "node" and rec["jimengProjectId"] == "proj"
            return {"submission": {"submitId": "sid"}}
        if args[:2] == ["operation", "wait"]:
            assert rec["submitId"] == "sid"
            return {"resources": [dict(state="success", resourceId="resource")]}
        if args[:2] == ["resource", "download"]:
            assert rec["jimengResourceId"] == "resource"
            return {}
        assert args[:2] == ["resource", "get"]
        return {}

    monkeypatch.setattr(jimeng, "_cli", cli)
    rec = dict(key="img", status="PENDING", runNo="R-queue", channel="IMAGE",
               provider=provider.name, estCredit=3, params={"shotNo": 1})
    common.save_ledger(d, {"img": rec})

    async def recover():
        pool = WorkerPool({"IMAGE": provider})
        pool.start()
        pool.requeue_stale("R-queue")
        await asyncio.wait_for(pool.join(), 5)
        await pool.stop()

    asyncio.run(recover())
    asyncio.run(recover())
    assert phases == ["SUBMITTING", "SUBMITTED", "READY", "READY"]
    result = common.ledger(d)["img"]
    assert result["actualCredit"] is None and result["status"] == "REVIEW_REQUIRED"


def test_offsetting_errors_and_timeout(monkeypatch, tmp_path):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    common.save_ledger(common.run_dir("R-test"), {
        k: dict(status="SUCCEEDED", actualCredit=3, jimengResourceId=k) for k in ("a", "b")})
    report = audit.reconcile_platform("R-test", fetch=lambda k, _: 4 if k == "a" else 2)
    assert report["diff"] == 0 and not report["ok"] and len(report["mismatches"]) == 2

    def timeout(*args):
        raise TimeoutError()

    report = audit.reconcile_platform("R-test", fetch=timeout)
    assert not report["ok"] and len(report["missing"]) == 2


def test_quote_limit_and_read_only_account(monkeypatch):
    import pytest
    monkeypatch.setenv("HUANMU_CAP_VIDEO", "10")
    for amount in (None, -1, 11, True):
        with pytest.raises(jimeng.ReviewRequired):
            jimeng.check_quote("VIDEO", {"totalMaxCredits": amount})
    jimeng.check_quote("VIDEO", {"totalMaxCredits": 10})
    monkeypatch.delenv("HUANMU_JIMENG_CANVAS", raising=False)
    calls = []

    def cli(args):
        calls.append(args)
        return {"availableCredits": 17}

    monkeypatch.setattr(jimeng, "_cli", cli)
    assert audit.account_balance() == 17
    assert audit.platform_credits_for("missing") is None
    assert calls == [["auth", "account"], ["canvas", "current"]]
