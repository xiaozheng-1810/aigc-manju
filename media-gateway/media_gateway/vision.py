"""视觉度量：YuNet 检脸 + SFace 128 维余弦（R4-4/R4-5）。

- 检不出脸 → UNVERIFIED（无法验证），绝不假通过；
- 余弦低于阈值 → 走 VLM 结构化复核（mock 为确定性结论）；
- 模型文件在 data/models/（gitignore，scripts/fetch-models.ps1 可复现下载）。
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "data" / "models"
FACES = Path(__file__).resolve().parents[1] / "assets" / "faces"
COS_THRESHOLD = 0.363          # SFace 同人余弦阈值（opencv_zoo 口径）
VLM_SAME_FLOOR = 0.25          # mock VLM：余弦高于此值判「同人低置信」，否则 MISMATCH


def vlm_review(frame_path: Path, ref_path: Path | None, cos: float) -> tuple[str, bool]:
    """低分复核：HUANMU_VLM=real 且有 DEEPSEEK_API_KEY 时调视觉模型（DeepSeek-V4.1-Flash）；
    否则走 mock 确定性结论。真调用失败 → 保守判 MISMATCH（fail-closed，不假通过）。

    返回 (verdict, passed)；verdict ∈ SAME_LOW_CONF / MISMATCH。
    """
    if os.environ.get("HUANMU_VLM") == "real" and os.environ.get("DEEPSEEK_API_KEY"):
        try:
            verdict = _vlm_real(frame_path, ref_path)
            if verdict in ("SAME", "SAME_LOW_CONF"):
                return "SAME_LOW_CONF", True
            return "MISMATCH", False
        except Exception:  # noqa: BLE001 - 真调用异常一律保守判不一致
            return "MISMATCH", False
    same = cos >= VLM_SAME_FLOOR
    return ("SAME_LOW_CONF" if same else "MISMATCH"), same


def _vlm_real(frame_path: Path, ref_path: Path | None) -> str:
    """DeepSeek 视觉（OpenAI 兼容 chat/completions，image_url data URI），只判同人/不同人。"""
    import urllib.request
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    base = (os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com").rstrip("/")
    model = os.environ.get("HUANMU_VLM_MODEL", "deepseek-flash")
    def _img(p: Path) -> str:
        return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
    content: list[dict] = [{"type": "text", "text": "判断这两张图里的人物是否为同一人，只回一个 JSON：{\"verdict\":\"SAME\"或\"DIFFERENT\"}"}]
    if ref_path is not None and Path(ref_path).is_file():
        content.append({"type": "image_url", "image_url": {"url": _img(Path(ref_path))}})
    content.append({"type": "image_url", "image_url": {"url": _img(frame_path)}})
    body = {"model": model, "messages": [{"role": "user", "content": content}],
            "response_format": {"type": "json_object"}, "temperature": 0}
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=60) as r:
        resp = json.loads(r.read().decode("utf-8"))
    text = resp["choices"][0]["message"].get("content") or ""
    return json.loads(text).get("verdict", "DIFFERENT")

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


def all_faces(img, max_faces: int = 8) -> list:
    """P10 多人帧：返回全部检出人脸（按置信度排序），最多 max_faces 张。"""
    h, w = img.shape[:2]
    detector().setInputSize((w, h))
    _, faces = detector().detect(img)
    if faces is None or len(faces) == 0:
        return []
    out = sorted(faces, key=lambda f: float(f[-1]) if len(f) > 4 else 0.0, reverse=True)
    return out[:max_faces]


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
            # 低分复核：HUANMU_VLM=real 走真视觉模型，否则 mock 确定性结论
            verdict, passed = vlm_review(frame_path, ref, cos)
            status = "PASS" if passed else "FAIL"
        out.append({"anchor": anchor, "faceFound": True, "cosSim": round(cos, 4),
                    "vlmVerdict": verdict, "passed": passed, "status": status,
                    "reason": None if passed else "换脸嫌疑：余弦低于阈值且复核不一致"})
    return out


def check_multi_face(frame_path: Path, refs: dict[str, Path], expected: list[str] | None = None) -> list[dict]:
    """P10 多人帧逐脸关联：检出帧内全部人脸，为每个锚点找本帧最佳匹配脸（余弦最大）。

    expected 为分镜声明的在场角色；未声明却出现的人脸 → 额外人脸标红（extraFace）。
    返回逐锚点结果，形状与 check_identity 对齐并附 faceCount / bestFaceIndex。
    """
    img = cv2.imread(str(frame_path))
    if img is None:
        return [{"anchor": a, "faceFound": False, "cosSim": None, "vlmVerdict": None,
                 "passed": False, "status": "UNVERIFIED", "faceCount": 0,
                 "bestFaceIndex": None, "reason": "无法验证：首帧文件缺失"} for a in refs]
    faces = all_faces(img)
    expected = expected or list(refs.keys())
    out = []
    for anchor, ref in refs.items():
        rimg = cv2.imread(str(ref))
        rface = largest_face(rimg) if rimg is not None else None
        if not faces:
            out.append({"anchor": anchor, "faceFound": False, "cosSim": None, "vlmVerdict": None,
                        "passed": False, "status": "UNVERIFIED", "faceCount": 0,
                        "bestFaceIndex": None, "reason": "无法验证：首帧未检出人脸，不得假通过"})
            continue
        if rface is None:
            out.append({"anchor": anchor, "faceFound": True, "cosSim": None, "vlmVerdict": None,
                        "passed": False, "status": "UNVERIFIED", "faceCount": len(faces),
                        "bestFaceIndex": None, "reason": f"无法验证：锚点 {anchor} 参考图未检出人脸"})
            continue
        ref_emb = embed(rimg, rface)
        best_idx, best_cos = None, -2.0
        for i, f in enumerate(faces):
            c = cosine(embed(img, f), ref_emb)
            if c > best_cos:
                best_cos, best_idx = c, i
        cos = best_cos
        verdict, passed = None, cos >= COS_THRESHOLD
        status = "PASS" if passed else "FAIL"
        if not passed:
            verdict, passed = vlm_review(frame_path, ref, cos)
            status = "PASS" if passed else "FAIL"
        out.append({"anchor": anchor, "faceFound": True, "cosSim": round(cos, 4),
                    "vlmVerdict": verdict, "passed": passed, "status": status,
                    "faceCount": len(faces), "bestFaceIndex": best_idx,
                    "reason": None if passed else "多人帧：该锚点与帧内最佳脸余弦低且复核不一致"})
    extra = len(faces) - len([a for a in expected if a in refs])
    for r in out:
        r["extraFaces"] = max(0, extra)
    return out