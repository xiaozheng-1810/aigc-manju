"""P11 sampleFps：从镜头视频按帧率抽帧逐帧身份度量（任一帧 FAIL 即 FAIL）。"""

from __future__ import annotations

import cv2

from fastapi.testclient import TestClient

from media_gateway import common, vision
from media_gateway.app import app


def _video_from_face(path, frames=4):
    img = cv2.imread(str(vision.FACES / "chr_shenqingwu.jpg"))
    h, w = img.shape[:2]
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 4, (w, h))
    for _ in range(frames * 4):
        vw.write(img)
    vw.release()


def test_sample_fps_extracts_frames_and_measures(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    d = common.run_dir("RFPS-1")
    _video_from_face(d / "shot1.mp4")
    c = TestClient(app)
    r = c.post("/media/identity", json={
        "runNo": "RFPS-1", "shotNo": 1, "anchors": ["@CHR_沈青梧"],
        "sampleFps": 1,
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["frames"] >= 1 and "perFrame" in body
    assert body["results"][0]["passed"] is True


def test_sample_fps_missing_video_falls_back_to_frame(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    common.run_dir("RFPS-2")
    c = TestClient(app)
    r = c.post("/media/identity", json={
        "runNo": "RFPS-2", "shotNo": 1, "anchors": ["@CHR_沈青梧"], "sampleFps": 2,
    })
    assert r.status_code == 200
    assert r.json()["results"][0]["status"] == "UNVERIFIED"
