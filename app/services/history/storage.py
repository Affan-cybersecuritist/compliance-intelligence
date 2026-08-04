"""
Persists each /analyze run to a local SQLite database, so compliance
scores can be compared across multiple runs/documents over time.

Uses the standard library's sqlite3 — no extra dependency, no server to
run, just a file (history.db) at the project root.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent.parent / "history.db"


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                created_at TEXT NOT NULL,
                filename TEXT NOT NULL,
                frameworks TEXT NOT NULL,
                llm_provider TEXT NOT NULL,
                retrieval_method TEXT NOT NULL,
                iso_compliance_score REAL,
                dpdp_compliance_score REAL,
                report_json TEXT NOT NULL
            )
            """
        )
        # Migration check: add user_id column if table existed previously without it
        try:
            conn.execute("ALTER TABLE analysis_runs ADD COLUMN user_id INTEGER")
        except sqlite3.OperationalError:
            pass  # column already exists


def save_run(
    filename: str,
    frameworks: str,
    llm_provider: str,
    retrieval_method: str,
    response: dict,
    user_id: int | None = None,
) -> int:
    """Stores one /analyze response and returns the new run's id."""
    reports = response.get("reports", {})
    iso_score = reports.get("iso27001", {}).get("compliance_score_percent")
    dpdp_score = reports.get("dpdp", {}).get("compliance_score_percent")

    with _get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO analysis_runs
                (user_id, created_at, filename, frameworks, llm_provider, retrieval_method,
                 iso_compliance_score, dpdp_compliance_score, report_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                datetime.now(timezone.utc).isoformat(),
                filename,
                frameworks,
                llm_provider,
                retrieval_method,
                iso_score,
                dpdp_score,
                json.dumps(response),
            ),
        )
        return cursor.lastrowid


def list_runs(limit: int = 50, user_id: int | None = None) -> list[dict]:
    """Summary rows only (no full report body), newest first, scoped strictly to user_id.

    Authenticated callers (user_id given) only ever see their own rows.
    Anonymous callers (user_id is None) only see anonymous (user_id IS NULL)
    rows — never another logged-in user's data. Previously this used
    "user_id = ? OR user_id IS NULL", which leaked every anonymous run into
    every authenticated user's history — a real multi-tenant isolation gap.
    """
    with _get_connection() as conn:
        if user_id is not None:
            rows = conn.execute(
                """
                SELECT id, user_id, created_at, filename, frameworks, llm_provider, retrieval_method,
                       iso_compliance_score, dpdp_compliance_score
                FROM analysis_runs
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, user_id, created_at, filename, frameworks, llm_provider, retrieval_method,
                       iso_compliance_score, dpdp_compliance_score
                FROM analysis_runs
                WHERE user_id IS NULL
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]


def get_run(run_id: int, user_id: int | None = None) -> dict | None:
    """Full stored run, including the original /analyze response, or None if not found or unauthorized.

    Scoping matches list_runs: an authenticated user can only fetch their own
    runs; an anonymous caller can only fetch anonymous runs.
    """
    with _get_connection() as conn:
        if user_id is not None:
            row = conn.execute(
                "SELECT * FROM analysis_runs WHERE id = ? AND user_id = ?",
                (run_id, user_id),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM analysis_runs WHERE id = ? AND user_id IS NULL",
                (run_id,),
            ).fetchone()

        if row is None:
            return None
        result = dict(row)
        result["report_json"] = json.loads(result["report_json"])
        return result


def clear_runs(user_id: int | None = None) -> int:
    """Clears analysis runs strictly scoped to user_id (anonymous runs if None)."""
    with _get_connection() as conn:
        if user_id is not None:
            cursor = conn.execute("DELETE FROM analysis_runs WHERE user_id = ?", (user_id,))
        else:
            cursor = conn.execute("DELETE FROM analysis_runs WHERE user_id IS NULL")
        return cursor.rowcount

