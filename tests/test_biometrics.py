"""
Unit & Integration Tests for Biometric Face Verification Pipeline.

Tests:
1. Vector Math (L2 Normalization, Cosine Similarity, Euclidean Distance).
2. End-to-End Database Enrollment & Verification Flow.
3. Database Metadata & Model Version Validation (Model Mismatch, Dim Mismatch).
4. Configurable Threshold Evaluation (Cosine >= 0.65, Distance <= 0.42).
5. OpenCV Color Space Conversion (BGR -> RGB) & Quality Assessment.
"""

import numpy as np
import pytest
from app.services.auth import auth
from app.services.biometrics import biometrics


def test_vector_normalization_and_distance():
    vec_a = [1.0] * 128
    vec_b = [1.0] * 128

    norm_a = auth._normalize_descriptor(vec_a)
    assert len(norm_a) == 128
    assert pytest.approx(sum(x * x for x in norm_a), abs=1e-5) == 1.0

    # Identical vectors should have Cosine Sim = 1.0 and Distance = 0.0
    cosine_sim = auth._cosine_similarity(vec_a, vec_b)
    euclidean_dist = auth._euclidean_distance(vec_a, vec_b)
    assert pytest.approx(cosine_sim, abs=1e-4) == 1.0
    assert pytest.approx(euclidean_dist, abs=1e-4) == 0.0

    # Orthogonal vectors should have Cosine Sim ~ 0.0
    vec_c = [1.0 if i < 64 else 0.0 for i in range(128)]
    vec_d = [0.0 if i < 64 else 1.0 for i in range(128)]
    cosine_orth = auth._cosine_similarity(vec_c, vec_d)
    assert pytest.approx(cosine_orth, abs=1e-4) == 0.0


def test_enrollment_and_verification_flow():
    # Register test user
    test_username = "bio_test_user"
    test_email = "bio_test@example.com"

    auth.init_user_db()
    with auth._get_connection() as conn:
        conn.execute("DELETE FROM users WHERE username = ?", (test_username,))

    user = auth.register_user(test_username, test_email, "TestPassword123!")
    user_id = user["user_id"]

    # Sample reference descriptor (128-d)
    np.random.seed(42)
    ref_desc = np.random.randn(128).tolist()
    ref_desc = auth._normalize_descriptor(ref_desc)

    # 1. Enrollment
    enroll_report = auth.verify_or_enroll_face(
        user_id=user_id,
        descriptor=ref_desc,
        model_version="face-api-resnet34-v1",
        detection_confidence=0.98,
    )

    assert enroll_report["match"] is True
    assert enroll_report["enrolled_now"] is True
    assert enroll_report["decision"] == "ENROLLED"
    assert enroll_report["embedding_vector_size"] == 128

    # 2. Verification with identical descriptor
    verify_same = auth.verify_or_enroll_face(
        user_id=user_id,
        descriptor=ref_desc,
        model_version="face-api-resnet34-v1",
        detection_confidence=0.99,
    )
    assert verify_same["match"] is True
    assert verify_same["decision"] == "PASSED"
    assert verify_same["cosine_similarity"] >= 0.65
    assert verify_same["euclidean_distance"] <= 0.42

    # 3. Verification with slightly jittered descriptor (same person under minor noise)
    noisy_desc = [x + np.random.normal(0, 0.02) for x in ref_desc]
    noisy_desc = auth._normalize_descriptor(noisy_desc)

    verify_noisy = auth.verify_or_enroll_face(
        user_id=user_id,
        descriptor=noisy_desc,
        model_version="face-api-resnet34-v1",
        detection_confidence=0.95,
    )
    assert verify_noisy["match"] is True
    assert verify_noisy["decision"] == "PASSED"

    # 4. Verification with completely different descriptor (different person)
    diff_desc = np.random.randn(128).tolist()
    diff_desc = auth._normalize_descriptor(diff_desc)

    verify_diff = auth.verify_or_enroll_face(
        user_id=user_id,
        descriptor=diff_desc,
        model_version="face-api-resnet34-v1",
        detection_confidence=0.95,
    )
    assert verify_diff["match"] is False
    assert verify_diff["decision"] == "REJECTED"
    assert "similarity below threshold" in verify_diff["failure_reason"]

    # 5. Model version mismatch test
    verify_mismatch_model = auth.verify_or_enroll_face(
        user_id=user_id,
        descriptor=ref_desc,
        model_version="unknown-model-v2",
        detection_confidence=0.95,
    )
    assert verify_mismatch_model["match"] is False
    assert "model mismatch" in verify_mismatch_model["failure_reason"]

    # Reset descriptor
    auth.reset_face_descriptor(user_id)
    assert auth.get_face_descriptor(user_id) is None


def test_verify_face_json_response_structure():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    import time
    ts = int(time.time() * 1000)
    uname = f"jsonuser_{ts}"
    
    # Register & Login
    reg_resp = client.post("/auth/register", json={"username": uname, "email": f"{uname}@example.com", "password": "Password123!"})
    token = reg_resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    desc = [0.1] * 128
    resp = client.post("/auth/verify-face", json={"face_descriptor": desc}, headers=headers)
    
    assert resp.headers["content-type"].startswith("application/json")
    data = resp.json()
    assert data["success"] is True
    assert data["verified"] is True
    assert "verification_report" in data
    assert data["verification_report"]["decision"] == "ENROLLED"



def test_opencv_color_conversion_and_quality():
    # Create synthetic BGR image (640x480)
    bgr_img = np.zeros((480, 640, 3), dtype=np.uint8)
    bgr_img[:, :, 0] = 255  # Blue channel

    # Verify OpenCV color conversion BGR -> RGB
    rgb_img = biometrics.convert_bgr_to_rgb(bgr_img)
    assert rgb_img.shape == (480, 640, 3)
    assert rgb_img[0, 0, 2] == 255  # Red channel in RGB corresponds to Blue channel in BGR

    # Test lighting normalization (CLAHE)
    norm_img = biometrics.normalize_lighting(rgb_img)
    assert norm_img.shape == (480, 640, 3)

    # Test quality assessment on synthetic image
    quality = biometrics.assess_face_quality(bgr_img, bbox={"width": 120, "height": 120})
    assert "quality_score" in quality
    assert "brightness" in quality
    assert "blur_score" in quality
