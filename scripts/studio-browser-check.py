"""Isolated mock browser acceptance. Requires built studio-web/dist, Java jar, Python Playwright + Chrome."""
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run(tmp, stack):
    db = tmp / "data/test.db"
    subprocess.run([sys.executable, str(ROOT / "scripts/init-db.py"), "--db", str(db)],
                   check=True, stdout=subprocess.DEVNULL)
    shutil.copytree(ROOT / "contracts", tmp / "contracts")
    web = ROOT / "studio-web/dist"
    assert (web / "index.html").is_file()
    gw, cp = port(), port()
    key = secrets.token_hex(24)
    base = f"http://127.0.0.1:{cp}"
    env = dict(os.environ, HUANMU_AUTH_ENABLED="true", HUANMU_BOOTSTRAP_KEY=key,
               HUANMU_DB=str(db), HUANMU_CONTRACTS_DIR=str(tmp / "contracts"),
               HUANMU_MEDIA_ROOT=str(tmp), HUANMU_LLM="mock", HUANMU_VLM="mock",
               HUANMU_EVAL_JUDGE="mock", HUANMU_PROVIDER_IMAGE="mock", HUANMU_PROVIDER_VIDEO="mock",
               HUANMU_PROVIDER_AUDIO="mock", HUANMU_PROVIDER_EDIT="mock",
               SPRING_DATASOURCE_URL="jdbc:sqlite:" + str(db), SERVER_ADDRESS="127.0.0.1",
               SERVER_PORT=str(cp), HUANMU_MEDIA_GATEWAYURL=f"http://127.0.0.1:{gw}",
               SPRING_WEB_RESOURCES_STATICLOCATIONS=web.as_uri() + "/")
    for name in ["DEEPSEEK_API_KEY", "OPENAI_API_KEY"]:
        env.pop(name, None)

    def start(folder, args):
        log = stack.enter_context(open(tmp / (folder + ".log"), "w"))
        p = subprocess.Popen(args, cwd=ROOT / folder, env=env, stdout=log, stderr=subprocess.STDOUT)
        stack.callback(p.wait, timeout=10)
        stack.callback(p.terminate)

    start("media-gateway", [str(ROOT / "media-gateway/.venv/Scripts/python.exe"), "-m", "uvicorn",
                            "media_gateway.app:app", "--port", str(gw)])
    start("control-plane", [os.getenv("HUANMU_TEST_JAVA", "java"), "-jar",
                            str(next((ROOT / "control-plane/target").glob("control-plane-*.jar")))])
    time.sleep(6)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 980})
        page.set_default_timeout(15000)
        page.on("pageerror", lambda error: print("Browser error", error))
        page.on("response", lambda r: print(r.status, r.url) if r.status >= 400 else None)
        page.goto(base + "/")
        page.locator("input[name=key]").fill(key)
        page.get_by_text("进入工作台", exact=True).click()
        page.get_by_text("mock · 不烧积分", exact=True).wait_for()
        page.get_by_placeholder("项目名").fill("回归测试")
        page.get_by_placeholder("选题").fill("青霄宗")
        page.get_by_text("新建", exact=True).click()
        page.get_by_text("回归测试", exact=True).wait_for()
        for link, gates in [("市场分析", ["market.report"]), ("故事开发", ["story.outline", "story.script"]),
                            ("分镜工作台", ["board.assets", "board.confirm"]),
                            ("样片确认", ["media.sample", "media.edit", "media.final"])]:
            page.get_by_role("link", name=link).click()
            page.locator("select").first.select_option(label="回归测试")
            btn = "发起 MEDIA 运行" if link == "样片确认" else "发起运行"
            with page.expect_response(lambda r: r.url.endswith("/api/runs") and r.request.method == "POST",
                                      timeout=120000) as resp:
                page.get_by_text(btn, exact=True).click()
            record = resp.value.json()
            assert record["code"] == 0, record.get("msg")
            no = record["data"]["runNo"]
            print(link, no, record["data"]["status"], flush=True)
            assert record["data"]["status"] == "WAITING_GATE", record["data"]["status"]
            for gate in gates:
                actions = ["退回", "放行"] if gate == "market.report" else ["放行"]
                for action in actions:
                    page.locator("b").filter(has_text=gate).first.wait_for()
                    with page.expect_response(lambda r: r.url.endswith("/" + gate + "/decision"),
                                              timeout=180000) as response:
                        page.get_by_role("button", name=action, exact=True).click()
                    result = response.value.json()
                    assert result["code"] == 0, result.get("msg")
                    print(gate, action, flush=True)
        page.goto(base + "/")
        page.get_by_role("link", name="成片预览").click()
        video = page.locator("video").first
        video.wait_for()
        video.evaluate("v => { v.muted = true; return v.play() }")
        page.wait_for_function("document.querySelector('video').currentTime > 0.2")
        browser.close()
    subprocess.run([str(ROOT / "media-gateway/.venv/Scripts/python.exe"), "-m", "pytest", "-q",
                    "tests/test_concurrent_reserve.py", "--tb=short"], cwd=ROOT / "media-gateway",
                   env=dict(env, HUANMU_TEST_CP_PORT=str(cp), HUANMU_TEST_KEY=key), check=True)
    film = tmp / "data/runs" / no / "media/film.mp4"
    ffmpeg = os.getenv("HUANMU_FFMPEG", "D:/dev/software/FFmpeg/ffmpeg.exe")
    # 在同一帧对比烧录前后的字幕区域和角标区域。
    def frame(path, offset):
        return subprocess.check_output([ffmpeg, "-v", "error", "-ss", str(offset), "-i", str(path),
            "-frames:v", "1", "-vf", "scale=640:360,format=gray", "-f", "rawvideo", "-"])

    tasks = json.loads(film.with_name("tasks.json").read_text(encoding="utf8"))
    voice = min(t["shotNo"] for t in tasks.values() if t["channel"] == "AUDIO")
    assert film.with_name(f"sub{voice}.txt").read_text(encoding="utf8")
    offset = .25 + sum(t["params"]["durationSec"] for t in tasks.values()
                       if t["channel"] == "VIDEO" and t["shotNo"] < voice)
    before, after = frame(film.with_name("joined.mp4"), offset), frame(film, offset)
    print("First dialogue", voice, "offset", offset)
    for top, bottom, left in [(0, 50, 510), (295, 360, 0)]:
        changes = sum(abs(before[i] - after[i]) > 45
                      for y in range(top, bottom) for i in range(y * 640 + left, (y + 1) * 640))
        assert changes > 80, (top, changes)
    probe = os.getenv("HUANMU_FFPROBE", "D:/dev/software/FFmpeg/ffprobe.exe")
    info = json.loads(subprocess.check_output([probe, "-v", "error", "-show_streams", "-show_format",
                                                "-of", "json", str(film)]))
    assert abs(float(info["format"]["duration"]) - 60) < 1
    assert {"audio", "video"} <= {stream["codec_type"] for stream in info["streams"]}
    with closing(sqlite3.connect(db)) as conn:
        row = conn.execute("SELECT w.status, t.reserved_credit, t.actual_credit, w.spent_credit, r.actual_total "
                           "FROM wf_run w JOIN budget_token t ON t.run_id=w.id "
                           "JOIN reconcile_record r ON r.run_id=w.id WHERE w.run_no=?", (no,)).fetchone()
        assert row[0] == "SUCCEEDED" and row[1] == 0 and row[2] == row[3] == row[4] > 0, row
        print("PASS: playback, audio, duration, reconciliation", row)


if __name__ == "__main__":
    (ROOT / "tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as folder, ExitStack() as stack:
        try:
            run(Path(folder), stack)
        except Exception:
            for log in Path(folder).glob("*.log"):
                print(log.read_text(errors="replace")[-1250:])
            raise
