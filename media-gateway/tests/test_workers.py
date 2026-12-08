"""R5-5：任务池 Semaphore 上限 / 悬挂重投 / best-of-2 两笔取优晋升 / real 失败落账本。"""

import asyncio

from media_gateway import providers
from media_gateway.common import ledger, run_dir, save_ledger
from media_gateway.workers import WorkerPool

RUN = "RTEST-POOL"


def _rec(key, no, channel="IMAGE", cand=None, group=None, provider="mock-image"):
    return {"key": key, "runNo": RUN, "shotNo": no, "channel": channel,
            "submitId": "mock-" + key[:10], "status": "PENDING", "file": None,
            "estCredit": 12, "actualCredit": 0, "groupKeys": group,
            "params": {"shotNo": no, "durationSec": 2, "sceneLabel": "山门",
                       "charsLabel": "沈青梧", "faceKey": None, "dialogue": None, "cand": cand}}


def _pool():
    return WorkerPool({ch: providers.provider_for(ch) for ch in ("IMAGE", "VIDEO", "AUDIO", "EDIT")})


def test_semaphore_cap_and_drain():
    async def main():
        d = run_dir(RUN)
        save_ledger(d, {})
        pool = _pool()
        pool.start()
        recs = [_rec(f"pool-img-{i}", i + 1) for i in range(6)]
        for r in recs:
            d_book = ledger(d)
            d_book[r["key"]] = r
            save_ledger(d, d_book)
            pool.enqueue(r)
        await asyncio.wait_for(pool.join(), timeout=60)
        await pool.stop()
        book = ledger(d)
        assert all(book[r["key"]]["status"] == "SUCCEEDED" for r in recs)
        assert all(book[r["key"]]["actualCredit"] == 12 for r in recs)
        assert pool.max_concurrent["mock-image"] <= 2      # Semaphore 封顶
        assert pool.max_concurrent["mock-image"] >= 1
    asyncio.run(main())


def test_stale_pending_requeue():
    async def main():
        d = run_dir(RUN)
        save_ledger(d, {})
        r = _rec("pool-stale-1", 1)
        save_ledger(d, {r["key"]: r})                    # 模拟崩溃遗留 PENDING
        pool = _pool()
        pool.start()
        assert pool.requeue_stale(RUN) == 1
        await asyncio.wait_for(pool.join(), timeout=60)
        await pool.stop()
        assert ledger(d)[r["key"]]["status"] == "SUCCEEDED"
    asyncio.run(main())


def test_best_of2_two_charges_one_promoted():
    async def main():
        d = run_dir(RUN)
        save_ledger(d, {})
        gk = ["pool-b2-0", "pool-b2-1"]
        recs = [_rec(gk[0], 2, cand=0, group=gk), _rec(gk[1], 2, cand=1, group=gk)]
        book = {}
        for r in recs:
            book[r["key"]] = r
        save_ledger(d, book)
        pool = _pool()
        pool.start()
        for r in recs:
            pool.enqueue(r)
        await asyncio.wait_for(pool.join(), timeout=60)
        await pool.stop()
        book = ledger(d)
        assert all(book[k]["status"] == "SUCCEEDED" and book[k]["actualCredit"] == 12 for k in gk)
        assert sum(1 for k in gk if book[k]["chosen"]) == 1
        assert (d / "shot2.png").exists()                 # 取优晋升为主首帧
        assert (d / "shot2-0.png").exists() and (d / "shot2-1.png").exists()
    asyncio.run(main())


def test_real_failure_lands_ledger_not_fake_pass():
    async def main():
        d = run_dir(RUN)
        save_ledger(d, {})
        pool = WorkerPool({"VIDEO": providers.RealProviderStub("VIDEO", "seedance", 1)})
        pool.start()
        r = _rec("pool-real-1", 1, channel="VIDEO")
        save_ledger(d, {r["key"]: r})
        pool.enqueue(r)
        await asyncio.wait_for(pool.join(), timeout=30)
        await pool.stop()
        rec = ledger(d)[r["key"]]
        assert rec["status"] == "FAILED" and rec["actualCredit"] == 0
        assert "二期" in rec["error"]
    asyncio.run(main())
