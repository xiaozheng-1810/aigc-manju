"""R5-5 并发治理：按供应商 Semaphore + 异步任务池；悬挂任务（PENDING/RUNNING）可重投兜底。

每通道独立队列（worker 只消费本通道任务，避免跨通道误渲染）；
worker 数 = 2×concurrency，Semaphore 封顶 concurrency（测试断言 max_concurrent 不超上限）。
渲染放 executor，不阻塞事件循环；账本读改写加 asyncio.Lock。
"""

from __future__ import annotations

import asyncio
import logging

from .common import ledger, run_dir, save_ledger
from .providers import MockProvider, choose_best, promote_candidate


class WorkerPool:
    def __init__(self, providers: dict[str, MockProvider]):
        self.providers = providers                      # channel -> provider
        self.queues = {p.name: asyncio.Queue() for p in providers.values()}
        self.sems = {p.name: asyncio.Semaphore(p.concurrency) for p in providers.values()}
        self.lock = asyncio.Lock()
        self.queued: set[tuple[str, str]] = set()
        self.concurrent = {p.name: 0 for p in providers.values()}
        self.max_concurrent = {p.name: 0 for p in providers.values()}
        self._workers: list[asyncio.Task] = []

    def start(self) -> None:
        for p in self.providers.values():
            for _ in range(p.concurrency * 2):
                self._workers.append(asyncio.create_task(self._worker(p)))

    async def join(self) -> None:
        await asyncio.gather(*(q.join() for q in self.queues.values()))

    async def stop(self) -> None:
        for p in self.providers.values():
            for _ in range(p.concurrency * 2):
                self.queues[p.name].put_nowait(None)
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()

    def enqueue(self, rec: dict) -> bool:
        key = (rec["runNo"], rec["key"])
        if key in self.queued or rec.get("status") not in ("PENDING", "RUNNING"):
            return False
        p = self.providers.get(rec["channel"])
        if p is None:
            return False
        self.queued.add(key)
        self.queues[p.name].put_nowait(rec)
        return True

    def requeue_stale(self, run_no: str) -> int:
        """悬挂兜底：账本里 PENDING/RUNNING 且不在队列的任务重投（崩溃恢复续跑不二次扣费：键不变）。"""
        d = run_dir(run_no)
        book = ledger(d)
        n = 0
        for key, rec in book.items():
            if rec.get("status") in ("PENDING", "RUNNING"):
                rec["key"] = key
                if self.enqueue(rec):
                    n += 1
        return n

    async def _worker(self, p: MockProvider) -> None:
        loop = asyncio.get_running_loop()
        q = self.queues[p.name]
        while True:
            rec = await q.get()
            if rec is None:
                q.task_done()
                break
            try:
                await self._process(p, rec, loop)
            except Exception:
                logging.exception("媒体任务异常 %s", rec["key"])
            finally:
                self.queued.discard((rec["runNo"], rec["key"]))
                q.task_done()

    async def _checkpoint(self, d, key, changes):
        async with self.lock:
            book = ledger(d)
            book[key].update(changes)
            save_ledger(d, book)

    async def _process(self, p, rec, loop):
        d = run_dir(rec["runNo"])
        async with self.lock:
            book = ledger(d)
            rec = book[rec["key"]]
            if rec["status"] not in ("PENDING", "RUNNING"):
                return
            if (rec.get("provider", p.name) != p.name or
                    (p.name.startswith("jimeng") and not rec.get("provider"))):
                rec.update(status="REVIEW_REQUIRED", error="供应商未知或已切换，禁止重投")
                save_ledger(d, book)
                return
            rec["status"] = "RUNNING"
            save_ledger(d, book)
        async with self.sems[p.name]:
            self.concurrent[p.name] += 1
            self.max_concurrent[p.name] = max(self.max_concurrent[p.name], self.concurrent[p.name])
            try:
                params = dict(rec["params"])
                if p.real:
                    params["_state"] = rec.copy()
                    params["_checkpoint"] = lambda **changes: asyncio.run_coroutine_threadsafe(
                        self._checkpoint(d, rec["key"], changes), loop).result()
                extra = await loop.run_in_executor(None, p.render, d, params)
                status = "SUCCEEDED"
            except NotImplementedError as e:
                extra, status = {"error": str(e)}, "FAILED"
            except Exception as e:  # noqa: BLE001 - 渲染失败落账本，不炸池
                extra, status = {"error": str(e)[-300:]}, "FAILED"
            self.concurrent[p.name] -= 1
        async with self.lock:
            d = run_dir(rec["runNo"])
            book = ledger(d)
            cur = book.get(rec["key"], rec)
            if status == "FAILED" and cur.get("phase") in ("SUBMITTING", "SUBMITTED", "READY"):
                status = "REVIEW_REQUIRED"
            cur.update(extra)
            cur["status"] = status
            if status == "SUCCEEDED":
                jc = cur.get("jimengCredits")          # 真供应商以即梦侧快照为准，mock 回退估价
                if p.real and (type(jc) is not int or jc < 0):
                    status = cur["status"] = "REVIEW_REQUIRED"
                    cur["actualCredit"] = None
                    cur["error"] = "平台金额未知，保留预占"
                else:
                    cur["actualCredit"] = jc if p.real else cur.get("estCredit", 0)
                    cur["creditSource"] = "platform" if p.real else "mock"
            else:
                cur["actualCredit"] = None if status == "REVIEW_REQUIRED" else 0
            book[rec["key"]] = cur
            save_ledger(d, book)
            # best-of-2：两笔都成功才取优晋升（记账两笔，R5-4）
            if rec["params"].get("cand") is not None and status == "SUCCEEDED":
                gk = rec.get("groupKeys") or []
                if gk and all(book.get(k, {}).get("status") == "SUCCEEDED" for k in gk):
                    win = choose_best(rec["runNo"], rec["shotNo"], [book[k]["file"] for k in gk])
                    promote_candidate(d, rec["shotNo"], win)
                    for i, k in enumerate(gk):
                        book[k]["chosen"] = i == win
                    save_ledger(d, book)
