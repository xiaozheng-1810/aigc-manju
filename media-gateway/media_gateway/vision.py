"""视觉度量：YuNet 检脸 + SFace 128 维余弦（R4-4/R4-5）。

- 检不出脸 → UNVERIFIED（无法验证），绝不假通过；
- 余弦低于阈值 → 走 VLM 结构化复核（mock 为确定性结论）；
- 模型文件在 data/models/（gitignore，scripts/fetch-models.ps1 可复现下载）。
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "data" / "models"
FACES = Path(__file__).resolve().parents[1] / "assets" / "faces"
COS_THRESHOLD = 0.363          # SFace 同人余弦阈值（opencv_zoo 口径）
VLM_SAME_FLOOR = 0.25          # mock VLM：余弦高于此值判「同人低置信」，否则 MISMATCH

# 锚点 → 开源测试人脸（mock 首帧贴脸用；换脸 fixture 靠错贴别的锚点的脸）
ANCHOR_FACE = {
    "@CHR_沈青梧": "chr_shenqingwu.jpg",
    "@CHR_赵衡": "chr_zhaoheng.png",
    "@CHR_长老": "chr_zhanglao.png",
}

_det = None
_rec = None


def detector():
    global _det
    if _det is None:
        _det = cv2.FaceDetectorYN_create(
            str(MODELS / "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.7, 0.3, 5000)
    return _det


def recognizer():
    global _rec
    if _rec is None:
        _rec = cv2.FaceRecognizerSF_create(
            str(MODELS / "face_recognition_sface_2021dec.onnx"), "")
    return _rec


def face_file(anchor_code: str) -> Path | None:
    name = ANCHOR_FACE.get(anchor_code)
    return FACES / name if name else None


def largest_face(img):
    h, w = img.shape[:2]
    detector().setInputSize((w, h))
    _, faces = detector().detect(img)
    if faces is None or len(faces) == 0:
        return None
    return max(faces, key=lambda f: f[2] * f[3])


def embed(img, face) -> np.ndarray:
    aligned = recognizer().alignCrop(img, face)
    return recognizer().feature(aligned).flatten()


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def check_identity(frame_path: Path, refs: dict[str, Path]) -> list[dict]:
    """refs: anchorCode → 参考正脸图。返回逐锚点度量结果。"""
    img = cv2.imread(str(frame_path))
    if img is None:
        return [{"anchor": a, "faceFound": False, "cosSim": None,
                 "vlmVerdict": None, "passed": False, "status": "UNVERIFIED",
                 "reason": "无法验证：首帧文件缺失"} for a in refs]
    face = largest_face(img)
    out = []
    for anchor, ref in refs.items():
        if face is None:
            out.append({"anchor": anchor, "faceFound": False, "cosSim": None,
                        "vlmVerdict": None, "passed": False, "status": "UNVERIFIED",
                        "reason": "无法验证：首帧未检出人脸，不得假通过"})
            continue
        rimg = cv2.imread(str(ref))
        rface = largest_face(rimg) if rimg is not None else None
        if rface is None:
            out.append({"anchor": anchor, "faceFound": True, "cosSim": None,
                        "vlmVerdict": None, "passed": False, "status": "UNVERIFIED",
                        "reason": f"无法验证：锚点 {anchor} 参考图未检出人脸"})
            continue
        cos = cosine(embed(img, face), embed(rimg, rface))
        verdict, passed = None, cos >= COS_THRESHOLD
        status = "PASS" if passed else "FAIL"
        if not passed:
            # 低分复核：mock VLM 确定性结论（真实版换 VLM 结构化输出）
            same = cos >= VLM_SAME_FLOOR
            verdict = "SAME_LOW_CONF" if same else "MISMATCH"
            passed = same
            status = "PASS" if passed else "FAIL"
        out.append({"anchor": anchor, "faceFound": True, "cosSim": round(cos, 4),
                    "vlmVerdict": verdict, "passed": passed, "status": status,
                    "reason": None if passed else "换脸嫌疑：余弦低于阈值且复核不一致"})
    return out