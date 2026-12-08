"""R4 视觉度量测试：真实余弦 / 换脸标红 / 无脸无法验证（不假通过）。"""

import cv2
import numpy as np

from media_gateway import vision


def _img(name):
    return cv2.imread(str(vision.FACES / name))


def test_embedding_dim_and_self_cos():
    img = _img("chr_shenqingwu.jpg")
    f = vision.largest_face(img)
    assert f is not None
    e = vision.embed(img, f)
    assert e.shape == (128,)
    assert vision.cosine(e, e) > 0.99


def test_cross_person_cos_low():
    a, b = _img("chr_shenqingwu.jpg"), _img("chr_zhaoheng.png")
    cos = vision.cosine(vision.embed(a, vision.largest_face(a)),
                        vision.embed(b, vision.largest_face(b)))
    assert cos < vision.VLM_SAME_FLOOR


def test_identity_pass_real_cos(tmp_path):
    frame = tmp_path / "frame.png"
    cv2.imwrite(str(frame), _img("chr_shenqingwu.jpg"))
    refs = {"@CHR_沈青梧": vision.FACES / "chr_shenqingwu.jpg"}
    r = vision.check_identity(frame, refs)[0]
    assert r["faceFound"] and r["passed"] and r["status"] == "PASS"
    assert r["cosSim"] > vision.COS_THRESHOLD


def test_swap_fixture_red(tmp_path):
    frame = tmp_path / "frame.png"
    cv2.imwrite(str(frame), _img("chr_zhaoheng.png"))   # 换脸：贴了赵衡的脸
    refs = {"@CHR_沈青梧": vision.FACES / "chr_shenqingwu.jpg"}
    r = vision.check_identity(frame, refs)[0]
    assert r["faceFound"] and not r["passed"] and r["status"] == "FAIL"
    assert r["vlmVerdict"] == "MISMATCH"
    assert r["cosSim"] < vision.COS_THRESHOLD


def test_no_face_unverified_not_pass(tmp_path):
    frame = tmp_path / "blank.png"
    cv2.imwrite(str(frame), np.full((360, 640, 3), 40, dtype=np.uint8))
    refs = {"@CHR_沈青梧": vision.FACES / "chr_shenqingwu.jpg"}
    r = vision.check_identity(frame, refs)[0]
    assert not r["faceFound"] and not r["passed"]
    assert r["status"] == "UNVERIFIED" and r["cosSim"] is None


def test_missing_frame_unverified(tmp_path):
    refs = {"@CHR_沈青梧": vision.FACES / "chr_shenqingwu.jpg"}
    r = vision.check_identity(tmp_path / "nope.png", refs)[0]
    assert r["status"] == "UNVERIFIED" and not r["passed"]


def test_missing_ref_face_unverified(tmp_path):
    frame = tmp_path / "frame.png"
    cv2.imwrite(str(frame), _img("chr_shenqingwu.jpg"))
    blank = tmp_path / "blank.png"
    cv2.imwrite(str(blank), np.full((360, 640, 3), 40, dtype=np.uint8))
    r = vision.check_identity(frame, {"@CHR_沈青梧": blank})[0]
    assert r["status"] == "UNVERIFIED" and not r["passed"]