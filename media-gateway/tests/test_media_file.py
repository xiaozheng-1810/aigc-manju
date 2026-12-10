"""T6 /media/file 只读产物端点：命中返回文件、越界/缺失 404（不烧积分不渲染）。"""
from __future__ import annotations

from fastapi.testclient import TestClient

from media_gateway import common
from media_gateway.app import app


def test_file_serves_and_guards(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    d = common.run_dir("RFILE-1")
    (d / "film.mp4").write_bytes(b"fake")
    c = TestClient(app)
    r = c.get("/media/file", params={"runNo": "RFILE-1", "name": "film.mp4"})
    assert r.status_code == 200 and r.content == b"fake"
    assert c.get("/media/file", params={"runNo": "RFILE-1", "name": "nope.mp4"}).status_code == 404
    assert c.get("/media/file", params={"runNo": "RFILE-1", "name": "../manju.db"}).status_code == 404