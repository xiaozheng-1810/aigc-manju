"""独立进程内调用网关，绝不切换或终止本地服务。"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "media-gateway"))
from media_gateway import jimeng, common, platform_reconcile as audit

CAPS = {"IMAGE": 3, "VIDEO": 10, "AUDIO": 1}
LIMIT = sum(CAPS.values()) + CAPS["IMAGE"]


def preflight(execute, maximum):
    if not shutil.which(os.getenv("HUANMU_JIMENG_CLI") or "dreamina-canvas"):
        raise SystemExit("找不到即梦 CLI，请配置 HUANMU_JIMENG_CLI")
    balance = audit.account_balance()
    if balance is None or balance < LIMIT:
        raise SystemExit("余额不可核验或不足")
    if execute and maximum < LIMIT:
        raise SystemExit("批准额度不足")
    if not all(shutil.which(cmd) for cmd in (common.FFMPEG, common.FFPROBE)):
        raise SystemExit("缺少 ffmpeg 或 ffprobe")
    print(f"预检通过，本次四笔合计上限 {LIMIT} 积分")


async def run():
    for channel, cap in CAPS.items():
        os.environ["HUANMU_PROVIDER_" + channel] = "jimeng"
        os.environ["HUANMU_CAP_" + channel] = str(cap)
    os.environ["HUANMU_SINGLE_ATTEMPT"] = "1"
    os.environ["HUANMU_VLM"] = "mock"
    from media_gateway import app
    if any(app.POOL.providers[k].name != "jimeng-" + k.lower() for k in CAPS):
        raise RuntimeError("供应商配置不符")
    run_no = "R8REAL-" + uuid.uuid4().hex
    d = common.run_dir(run_no)
    print("本次独立账本", d, flush=True)
    req = app.SubmitReq(runNo=run_no, shots=[dict(shotNo=1, durationSec=4,
        sceneLabel="山门石阶", charsLabel="白衣剑修持令牌",
        dialogue={"speaker": "@CHR_沈青梧", "line": "令牌在此，谁敢上前。"})],
        keys={"1:" + k: run_no + "-" + k for k in CAPS})
    async with app.lifespan(app.app):
        await app.submit(req)
        await app.POOL.join()
        report = audit.reconcile_platform(run_no)
        if not report["ok"] or report["verified"] != 3:
            raise RuntimeError("三通道未通过核账，请核查账本，勿自动重跑")
        for ext, minimum in [("mp4", 4), ("wav", 0.01)]:
            if jimeng._probe_dur(d / ("shot1." + ext)) < minimum:
                raise RuntimeError("产物时长异常 " + ext)
        book = common.ledger(d)
        anchor = dict(key=run_no + "-anchor", runNo=run_no, channel="IMAGE", provider="jimeng-image",
                      status="PENDING", shotNo=2, estCredit=3, params=dict(shotNo=2, durationSec=4,
                      sceneLabel="纯色背景，角色设定正面肖像", charsLabel="白衣剑修青年，束发玉冠，佩长剑"))
        book[anchor["key"]] = anchor
        common.save_ledger(d, book)
        app.POOL.enqueue(anchor)
        await app.POOL.join()
    report = audit.reconcile_platform(run_no)
    if not report["ok"] or report["verified"] != 4 or report["totalPlatform"] > LIMIT:
        raise RuntimeError("四笔未全部通过核账")
    identity = app.identity(app.IdentityReq(runNo=run_no, shotNo=1, anchors=["real_shenqingwu"],
                                            refs={"real_shenqingwu": str(d / "shot2.png")}))
    result = dict(runNo=run_no, credits=report["totalPlatform"], verified=4, identity=identity)
    (d / "acceptance.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")
    print("RESULT: ALL PASS (身份结果单列观察)", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--max-credits", type=int, default=0)
    args = parser.parse_args()
    preflight(args.execute, args.max_credits)
    if args.execute:
        asyncio.run(run())
