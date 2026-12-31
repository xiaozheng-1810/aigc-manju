"""Offline HTTP acceptance with temporary users, database and media. Build the jar first."""
from contextlib import closing
import http.cookiejar
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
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
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


class FakeGateway(BaseHTTPRequestHandler):
    review = True
    keys = {}

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/media/submit":
            FakeGateway.keys.update(body["keys"])
        rows = [dict(key=k, submitId=k, status="REVIEW_REQUIRED" if self.review else "SUCCEEDED",
                     actualCredit=12 if slot.endswith("IMAGE") else 19) for slot, k in self.keys.items()]
        data = json.dumps({"tasks": rows}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def check(tmp, gateway):
    db = tmp / "data/test.db"
    subprocess.run([sys.executable, str(ROOT / "scripts/init-db.py"), "--db", str(db)],
                   check=True, stdout=subprocess.DEVNULL)
    shutil.copytree(ROOT / "contracts", tmp / "contracts")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    admin, a, b = [secrets.token_hex(24) for _ in range(3)]
    env = dict(os.environ, HUANMU_AUTH_ENABLED="true", HUANMU_BOOTSTRAP_KEY=admin,
               HUANMU_DB=str(db), HUANMU_CONTRACTS_DIR=str(tmp / "contracts"),
               SPRING_DATASOURCE_URL="jdbc:sqlite:" + str(db), SERVER_ADDRESS="127.0.0.1",
               SERVER_PORT=str(port), HUANMU_PROVIDER_IMAGE="mock", HUANMU_PROVIDER_VIDEO="mock", HUANMU_PROVIDER_AUDIO="mock",
               HUANMU_MEDIA_GATEWAYURL=f"http://127.0.0.1:{gateway.server_port}")
    if os.environ.get("JAVA_HOME") and not env.get("HUANMU_TEST_JAVA"):
        env["HUANMU_TEST_JAVA"] = str(Path(env["JAVA_HOME"]) / "bin/java")
    jar = next((ROOT / "control-plane/target").glob("control-plane-*.jar"))
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def api(path, key=None, body=None, expect=200, **headers):
        if key:
            headers["X-API-Key"] = key
        headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/" + path,
            data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            res = client.open(req, timeout=2)
        except urllib.error.HTTPError as err:
            res = err
        with res:
            data = res.read()
            assert res.status == expect, (path, res.status, data[:200])
            if expect == 200:
                return json.loads(data)
            if expect == 206:
                assert data == b"abcd"

    with open(tmp / "java.log", "w") as log:
        proc = subprocess.Popen([env.get("HUANMU_TEST_JAVA", "java"), "-jar", str(jar)], env=env, cwd=ROOT / "control-plane",
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            time.sleep(5)
            for _ in range(12):
                if proc.poll() is not None:
                    raise RuntimeError((tmp / "java.log").read_text(errors="replace")[-1200:])
                try:
                    api("projects", expect=401)
                    break
                except urllib.error.URLError:
                    time.sleep(.25)
            else:
                raise TimeoutError((tmp / "java.log").read_text(errors="replace")[-1500:])
            api("session", "wrong", {}, 401)
            api("users", admin, {"username": "a", "apiKey": a})
            api("users", admin, {"username": "b", "apiKey": b})
            api("users", a, expect=403)
            api("audit/summary", b, expect=403)
            api("budget/summary", a, expect=403)
            api("runs", a, {"projectId": 1001, "stage": "MEDIA"}, 403)
            for key, name in [(a, "A"), (b, "B")]:
                pid = api("projects", key, {"name": name})["data"]["projectId"]
                with closing(sqlite3.connect(db)) as conn, conn:
                    conn.execute("INSERT INTO wf_run (run_no,project_id,stage,status,budget_credit,spent_credit) "
                                 "VALUES (?,?,'MEDIA','SUCCEEDED',60,1)", ("RUN-" + name, pid))
            assert len(api("projects", a)["data"]) == 1
            api("runs?projectId=" + str(pid), a, expect=403)
            api("runs", a, {"projectId": pid, "stage": "MEDIA"}, 403)
            api("runs/RUN-B/preview/film.mp4", a, expect=403)
            for path in ("runs", "runs/recent?limit=1"):
                assert [x["runNo"] for x in api(path, a)["data"]] == ["RUN-A"]
            assert api("runs/status-summary", a)["data"][0]["count"] == 1
            with closing(sqlite3.connect(db)) as conn, conn:
                rid = conn.execute("SELECT id FROM wf_run WHERE run_no='RUN-A'").fetchone()[0]
                conn.execute("INSERT INTO wf_step(run_id,step_key) VALUES (?, 'media.sample')", (rid,))
                conn.execute("INSERT INTO budget_token(run_id,limit_credit) VALUES (?, 40)", (rid,))
                conn.execute("INSERT INTO artifact_version(run_id,step_id,artifact_type,ref_uri,content_fp,content_json) "
                             "VALUES (?,1,'storyboard','ref://test','fp',?)",
                             (rid, json.dumps({"shots": [{"shotNo": 1, "durationSec": 4}]})))

            def balance():
                with closing(sqlite3.connect(db)) as conn:
                    return conn.execute("SELECT reserved_credit,actual_credit FROM budget_token WHERE run_id=?",
                                        (rid,)).fetchone()

            submit = "runs/RUN-A/media/submit"
            api(submit, a, {"mode": "SAMPLE"}, 409)
            assert balance() == (31, 0), balance()
            FakeGateway.review = False
            for _ in range(2):
                api(submit, a, {"mode": "SAMPLE"})
                assert balance() == (0, 31), balance()
            assert len(FakeGateway.keys) == 2
            print("PASS: unknown receipt holds reservation, retry settles once")
            d = tmp / "data/runs/RUN-A/media"
            d.mkdir(parents=True)
            (d / "film.mp4").write_bytes(b"abcdefgh")
            (d / "tasks.json").write_text('{"k":{"channel":"EDIT"}}')
            api("session", a, {})
            assert api("session")["data"]["authenticated"]
            assert api("runs/RUN-A/preview")["tasks"][0]["channel"] == "EDIT"
            api("runs/RUN-A/preview/film.mp4", expect=206, Range="bytes=0-3")
            api("session/logout", body={}, expect=403)
            api("session/logout", body={}, **{"X-Huanmu-Client": "studio"})
            api("projects", expect=401)
            print("PASS: session, roles, isolated projects/runs/summary, protected playback, logout")
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 0), FakeGateway) as gateway, tempfile.TemporaryDirectory() as root:
        Thread(target=gateway.serve_forever, daemon=True).start()
        try:
            check(Path(root), gateway)
        finally:
            gateway.shutdown()
