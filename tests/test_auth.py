import pytest
from app.services.auth import auth
from app.services.history import storage


def test_password_strength_validation():
    # Weak password - length
    valid, msg = auth.validate_password_strength("Short1!")
    assert not valid
    assert "8 characters" in msg

    # Weak password - no uppercase
    valid, msg = auth.validate_password_strength("weakpassword1!")
    assert not valid
    assert "uppercase" in msg

    # Weak password - no special char
    valid, msg = auth.validate_password_strength("WeakPassword123")
    assert not valid
    assert "special character" in msg

    # Valid strong password
    valid, msg = auth.validate_password_strength("StrongP@ssw0rd")
    assert valid
    assert "meets all" in msg


def test_user_registration_and_authentication(tmp_path):
    import time
    ts = int(time.time() * 1000)
    uname = f"testuser_{ts}"
    email = f"testuser_{ts}@example.com"
    # Register user
    user = auth.register_user(uname, email, "StrongP@ss123")
    assert user["username"] == uname

    # Authenticate with correct password
    authed = auth.authenticate_user(uname, "StrongP@ss123")
    assert authed is not None
    assert authed["email"] == email

    # Authenticate with incorrect password
    failed = auth.authenticate_user(uname, "WrongPassword123")
    assert failed is None


def test_multi_tenant_data_isolation():
    import time
    ts = int(time.time() * 1000)
    u1_name = f"tenant1_{ts}"
    u2_name = f"tenant2_{ts}"
    u1 = auth.register_user(u1_name, f"{u1_name}@tenant.com", "TenantP@ss123")
    u2 = auth.register_user(u2_name, f"{u2_name}@tenant.com", "TenantP@ss123")

    # Save run for User 1
    run1_id = storage.save_run(
        filename=f"user1_policy_{ts}.pdf",
        frameworks="iso27001",
        llm_provider="ollama",
        retrieval_method="embeddings",
        response={"reports": {"iso27001": {"compliance_score_percent": 85.0}}},
        user_id=u1["user_id"],
    )

    # Save run for User 2
    run2_id = storage.save_run(
        filename=f"user2_policy_{ts}.pdf",
        frameworks="dpdp",
        llm_provider="ollama",
        retrieval_method="embeddings",
        response={"reports": {"dpdp": {"compliance_score_percent": 60.0}}},
        user_id=u2["user_id"],
    )

    # List runs for User 1
    runs_u1 = storage.list_runs(user_id=u1["user_id"])
    filenames_u1 = [r["filename"] for r in runs_u1]
    assert f"user1_policy_{ts}.pdf" in filenames_u1

    # List runs for User 2
    runs_u2 = storage.list_runs(user_id=u2["user_id"])
    filenames_u2 = [r["filename"] for r in runs_u2]
    assert f"user2_policy_{ts}.pdf" in filenames_u2
    assert f"user1_policy_{ts}.pdf" not in filenames_u2


def test_face_enrollment_then_verification(monkeypatch):
    import time
    ts = int(time.time() * 1000)
    uname = f"faceuser_{ts}"
    user = auth.register_user(uname, f"{uname}@example.com", "FaceP@ss123")

    # No descriptor on file yet -> the first scan enrolls it, not "verifies" it.
    descriptor_a = [0.1 if i % 2 == 0 else -0.1 for i in range(auth.FACE_DESCRIPTOR_LENGTH)]
    first = auth.verify_or_enroll_face(user["user_id"], descriptor_a)
    assert first["match"] is True
    assert first["enrolled_now"] is True
    assert first["distance"] is None

    # The same face scanned again matches the now-enrolled descriptor.
    second = auth.verify_or_enroll_face(user["user_id"], descriptor_a)
    assert second["match"] is True
    assert second["enrolled_now"] is False
    assert second["distance"] == 0.0

    # A clearly different face is rejected.
    descriptor_b = [-0.1 if i % 2 == 0 else 0.1 for i in range(auth.FACE_DESCRIPTOR_LENGTH)]
    third = auth.verify_or_enroll_face(user["user_id"], descriptor_b)
    assert third["match"] is False
    assert third["enrolled_now"] is False
    assert third["distance"] > auth.FACE_MATCH_THRESHOLD


def test_face_descriptor_wrong_length_is_rejected():
    import time
    ts = int(time.time() * 1000)
    uname = f"faceuser_badlen_{ts}"
    user = auth.register_user(uname, f"{uname}@example.com", "FaceP@ss123")

    with pytest.raises(ValueError):
        auth.verify_or_enroll_face(user["user_id"], [0.1] * 50)


def test_face_verification_is_isolated_per_account():
    """One account's enrolled face must never verify a login for a different account."""
    import time
    ts = int(time.time() * 1000)
    u1 = auth.register_user(f"faceuser1_{ts}", f"faceuser1_{ts}@example.com", "FaceP@ss123")
    u2 = auth.register_user(f"faceuser2_{ts}", f"faceuser2_{ts}@example.com", "FaceP@ss123")

    descriptor_1 = [0.2 if i < 64 else -0.2 for i in range(auth.FACE_DESCRIPTOR_LENGTH)]
    descriptor_2 = [-0.2 if i < 64 else 0.2 for i in range(auth.FACE_DESCRIPTOR_LENGTH)]
    auth.verify_or_enroll_face(u1["user_id"], descriptor_1)  # enrolls u1's own face
    auth.verify_or_enroll_face(u2["user_id"], descriptor_2)  # enrolls u2's own, distinct face

    # u1's face must not pass as u2.
    cross_check = auth.verify_or_enroll_face(u2["user_id"], descriptor_1)
    assert cross_check["match"] is False


def test_reset_face_descriptor():
    import time
    ts = int(time.time() * 1000)
    uname = f"resetuser_{ts}"
    user = auth.register_user(uname, f"{uname}@example.com", "FaceP@ss123")

    desc = [0.1] * auth.FACE_DESCRIPTOR_LENGTH
    auth.verify_or_enroll_face(user["user_id"], desc)
    assert auth.get_face_descriptor(user["user_id"]) is not None

    auth.reset_face_descriptor(user["user_id"])
    assert auth.get_face_descriptor(user["user_id"]) is None
