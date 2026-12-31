"""R5-8 并发不超扣：N 个并发 MEDIA 预占只成功到余额上限（pytest + asyncio）。

仅由隔离浏览器测试设置本地端口，校验控制面实际连接的网关为全 mock。
real 模式跑本条会经控制面真提交真渲染扣积分（2026-12-10 实测泄漏 25 积分），故加模式保险丝。
预算 100、样片需 33（12 图 + 19 视频 + 2 音频）→ 恰好 3 个成功、5 个硬刹车。
"""

import asyncio
import os

import pytest

httpx = pytest.importorskip("httpx")


PORT = os.getenv("HUANMU_TEST_CP_PORT")
pytestmark = pytest.mark.skipif(not PORT, reason="仅在独立 mock 验收栈运行")


def test_concurrent_reserve_no_overdraft():
    async def main():
        headers = {"X-API-Key": os.environ["HUANMU_TEST_KEY"]}
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{int(PORT)}", timeout=120,
                                     headers=headers, trust_env=False) as c:
            health = (await c.get("/api/studio/health")).json()
            assert health["mode"] == "mock"
            assert all(health["providers"][ch] == "mock-" + ch.lower() for ch in ("IMAGE", "VIDEO", "AUDIO"))
            p = await c.post("/api/projects", json={
                "name": "R5 并发不超扣", "topic": "青霄宗", "targetSec": 24, "budgetCredit": 100})
            pid = p.json()["data"]["projectId"]
            # 前置链路串行跑完（MARKET/STORY/BOARD），MEDIA 并发抢预占
            for stage, gates in (("MARKET", ["market.report"]), ("STORY", ["story.outline", "story.script"]),
                                 ("BOARD", ["board.assets", "board.confirm"])):
                r = (await c.post("/api/runs", json={"projectId": pid, "stage": stage})).json()["data"]
                for g in gates:
                    await c.post(f"/api/runs/{r['runNo']}/gates/{g}/decision", json={"decision": "APPROVE"})
            results = await asyncio.gather(*[
                c.post("/api/runs", json={"projectId": pid, "stage": "MEDIA", "budgetCredit": 100})
                for _ in range(8)])
            runs = [r.json()["data"] for r in results]
            ok = [r for r in runs if r["status"] == "WAITING_GATE"]
            braked = [r for r in runs if r["status"] == "FAILED"]
            assert len(ok) == 3, f"应恰好 3 个预占成功: {[r['status'] for r in runs]}"
            assert len(braked) == 5
            spent = 0
            for r in ok:
                # 样片阶段尚未对账：占用额 = 预占 + 实扣（timeline.spentCredit 只在对账步更新）
                est = (await c.post(f"/api/runs/{r['runNo']}/media/estimate", json={})).json()["data"]
                spent += est["balance"]["reserved"] + est["balance"]["actual"]
            assert spent == 99 and spent <= 100          # 3×33，不超扣
    asyncio.run(main())