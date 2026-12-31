"""P10 多人帧逐脸关联：合成双人帧，各锚点应匹配到自己的脸。"""

from __future__ import annotations

import cv2
import numpy as np

from media_gateway import vision


def _composite():
    a = cv2.imread(str(vision.FACES / "chr_shenqingwu.jpg"))
    b = cv2.imread(str(vision.FACES / "chr_zhaoheng.png"))
    h = 360
    a2 = cv2.resize(a, (int(a.shape[1] * h / a.shape[0]), h))
    b2 = cv2.resize(b, (int(b.shape[1] * h / b.shape[0]), h))
    return np.hstack([a2, b2])


def test_multi_face_associates_each_anchor(tmp_path):
    frame = tmp_path / "two.png"
    cv2.imwrite(str(frame), _composite())
    refs = {"@CHR_沈青梧": vision.FACES / "chr_shenqingwu.jpg",
            "@CHR_赵衡": vision.FACES / "chr_zhaoheng.png"}
    rows = vision.check_multi_face(frame, refs, expected=list(refs))
    by = {r["anchor"]: r for r in rows}
    assert all(r["faceCount"] >= 2 for r in rows)
    assert by["@CHR_沈青梧"]["passed"] and by["@CHR_沈青梧"]["cosSim"] > vision.COS_THRESHOLD
    assert by["@CHR_赵衡"]["passed"] and by["@CHR_赵衡"]["cosSim"] > vision.COS_THRESHOLD
    # 两人应匹配到帧内不同的脸
    assert by["@CHR_沈青梧"]["bestFaceIndex"] != by["@CHR_赵衡"]["bestFaceIndex"]


def test_multi_face_swap_detected(tmp_path):
    # 帧里只有赵衡的脸，却要求沈青梧在场 → 沈青梧与最佳脸余弦低 → FAIL
    a = cv2.imread(str(vision.FACES / "chr_zhaoheng.png"))
    frame = tmp_path / "zhao.png"
    cv2.imwrite(str(frame), a)
    refs = {"@CHR_沈青梧": vision.FACES / "chr_shenqingwu.jpg"}
    rows = vision.check_multi_face(frame, refs, expected=["@CHR_沈青梧", "@CHR_赵衡"])
    assert rows[0]["status"] == "FAIL" and not rows[0]["passed"]


def test_multi_face_no_face_unverified(tmp_path):
    frame = tmp_path / "blank.png"
    cv2.imwrite(str(frame), np.full((360, 640, 3), 40, dtype=np.uint8))
    rows = vision.check_multi_face(frame, {"@CHR_沈青梧": vision.FACES / "chr_shenqingwu.jpg"})
    assert rows[0]["status"] == "UNVERIFIED" and not rows[0]["passed"] and rows[0]["faceCount"] == 0
