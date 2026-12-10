"""R5-5 并发治理：按供应商 Semaphore + 异步任务池；悬挂任务（PENDING/RUNNING）可重投兜底。

每通道独立队列（worker 只消费本通道任务，避免跨通道误渲染）；
worker 数 = 2×concurrency，Semaphore 封顶 concurrency（测试断言 max_concurrent 不超上限）。
渲染放 executor，不阻塞事件循环；账本读改写加 asyncio.Lock。
"""

from __future__ import annotations

import asyncio

from .common import ledger, run_dir, save_ledger
from .providers import MockProvider, choose_best, promote_candidate


class WorkerPool:
    def __init__(self, providers: dict[str, MockProvider]):
        self.providers = providers                      # channel -> provider
        self.queues = {p.name: asyncio.Queue() for p in providers.values()}
        self.sems = {p.name: asyncio.Semaphore(p.concurrency) for p in providers.values()}
        self.lock = asyncio.Lock()
        self.queued: set[str] = set()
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

    def enqueue(self, rec: dict, force: bool = False) -> bool:
        key = rec["key"]
        if not force and (key in self.queued or rec.get("status") == "SUCCEEDED"):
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
            if rec.get("status") in ("PENDING", "RUNNING") and key not in self.queued:
                rec["key"] = key
                if self.enqueue(rec, force=True):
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
            async with self.sems[p.name]:
                self.concurrent[p.name] += 1
                self.max_concurrent[p.name] = max(self.max_concurrent[p.name], self.concurrent[p.name])
                try:
                    extra = await loop.run_in_executor(None, p.render, run_dir(rec["runNo"]), rec["params"])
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
                cur.update(extra)
                cur["status"] = status
                if status == "SUCCEEDED":
                    jc = cur.get("jimengCredits")          # 真供应商以即梦侧快照为准，mock 回退估价
                    cur["actualCredit"] = jc if jc is not None else cur.get("estCredit", 0)
                else:
                    cur["actualCredit"] = 0
                book[rec["key"]] = cur
                save_ledger(d, book)
                self.queued.discard(rec["key"])
                # best-of-2：两笔都成功才取优晋升（记账两笔，R5-4）
                if rec["params"].get("cand") is not None and status == "SUCCEEDED":
                    gk = rec.get("groupKeys") or []
                    if gk and all(book.get(k, {}).get("status") == "SUCCEEDED" for k in gk):
                        win = choose_best(rec["runNo"], rec["shotNo"], [book[k]["file"] for k in gk])
                        promote_candidate(d, rec["shotNo"], win)
                        for i, k in enumerate(gk):
                            book[k]["chosen"] = i == win
                        save_ledger(d, book)
            q.task_done()