"""TLS acceptance. Default: validate merged config only. --run uses a disposable local stack."""
import argparse
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import ssl
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def check(folder, execute):
    deploy = ROOT / "deploy"
    key = secrets.token_hex(32)
    env = dict(os.environ, HUANMU_BOOTSTRAP_KEY=key)
    project = "hmtest" + secrets.token_hex(6)
    data = folder / "data"
    data.mkdir()
    for path in (ROOT / "data").glob("*.sql"):
        shutil.copy(path, data)
    certs = folder / "certs"
    certs.mkdir()
    override = folder / "local.yml"
    override.write_text(f"""services:
  nginx:
    ports: !override ["127.0.0.1::80", "127.0.0.1::443"]
    volumes: !override
      - "{(deploy / 'nginx-tls.conf').as_posix()}:/etc/nginx/conf.d/default.conf:ro"
      - "{certs.as_posix()}:/etc/nginx/certs:ro"
  control-plane:
    ports: !override []
    volumes: !override
      - "{data.as_posix()}:/app/data"
      - db-data:/app/db
  media-gateway:
    ports: !override []
    volumes: !override
      - "{data.as_posix()}:/app/data"
      - db-data:/app/db
""", encoding="utf8")

    def compose(*args, capture=False):
        cmd = ["docker", "compose", "-p", project, "-f", str(deploy / "docker-compose.yml"),
               "-f", str(deploy / "compose-tls.override.yml"), "-f", str(override), *args]
        return subprocess.run(cmd, cwd=ROOT, check=True, env=env,
                              stdout=subprocess.PIPE if capture else None).stdout

    services = json.loads(compose("config", "--format", "json", capture=True))["services"]
    assert services["control-plane"]["environment"]["HUANMU_AUTH_ENABLED"] == "true"
    assert not any(services[s].get("ports") for s in ("media-gateway", "control-plane"))
    assert all(p["host_ip"] == "127.0.0.1" for p in services["nginx"]["ports"])
    print("PASS: isolated Compose configuration", flush=True)
    if not execute:
        return
    subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL, check=True)
    openssl = shutil.which("openssl") or "C:/Program Files/Git/usr/bin/openssl.exe"
    cert = certs / "fullchain.pem"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                    "-keyout", str(certs / "privkey.pem"), "-out", str(cert)], check=True)
    context = ssl.create_default_context(cafile=str(cert))

    def port(number):
        return int(compose("port", "nginx", str(number), capture=True).strip().split(b":")[-1])

    def request(path, expected, token=None, body=None, headers=None):
        opts = {"Content-Type": "application/json", **(headers or {})}
        if token:
            opts["X-API-Key"] = token
        c = http.client.HTTPSConnection("127.0.0.1", https_port, context=context, timeout=10)
        try:
            c.request("GET" if body is None else "POST", path,
                      None if body is None else json.dumps(body), opts)
            res = c.getresponse()
            raw = res.read()
            assert res.status == expected, (path, res.status)
            return raw
        finally:
            c.close()

    def ready():
        for _ in range(60):
            try:
                request("/api/projects", 401)
                return
            except (OSError, AssertionError):
                time.sleep(1)
        raise TimeoutError("TLS stack did not become ready")

    try:
        compose("up", "-d", "--build")
        compose("exec", "-T", "nginx", "nginx", "-t")
        https_port = port(443)
        ready()
        assert len(compose("ps", "--services", "--status", "running", capture=True).splitlines()) == 3
        http_conn = http.client.HTTPConnection("127.0.0.1", port(80), timeout=5)
        http_conn.request("GET", "/")
        assert http_conn.getresponse().status == 301
        http_conn.close()
        assert b'id="root"' in request("/projects", 200)
        for path in ["/media/account", "/gw/health"]:
            request(path, 404)
        other = secrets.token_hex(24)
        request("/api/users", 200, key, {"username": "viewer", "apiKey": other})
        pid = json.loads(request("/api/projects", 200, key, {"name": "tls"}))["data"]["projectId"]
        request(f"/api/projects/{pid}", 403, other)
        run = json.loads(request("/api/runs", 200, key, {"projectId": pid, "stage": "MARKET"}))["data"]["runNo"]
        d = data / "runs" / run / "media"
        d.mkdir(parents=True, exist_ok=True)
        (d / "film.mp4").write_bytes(b"12345678")
        path = f"/api/runs/{run}/preview/film.mp4"
        request(path, 403, other)
        assert request(path, 206, key, headers={"Range": "bytes=0-3"}) == b"1234"
        compose("up", "-d", "--force-recreate", "control-plane", "nginx")
        https_port = port(443)
        ready()
        request(f"/api/projects/{pid}", 200, key)
        print("PASS: TLS, authentication, ownership, range and persistence")
    finally:
        compose("down", "--volumes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    (ROOT / "tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as folder:
        check(Path(folder), parser.parse_args().run)
