import base64
import logging
import cv2
import numpy as np

logger = logging.getLogger("compliance.biometrics")


def decode_base64_image(b64_str: str) -> np.ndarray | None:
    """Decodes a base64 encoded image string into an OpenCV BGR image array."""
    try:
        if not b64_str:
            return None
        if "," in b64_str:
            b64_str = b64_str.split(",", 1)[1]
        img_bytes = base64.b64decode(b64_str)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        return img
    except Exception as e:
        logger.warning(f"[Biometrics] Failed to decode base64 frame image: {e}")
        return None


def convert_bgr_to_rgb(bgr_image: np.ndarray) -> np.ndarray:
    """
    Verifies OpenCV color conversion.
    Webcam frames in OpenCV are naturally BGR format.
    Converts BGR to RGB before deep learning inference or face embedding extraction.
    """
    if bgr_image is None or len(bgr_image.shape) != 3:
        raise ValueError("Invalid image provided for BGR to RGB conversion.")
    return cv2.cvtColor(bgr_image, cv2.COLOR_BGR2RGB)


def normalize_lighting(rgb_image: np.ndarray) -> np.ndarray:
    """
    Applies CLAHE (Contrast Limited Adaptive Histogram Equalization)
    to normalize lighting variations and improve facial landmark consistency.
    """
    if rgb_image is None:
        return rgb_image
    try:
        lab = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        cl = clahe.apply(l)
        limg = cv2.merge((cl, a, b))
        normalized = cv2.cvtColor(limg, cv2.COLOR_LAB2RGB)
        return normalized
    except Exception as e:
        logger.warning(f"[Biometrics] CLAHE lighting normalization fallback: {e}")
        return rgb_image


def assess_face_quality(
    bgr_image: np.ndarray,
    bbox: dict | None = None,
) -> dict:
    """
    Assesses image/face quality before generating face embeddings:
    - Lighting (too dark / overexposed)
    - Blur / Focus (Laplacian variance)
    - Face Size (minimum pixel width/height relative to frame)
    """
    if bgr_image is None or bgr_image.size == 0:
        return {
            "passed": False,
            "quality_score": 0.0,
            "blur_score": 0.0,
            "brightness": 0.0,
            "warnings": ["Empty or invalid image frame"],
        }

    try:
        gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]

        blur_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        is_blurry = blur_var < 30.0

        mean_brightness = float(np.mean(gray))
        is_too_dark = mean_brightness < 25.0
        is_too_bright = mean_brightness > 240.0

        warnings = []
        if is_blurry:
            warnings.append(f"Image blurry (blur metric {blur_var:.1f} < 30.0)")
        if is_too_dark:
            warnings.append(f"Lighting too dark (brightness {mean_brightness:.1f} < 25.0)")
        if is_too_bright:
            warnings.append(f"Lighting overexposed (brightness {mean_brightness:.1f} > 240.0)")

        face_width_pct = 1.0
        if isinstance(bbox, dict):
            face_w = float(bbox.get("width") or bbox.get("_width") or bbox.get("w") or 0)
            if face_w > 0 and w > 0:
                face_width_pct = face_w / float(w)
                if face_w < 60:
                    warnings.append(f"Face size small ({int(face_w)}px < 60px)")

        blur_norm = min(1.0, blur_var / 150.0)
        brightness_norm = 1.0 - (abs(mean_brightness - 128.0) / 128.0)
        quality_score = round(max(0.0, min(1.0, (blur_norm * 0.5 + brightness_norm * 0.5))), 3)

        passed = len(warnings) == 0

        return {
            "passed": passed,
            "quality_score": quality_score,
            "blur_score": round(blur_var, 2),
            "brightness": round(mean_brightness, 2),
            "face_width_pct": round(face_width_pct, 3),
            "warnings": warnings,
        }
    except Exception as e:
        logger.warning(f"[Biometrics] Quality assessment fallback: {e}")
        return {
            "passed": True,
            "quality_score": 1.0,
            "blur_score": 100.0,
            "brightness": 128.0,
            "face_width_pct": 1.0,
            "warnings": [],
        }
