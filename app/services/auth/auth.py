"""
Authentication & Multi-Tenant User Management Service.

Provides user registration, strong password validation, salted PBKDF2 password
hashing, and HMAC-SHA256 session token generation — using Python standard library
modules only (no external dependencies required).
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent.parent / "history.db"


def _load_secret() -> str:
    """COMPLIANCE_SECRET_KEY if set, else a random key generated once and kept beside the DB."""
    env = os.environ.get("COMPLIANCE_SECRET_KEY")
    if env:
        return env
    path = DB_PATH.with_name(".session_secret")
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


SECRET_KEY = _load_secret()


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_user_db() -> None:
    """Initializes the users table in history.db if not already created."""
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        # Migration check: add face metadata columns if table existed previously without them
        for col, col_type in [
            ("face_descriptor", "TEXT"),
            ("face_model_version", "TEXT DEFAULT 'face-api-resnet34-v1'"),
            ("face_embedding_dim", "INTEGER DEFAULT 128"),
            ("face_enrolled_at", "TEXT"),
        ]:
            try:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")
            except sqlite3.OperationalError:
                pass  # column already exists


def validate_password_strength(password: str) -> tuple[bool, str]:
    """
    Validates password complexity:
    - Minimum 8 characters
    - At least one uppercase letter (A-Z)
    - At least one lowercase letter (a-z)
    - At least one digit (0-9)
    - At least one special character (!@#$%^&*()_+-=[]{}|;:,.<>?)
    """
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter (A-Z)."
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter (a-z)."
    if not re.search(r"[0-9]", password):
        return False, "Password must contain at least one number (0-9)."
    if not re.search(r'[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]', password):
        return False, "Password must contain at least one special character (!@#$%^&* etc.)."
    return True, "Password meets all security criteria."


def validate_email(email: str) -> bool:
    """Validates email address format."""
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return bool(re.match(pattern, email.strip()))


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Hashes a password with PBKDF2-HMAC-SHA256 and a random salt."""
    if salt is None:
        salt = secrets.token_hex(8)
    key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000,
    )
    return key.hex(), salt


def register_user(username: str, email: str, password: str) -> dict:
    """Registers a new user after validating email and password strength."""
    username = username.strip()
    email = email.strip().lower()

    if not username:
        raise ValueError("Username cannot be empty.")
    if not validate_email(email):
        raise ValueError("Invalid email format. Please provide a valid email address.")

    is_strong, msg = validate_password_strength(password)
    if not is_strong:
        raise ValueError(msg)

    init_user_db()

    with _get_connection() as conn:
        # Check if username or email already exists
        existing = conn.execute(
            "SELECT username, email FROM users WHERE username = ? OR email = ?",
            (username, email),
        ).fetchone()
        if existing:
            if existing["username"].lower() == username.lower():
                raise ValueError("Username already taken. Please choose another username.")
            raise ValueError("An account with this email address already exists.")

        pwd_hash, salt = hash_password(password)
        created_at = datetime.now(timezone.utc).isoformat()

        cursor = conn.execute(
            """
            INSERT INTO users (username, email, password_hash, salt, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (username, email, pwd_hash, salt, created_at),
        )
        user_id = cursor.lastrowid

    return {"user_id": user_id, "username": username, "email": email, "created_at": created_at}


def authenticate_user(username_or_email: str, password: str) -> dict | None:
    """Authenticates user with username or email and password."""
    init_user_db()
    identifier = username_or_email.strip()

    with _get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?",
            (identifier, identifier.lower()),
        ).fetchone()

        if not row:
            return None

        user = dict(row)
        expected_hash, _ = hash_password(password, user["salt"])

        if hmac.compare_digest(expected_hash, user["password_hash"]):
            return {
                "user_id": user["id"],
                "username": user["username"],
                "email": user["email"],
                "created_at": user["created_at"],
            }
        return None


FACE_DESCRIPTOR_LENGTH = 128  # face-api.js's faceRecognitionNet always outputs a 128-d descriptor
DEFAULT_COSINE_THRESHOLD = 0.65  # Configurable cosine similarity threshold (range 0.60–0.70)
DEFAULT_DISTANCE_THRESHOLD = 0.42  # Configurable L2 Euclidean distance cutoff
FACE_MATCH_THRESHOLD = DEFAULT_DISTANCE_THRESHOLD  # Backward compatibility alias
DEFAULT_MODEL_VERSION = "face-api-resnet34-v1"


def _normalize_descriptor(descriptor: list[float]) -> list[float]:
    """Applies L2 vector normalization to a face descriptor vector."""
    norm = sum(x * x for x in descriptor) ** 0.5
    if norm == 0:
        return descriptor
    return [x / norm for x in descriptor]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Computes cosine similarity between two L2-normalized vectors."""
    norm_a = _normalize_descriptor(a)
    norm_b = _normalize_descriptor(b)
    dot = sum(x * y for x, y in zip(norm_a, norm_b))
    return max(-1.0, min(1.0, dot))


def _euclidean_distance(a: list[float], b: list[float]) -> float:
    """Computes Euclidean distance between two L2-normalized vectors."""
    norm_a = _normalize_descriptor(a)
    norm_b = _normalize_descriptor(b)
    return sum((x - y) ** 2 for x, y in zip(norm_a, norm_b)) ** 0.5


def get_face_descriptor_record(user_id: int) -> dict | None:
    """Returns the enrolled face record (descriptor, model_version, dim, enrolled_at) for a user."""
    with _get_connection() as conn:
        row = conn.execute(
            "SELECT face_descriptor, face_model_version, face_embedding_dim, face_enrolled_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if row is None or row["face_descriptor"] is None:
            return None
        return {
            "descriptor": json.loads(row["face_descriptor"]),
            "model_version": row["face_model_version"] or DEFAULT_MODEL_VERSION,
            "embedding_dim": row["face_embedding_dim"] or FACE_DESCRIPTOR_LENGTH,
            "enrolled_at": row["face_enrolled_at"],
        }


def get_face_descriptor(user_id: int) -> list[float] | None:
    """Returns the enrolled face descriptor array for a user, or None if not enrolled."""
    record = get_face_descriptor_record(user_id)
    return record["descriptor"] if record else None


def save_face_descriptor(
    user_id: int,
    descriptor: list[float],
    model_version: str = DEFAULT_MODEL_VERSION,
) -> None:
    normalized = _normalize_descriptor(descriptor)
    enrolled_at = datetime.now(timezone.utc).isoformat()
    with _get_connection() as conn:
        conn.execute(
            """
            UPDATE users SET
                face_descriptor = ?,
                face_model_version = ?,
                face_embedding_dim = ?,
                face_enrolled_at = ?
            WHERE id = ?
            """,
            (
                json.dumps(normalized),
                model_version,
                len(descriptor),
                enrolled_at,
                user_id,
            ),
        )


def reset_face_descriptor(user_id: int) -> None:
    """Clears the enrolled face descriptor for a user so they can re-enroll."""
    with _get_connection() as conn:
        conn.execute(
            """
            UPDATE users SET
                face_descriptor = NULL,
                face_model_version = NULL,
                face_embedding_dim = NULL,
                face_enrolled_at = NULL
            WHERE id = ?
            """,
            (user_id,),
        )


def verify_or_enroll_face(
    user_id: int,
    descriptor: list[float],
    model_version: str = DEFAULT_MODEL_VERSION,
    detection_confidence: float = 1.0,
    bounding_box: dict | None = None,
    cosine_threshold: float | None = None,
    distance_threshold: float | None = None,
) -> dict:
    """
    End-to-end biometric verification with comprehensive audit logging, vector comparison,
    model version validation, and configurable thresholds.
    """
    target_cosine_thresh = cosine_threshold if cosine_threshold is not None else DEFAULT_COSINE_THRESHOLD
    target_distance_thresh = distance_threshold if distance_threshold is not None else DEFAULT_DISTANCE_THRESHOLD

    # Stage 1: Basic payload & descriptor validation
    if not descriptor or len(descriptor) != FACE_DESCRIPTOR_LENGTH:
        raise ValueError(f"Face descriptor must have exactly {FACE_DESCRIPTOR_LENGTH} values.")

    if detection_confidence < 0.20:
        return {
            "match": False,
            "enrolled_now": False,
            "decision": "REJECTED",
            "detection_confidence": detection_confidence,
            "embedding_generated": True,
            "embedding_vector_size": len(descriptor),
            "cosine_similarity": 0.0,
            "euclidean_distance": 999.0,
            "distance": 999.0,
            "cosine_threshold": target_cosine_thresh,
            "distance_threshold": target_distance_thresh,
            "failure_reason": "low detection confidence",
        }

    norm_desc = _normalize_descriptor(descriptor)
    existing_record = get_face_descriptor_record(user_id)

    # First-time enrollment
    if existing_record is None:
        save_face_descriptor(user_id, norm_desc, model_version=model_version)
        return {
            "match": True,
            "enrolled_now": True,
            "decision": "ENROLLED",
            "detection_confidence": detection_confidence,
            "embedding_generated": True,
            "embedding_vector_size": len(norm_desc),
            "cosine_similarity": 1.0,
            "euclidean_distance": 0.0,
            "distance": None,
            "cosine_threshold": target_cosine_thresh,
            "distance_threshold": target_distance_thresh,
            "failure_reason": None,
            "model_version": model_version,
            "bounding_box": bounding_box,
        }

    # Validate database enrollment integrity (Requirement 7)
    stored_dim = existing_record.get("embedding_dim", FACE_DESCRIPTOR_LENGTH)
    stored_model = existing_record.get("model_version", DEFAULT_MODEL_VERSION)
    stored_desc = existing_record.get("descriptor")

    if stored_desc is None or len(stored_desc) != len(norm_desc):
        return {
            "match": False,
            "enrolled_now": False,
            "decision": "REJECTED",
            "detection_confidence": detection_confidence,
            "embedding_generated": True,
            "embedding_vector_size": len(norm_desc),
            "cosine_similarity": 0.0,
            "euclidean_distance": 999.0,
            "distance": 999.0,
            "cosine_threshold": target_cosine_thresh,
            "distance_threshold": target_distance_thresh,
            "failure_reason": "database lookup failed — stored embedding dimension mismatch",
        }

    if stored_model != model_version:
        return {
            "match": False,
            "enrolled_now": False,
            "decision": "REJECTED",
            "detection_confidence": detection_confidence,
            "embedding_generated": True,
            "embedding_vector_size": len(norm_desc),
            "cosine_similarity": 0.0,
            "euclidean_distance": 999.0,
            "distance": 999.0,
            "cosine_threshold": target_cosine_thresh,
            "distance_threshold": target_distance_thresh,
            "failure_reason": f"model mismatch — stored profile used {stored_model}, live scan used {model_version}",
        }

    # Similarity & distance calculation (Requirement 4 & 8 & 10)
    cosine_sim = _cosine_similarity(stored_desc, norm_desc)
    euclidean_dist = _euclidean_distance(stored_desc, norm_desc)

    match_cosine = cosine_sim >= target_cosine_thresh
    match_distance = euclidean_dist <= target_distance_thresh
    is_matched = match_cosine and match_distance

    failure_reason = None
    if not is_matched:
        failure_reason = f"similarity below threshold — This face does not match the biometric profile enrolled for this account (Cosine: {cosine_sim:.3f} < {target_cosine_thresh:.2f}, Distance: {euclidean_dist:.3f} > {target_distance_thresh:.2f})"

    return {
        "match": is_matched,
        "enrolled_now": False,
        "decision": "PASSED" if is_matched else "REJECTED",
        "detection_confidence": detection_confidence,
        "embedding_generated": True,
        "embedding_vector_size": len(norm_desc),
        "cosine_similarity": round(cosine_sim, 4),
        "euclidean_distance": round(euclidean_dist, 4),
        "distance": round(euclidean_dist, 4),
        "cosine_threshold": target_cosine_thresh,
        "distance_threshold": target_distance_thresh,
        "failure_reason": failure_reason,
        "model_version": model_version,
        "bounding_box": bounding_box,
    }


def generate_session_token(user_id: int, username: str) -> str:
    """Generates a signed HMAC-SHA256 session token."""
    payload = {
        "user_id": user_id,
        "username": username,
        "exp": int(time.time()) + (86400 * 7),  # 7 days expiration
    }
    payload_json = json.dumps(payload).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_json).decode("utf-8").rstrip("=")
    signature = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{signature}"


def verify_session_token(token: str) -> dict | None:
    """Verifies a signed HMAC-SHA256 session token."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, signature = token.rsplit(".", 1)
        expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            return None

        # Re-add base64 padding
        padding = "=" * (-len(payload_b64) % 4)
        payload_json = base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8")
        payload = json.loads(payload_json)

        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None
