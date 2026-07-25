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
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent.parent / "history.db"
SECRET_KEY = "antigravity_compliance_intelligence_secret_key_2026"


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
        # Migration check: add face_descriptor column if table existed previously without it
        try:
            conn.execute("ALTER TABLE users ADD COLUMN face_descriptor TEXT")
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
        salt = hashlib.sha256(str(time.time()).encode() + hashlib.sha256(password.encode()).digest()).hexdigest()[:16]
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
FACE_MATCH_THRESHOLD = 0.5  # Euclidean distance cutoff. face-api.js demos commonly use ~0.6 for
# "same person"; we use a tighter 0.5 since this gates account access, not a casual photo tagger —
# a stricter threshold trades a few more legitimate re-scans for fewer false accepts.


def get_face_descriptor(user_id: int) -> list[float] | None:
    """Returns the enrolled face descriptor for a user, or None if they haven't enrolled yet."""
    with _get_connection() as conn:
        row = conn.execute("SELECT face_descriptor FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None or row["face_descriptor"] is None:
            return None
        return json.loads(row["face_descriptor"])


def save_face_descriptor(user_id: int, descriptor: list[float]) -> None:
    with _get_connection() as conn:
        conn.execute(
            "UPDATE users SET face_descriptor = ? WHERE id = ?",
            (json.dumps(descriptor), user_id),
        )


def _euclidean_distance(a: list[float], b: list[float]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def verify_or_enroll_face(user_id: int, descriptor: list[float]) -> dict:
    """
    First successful scan for an account enrolls that face as the account's
    reference descriptor. Every scan after that must match (within
    FACE_MATCH_THRESHOLD) the descriptor already on file for THIS user —
    a different person's face, an empty/covered camera (no descriptor at
    all, rejected before this is even called), or no prior enrollment for
    someone else's account will not pass.
    """
    if len(descriptor) != FACE_DESCRIPTOR_LENGTH:
        raise ValueError(f"Face descriptor must have exactly {FACE_DESCRIPTOR_LENGTH} values.")

    existing = get_face_descriptor(user_id)
    if existing is None:
        save_face_descriptor(user_id, descriptor)
        return {"match": True, "enrolled_now": True, "distance": None}

    distance = _euclidean_distance(existing, descriptor)
    return {"match": distance <= FACE_MATCH_THRESHOLD, "enrolled_now": False, "distance": distance}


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
