import io

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
client = TestClient(app)


def test_health_check():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "iso27001" in data["controls_loaded"]
    assert "dpdp" in data["controls_loaded"]


def test_analyze_rejects_oversized_upload():
    oversized = io.BytesIO(b"x" * (settings.MAX_UPLOAD_BYTES + 1))
    response = client.post("/analyze", files=[("files", ("big.txt", oversized, "text/plain"))])
    assert response.status_code == 400
    assert "too large" in response.json()["detail"].lower()


def test_analyze_rejects_unsupported_file_type():
    response = client.post(
        "/analyze",
        files=[("files", ("policy.exe", io.BytesIO(b"whatever"), "application/octet-stream"))],
    )
    assert response.status_code == 400
    assert "unsupported file type" in response.json()["detail"].lower()


def test_analyze_rejects_unknown_framework():
    response = client.post(
        "/analyze?frameworks=gdpr",
        files=[("files", ("policy.txt", io.BytesIO(b"hello"), "text/plain"))],
    )
    assert response.status_code == 400
    assert "unknown framework" in response.json()["detail"].lower()


def test_history_returns_404_for_missing_run():
    response = client.get("/history/999999999")
    assert response.status_code == 404


def test_analyze_rejects_no_files():
    response = client.post("/analyze", files=[])
    assert response.status_code == 422  # FastAPI's own required-field validation


def test_analyze_rejects_unsupported_type_among_multiple_files():
    response = client.post(
        "/analyze",
        files=[
            ("files", ("policy.txt", io.BytesIO(b"hello"), "text/plain")),
            ("files", ("virus.exe", io.BytesIO(b"whatever"), "application/octet-stream")),
        ],
    )
    assert response.status_code == 400
    assert "unsupported file type" in response.json()["detail"].lower()
    assert "virus.exe" in response.json()["detail"]


def _register_and_login(username):
    client.post(
        "/auth/register",
        json={"username": username, "email": f"{username}@example.com", "password": "FaceP@ss123"},
    )
    login_resp = client.post(
        "/auth/login", json={"username_or_email": username, "password": "FaceP@ss123"}
    )
    return login_resp.json()["pre_auth_token"]


def test_verify_face_rejects_missing_descriptor():
    import time
    token = _register_and_login(f"noDescriptorUser{int(time.time() * 1000)}")
    response = client.post(
        "/auth/verify-face",
        json={},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 400
    assert "no face descriptor" in response.json()["detail"].lower()


def test_verify_face_enrolls_then_rejects_a_different_face():
    import time
    token = _register_and_login(f"enrollUser{int(time.time() * 1000)}")
    headers = {"Authorization": f"Bearer {token}"}

    desc1 = [0.15 if i % 2 == 0 else -0.15 for i in range(128)]
    desc2 = [-0.15 if i % 2 == 0 else 0.15 for i in range(128)]

    enroll_resp = client.post(
        "/auth/verify-face",
        json={"face_descriptor": desc1},
        headers=headers,
    )
    assert enroll_resp.status_code == 200
    assert enroll_resp.json()["enrolled_now"] is True

    same_face_resp = client.post(
        "/auth/verify-face",
        json={"face_descriptor": desc1},
        headers=headers,
    )
    assert same_face_resp.status_code == 200
    assert same_face_resp.json()["enrolled_now"] is False

    different_face_resp = client.post(
        "/auth/verify-face",
        json={"face_descriptor": desc2},
        headers=headers,
    )
    assert different_face_resp.status_code == 401
    assert "does not match" in different_face_resp.json()["detail"].lower()


def test_verify_face_requires_valid_session():
    response = client.post(
        "/auth/verify-face",
        json={"face_descriptor": [0.1] * 128},
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert response.status_code == 401


def test_reset_face_endpoint():
    import time
    token = _register_and_login(f"resetEndpointUser{int(time.time() * 1000)}")
    headers = {"Authorization": f"Bearer {token}"}

    # Enroll initial face
    client.post("/auth/verify-face", json={"face_descriptor": [0.2] * 128}, headers=headers)

    # Call reset endpoint
    reset_resp = client.post("/auth/reset-face", headers=headers)
    assert reset_resp.status_code == 200
    assert reset_resp.json()["status"] == "ok"

    # Verify that next scan is treated as a new enrollment (enrolled_now is True)
    re_enroll_resp = client.post("/auth/verify-face", json={"face_descriptor": [0.5] * 128}, headers=headers)
    assert re_enroll_resp.status_code == 200
    assert re_enroll_resp.json()["enrolled_now"] is True
