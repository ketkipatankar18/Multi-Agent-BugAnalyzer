# # """
# # db.py
# # -----
# # SQLite persistence for BugAnalyzer application data.

# # Tables:
# #   analyses      — every /analyze result (one row per request_id)
# #   review_queue  — escalated analyses and their human review decision
# #   feedback      — thumbs up/down per analysis (one vote per analysis, changeable)
# #   users         — reviewer accounts (used by auth in the next batch)

# # Design notes:
# #   - One short-lived connection per operation: simple and thread-safe under
# #     FastAPI's threadpool. Opening a SQLite connection is cheap.
# #   - WAL mode: readers don't block the writer, so the review dashboard stays
# #     responsive while new analyses are being saved.
# #   - Lists/dicts are stored as JSON text and decoded on read.
# #   - All queries use ? placeholders (parameterized) — never string formatting.
# #   - Migration path: the SQL is standard apart from the PRAGMAs, so moving to
# #     PostgreSQL later is mostly a driver change.
# # """

# # import os
# # import json
# # import uuid
# # import sqlite3
# # from contextlib import contextmanager
# # from datetime import datetime, timezone
# # from logger import get_logger
# # log = get_logger(__name__)

# # SCHEMA = """
# # CREATE TABLE IF NOT EXISTS analyses (
# #     id                 TEXT PRIMARY KEY,
# #     created_at         TEXT NOT NULL,
# #     bug_title          TEXT,
# #     issue_description  TEXT NOT NULL,
# #     stack_trace        TEXT,
# #     user_priority      TEXT,
# #     category           TEXT,
# #     component          TEXT,
# #     severity           TEXT,
# #     confidence         REAL,
# #     draft_response     TEXT,
# #     escalated          INTEGER NOT NULL DEFAULT 0,
# #     escalation_reasons TEXT,            -- JSON list
# #     retrieved_issues   TEXT,            -- JSON list
# #     response_time_secs REAL,
# #     client_ip          TEXT
# # );
# # CREATE INDEX IF NOT EXISTS idx_analyses_created ON analyses(created_at);

# # CREATE TABLE IF NOT EXISTS review_queue (
# #     id            TEXT PRIMARY KEY REFERENCES analyses(id) ON DELETE CASCADE,
# #     status        TEXT NOT NULL DEFAULT 'pending'
# #                   CHECK (status IN ('pending', 'approved', 'rejected')),
# #     reviewer_note TEXT DEFAULT '',
# #     reviewed_by   TEXT,
# #     reviewed_at   TEXT,
# #     created_at    TEXT NOT NULL
# # );
# # CREATE INDEX IF NOT EXISTS idx_review_status ON review_queue(status, created_at);

# # CREATE TABLE IF NOT EXISTS feedback (
# #     id               TEXT PRIMARY KEY,
# #     analysis_id      TEXT UNIQUE,       -- one vote per analysis; NULL allowed for legacy calls
# #     vote             TEXT NOT NULL CHECK (vote IN ('up', 'down')),
# #     bug_title        TEXT,
# #     solution_snippet TEXT,
# #     created_at       TEXT NOT NULL
# # );

# # CREATE TABLE IF NOT EXISTS users (
# #     username      TEXT PRIMARY KEY,
# #     password_hash TEXT NOT NULL,
# #     role          TEXT NOT NULL CHECK (role IN ('admin', 'viewer')),
# #     is_active     INTEGER NOT NULL DEFAULT 1,
# #     created_at    TEXT NOT NULL
# # );
# # """


# # def _db_path() -> str:
# #     # Read at call time, so it works regardless of when .env was loaded
# #     return os.environ.get("DB_PATH", "data/buganalyzer.db")


# # def _now() -> str:
# #     return datetime.now(timezone.utc).isoformat()


# # @contextmanager
# # def get_conn():
# #     """Yield a connection; commit on success, roll back on error, always close."""
# #     conn = sqlite3.connect(_db_path(), timeout=10)
# #     conn.row_factory = sqlite3.Row
# #     conn.execute("PRAGMA foreign_keys = ON")
# #     try:
# #         yield conn
# #         conn.commit()
# #     except Exception:
# #         conn.rollback()
# #         raise
# #     finally:
# #         conn.close()


# # def init_db() -> None:
# #     os.makedirs(os.path.dirname(_db_path()) or ".", exist_ok=True)
# #     with get_conn() as conn:
# #         conn.execute("PRAGMA journal_mode = WAL")   # persistent, set once per file
# #         conn.executescript(SCHEMA)
# #     log.info(f"[DB] Ready at {_db_path()}")


# # # ── Analyses ──────────────────────────────────────────────────────────────────

# # def save_analysis(request_id: str, req, result: dict,
# #                   response_time_secs: float, client_ip: str | None = None) -> None:
# #     """
# #     Save one analysis. If escalated, add it to the review queue in the SAME
# #     transaction — an escalated analysis can never exist without its queue row.
# #     """
# #     classification = result.get("classification") or {}
# #     severity       = result.get("severity_assessment") or {}
# #     escalation     = result.get("escalation_decision") or {}
# #     escalated      = bool(escalation.get("escalate"))

# #     with get_conn() as conn:
# #         conn.execute(
# #             """INSERT INTO analyses (
# #                    id, created_at, bug_title, issue_description, stack_trace, user_priority,
# #                    category, component, severity, confidence, draft_response,
# #                    escalated, escalation_reasons, retrieved_issues, response_time_secs, client_ip)
# #                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
# #             (
# #                 request_id, _now(),
# #                 req.bug_title or req.issue_description[:60],
# #                 req.issue_description, req.stack_trace, req.user_priority,
# #                 classification.get("category"), classification.get("component"),
# #                 severity.get("severity"), result.get("confidence_score"),
# #                 result.get("draft_response", ""),
# #                 int(escalated),
# #                 json.dumps(escalation.get("reasons", [])),
# #                 json.dumps(result.get("retrieved_issues", []), default=str),
# #                 round(response_time_secs, 2), client_ip,
# #             ),
# #         )
# #         if escalated:
# #             conn.execute(
# #                 "INSERT INTO review_queue (id, created_at) VALUES (?, ?)",
# #                 (request_id, _now()),
# #             )


# # def count_analyses_today() -> int:
# #     """Analyses since 00:00 UTC — used for the daily cost cap."""
# #     midnight = datetime.now(timezone.utc).replace(
# #         hour=0, minute=0, second=0, microsecond=0
# #     ).isoformat()
# #     with get_conn() as conn:
# #         return conn.execute(
# #             "SELECT COUNT(*) FROM analyses WHERE created_at >= ?", (midnight,)
# #         ).fetchone()[0]


# # def get_analysis_status(analysis_id: str) -> dict | None:
# #     """Public status for the reporter's results page — no internal notes."""
# #     with get_conn() as conn:
# #         row = conn.execute(
# #             """SELECT a.id, a.escalated, r.status AS review_status, r.reviewed_at
# #                FROM analyses a LEFT JOIN review_queue r ON r.id = a.id
# #                WHERE a.id = ?""",
# #             (analysis_id,),
# #         ).fetchone()
# #     if row is None:
# #         return None
# #     return {
# #         "id"           : row["id"],
# #         "escalated"    : bool(row["escalated"]),
# #         "review_status": row["review_status"],   # None if not escalated
# #         "reviewed_at"  : row["reviewed_at"],
# #     }


# # # ── Review queue ──────────────────────────────────────────────────────────────

# # def list_review_queue(limit: int = 200) -> list[dict]:
# #     """Pending first, newest first. Shape matches the frontend ReviewItem type."""
# #     with get_conn() as conn:
# #         rows = conn.execute(
# #             """SELECT a.id, a.bug_title, a.issue_description, a.user_priority,
# #                       a.draft_response, a.escalation_reasons, a.severity, a.confidence,
# #                       r.created_at AS timestamp, r.status, r.reviewer_note,
# #                       r.reviewed_by, r.reviewed_at
# #                FROM review_queue r
# #                JOIN analyses a ON a.id = r.id
# #                ORDER BY (r.status = 'pending') DESC, r.created_at DESC
# #                LIMIT ?""",
# #             (limit,),
# #         ).fetchall()

# #     items = []
# #     for row in rows:
# #         item = dict(row)
# #         item["escalation_reasons"] = json.loads(item["escalation_reasons"] or "[]")
# #         item["confidence"]         = item["confidence"] or 0
# #         item["severity"]           = item["severity"] or "Unknown"
# #         item["reviewer_note"]      = item["reviewer_note"] or ""
# #         items.append(item)
# #     return items


# # def update_review(item_id: str, status: str, reviewer_note: str = "",
# #                   reviewed_by: str | None = None) -> bool:
# #     """Returns False if the item doesn't exist."""
# #     with get_conn() as conn:
# #         cur = conn.execute(
# #             """UPDATE review_queue
# #                SET status = ?, reviewer_note = ?, reviewed_by = ?, reviewed_at = ?
# #                WHERE id = ?""",
# #             (status, reviewer_note, reviewed_by, _now(), item_id),
# #         )
# #         return cur.rowcount > 0


# # # ── Feedback ──────────────────────────────────────────────────────────────────

# # def save_feedback(vote: str, analysis_id: str | None = None,
# #                   bug_title: str = "", solution_snippet: str = "") -> str:
# #     """One vote per analysis — clicking 👍 then 👎 updates the vote, not a second row."""
# #     feedback_id = str(uuid.uuid4())
# #     with get_conn() as conn:
# #         conn.execute(
# #             """INSERT INTO feedback (id, analysis_id, vote, bug_title, solution_snippet, created_at)
# #                VALUES (?, ?, ?, ?, ?, ?)
# #                ON CONFLICT(analysis_id) DO UPDATE SET
# #                    vote = excluded.vote, created_at = excluded.created_at""",
# #             (feedback_id, analysis_id or None, vote, bug_title, solution_snippet, _now()),
# #         )
# #     return feedback_id


# # def feedback_summary(recent: int = 10) -> dict:
# #     with get_conn() as conn:
# #         row     = conn.execute(
# #             "SELECT COUNT(*), COALESCE(SUM(vote = 'up'), 0) FROM feedback"
# #         ).fetchone()
# #         recents = conn.execute(
# #             "SELECT * FROM feedback ORDER BY created_at DESC LIMIT ?", (recent,)
# #         ).fetchall()

# #     total, upvotes = row[0], row[1]
# #     return {
# #         "total"        : total,
# #         "upvotes"      : upvotes,
# #         "downvotes"    : total - upvotes,
# #         "approval_rate": round(upvotes / total * 100, 1) if total else 0,
# #         "recent"       : [dict(r) for r in recents],
# #     }

# # # ── Users ─────────────────────────────────────────────────────────────────────

# # def create_user(username: str, password_hash: str, role: str) -> None:
# #     """Create a user, or reset password/role and reactivate if it exists."""
# #     with get_conn() as conn:
# #         conn.execute(
# #             """INSERT INTO users (username, password_hash, role, is_active, created_at)
# #                VALUES (?, ?, ?, 1, ?)
# #                ON CONFLICT(username) DO UPDATE SET
# #                    password_hash = excluded.password_hash,
# #                    role          = excluded.role,
# #                    is_active     = 1""",
# #             (username, password_hash, role, _now()),
# #         )

# # def get_user(username: str) -> dict | None:
# #     with get_conn() as conn:
# #         row = conn.execute(
# #             "SELECT username, password_hash, role, is_active FROM users WHERE username = ?",
# #             (username,),
# #         ).fetchone()
# #     return dict(row) if row else None

# # def set_user_active(username: str, active: bool) -> bool:
# #     with get_conn() as conn:
# #         cur = conn.execute(
# #             "UPDATE users SET is_active = ? WHERE username = ?",
# #             (int(active), username),
# #         )
# #         return cur.rowcount > 0

# # def list_users() -> list[dict]:
# #     with get_conn() as conn:
# #         rows = conn.execute(
# #             "SELECT username, role, is_active, created_at FROM users ORDER BY created_at"
# #         ).fetchall()
# #     return [dict(r) for r in rows]

# # def get_analysis(analysis_id: str) -> dict | None:
# #     """Bug + draft for the follow-up chat — loaded server-side, never trusted from the client."""
# #     with get_conn() as conn:
# #         row = conn.execute(
# #             """SELECT id, bug_title, issue_description, stack_trace, user_priority, draft_response
# #                FROM analyses WHERE id = ?""",
# #             (analysis_id,),
# #         ).fetchone()
# #     return dict(row) if row else None

# """
# services/db.py — PostgreSQL backend (replaces SQLite)

# Drop-in replacement: every public function keeps its original signature.
# All callers in app.py, auth.py, create_user.py are unchanged.

# Env vars
# --------
# DATABASE_URL  postgresql://user:pass@host:5432/dbname   (required in prod)
#               falls back to   postgresql://localhost/buganalyzer   for local dev
# DB_POOL_MIN   min pool connections  (default 2)
# DB_POOL_MAX   max pool connections  (default 20)
# """

# from __future__ import annotations

# import json
# import os
# import uuid
# from contextlib import contextmanager
# from datetime import datetime, timezone
# from typing import Any

# import psycopg2
# import psycopg2.extras
# from psycopg2.pool import ThreadedConnectionPool

# from logger import get_logger

# log = get_logger(__name__)

# # ---------------------------------------------------------------------------
# # Connection pool
# # ---------------------------------------------------------------------------

# _pool: ThreadedConnectionPool | None = None


# def _get_pool() -> ThreadedConnectionPool:
#     global _pool
#     if _pool is None:
#         dsn = os.environ.get(
#             "DATABASE_URL", "postgresql://localhost/buganalyzer"
#         )
#         minconn = int(os.environ.get("DB_POOL_MIN", "2"))
#         maxconn = int(os.environ.get("DB_POOL_MAX", "20"))
#         _pool = ThreadedConnectionPool(minconn=minconn, maxconn=maxconn, dsn=dsn)
#         log.info(f"[DB] ThreadedConnectionPool created (min={minconn} max={maxconn})")
#     return _pool


# def close_pool() -> None:
#     """Call this during app shutdown (lifespan teardown)."""
#     global _pool
#     if _pool:
#         _pool.closeall()
#         _pool = None
#         log.info("[DB] Connection pool closed")


# @contextmanager
# def get_conn():
#     """Yield a psycopg2 connection, committing on success or rolling back on error."""
#     pool = _get_pool()
#     conn = pool.getconn()
#     try:
#         yield conn
#         conn.commit()
#     except Exception:
#         conn.rollback()
#         raise
#     finally:
#         pool.putconn(conn)


# def _now() -> str:
#     return datetime.now(timezone.utc).isoformat()


# # ---------------------------------------------------------------------------
# # Schema
# # ---------------------------------------------------------------------------

# _SCHEMA: list[str] = [
#     """
#     CREATE TABLE IF NOT EXISTS analyses (
#         id                 TEXT             PRIMARY KEY,
#         created_at         TEXT             NOT NULL,
#         bug_title          TEXT,
#         issue_description  TEXT             NOT NULL,
#         stack_trace        TEXT,
#         user_priority      TEXT,
#         category           TEXT,
#         component          TEXT,
#         severity           TEXT,
#         confidence         DOUBLE PRECISION,
#         draft_response     TEXT,
#         escalated          BOOLEAN          NOT NULL DEFAULT FALSE,
#         escalation_reasons TEXT,
#         retrieved_issues   TEXT,
#         response_time_secs DOUBLE PRECISION,
#         client_ip          TEXT
#     )
#     """,
#     "CREATE INDEX IF NOT EXISTS idx_analyses_created ON analyses(created_at)",
#     """
#     CREATE TABLE IF NOT EXISTS review_queue (
#         id            TEXT PRIMARY KEY REFERENCES analyses(id) ON DELETE CASCADE,
#         status        TEXT NOT NULL DEFAULT 'pending'
#                       CHECK (status IN ('pending', 'approved', 'rejected')),
#         reviewer_note TEXT DEFAULT '',
#         reviewed_by   TEXT,
#         reviewed_at   TEXT,
#         created_at    TEXT NOT NULL
#     )
#     """,
#     "CREATE INDEX IF NOT EXISTS idx_review_status ON review_queue(status, created_at)",
#     """
#     CREATE TABLE IF NOT EXISTS feedback (
#         id               TEXT PRIMARY KEY,
#         analysis_id      TEXT UNIQUE,
#         vote             TEXT NOT NULL CHECK (vote IN ('up', 'down')),
#         bug_title        TEXT,
#         solution_snippet TEXT,
#         created_at       TEXT NOT NULL
#     )
#     """,
#     """
#     CREATE TABLE IF NOT EXISTS users (
#         username      TEXT PRIMARY KEY,
#         password_hash TEXT    NOT NULL,
#         role          TEXT    NOT NULL CHECK (role IN ('admin', 'viewer')),
#         is_active     BOOLEAN NOT NULL DEFAULT TRUE,
#         created_at    TEXT    NOT NULL
#     )
#     """,
# ]


# def init_db() -> None:
#     """Create tables and indexes if they do not already exist."""
#     with get_conn() as conn:
#         with conn.cursor() as cur:
#             for stmt in _SCHEMA:
#                 cur.execute(stmt)
#     log.info("[DB] PostgreSQL schema ready")


# # ---------------------------------------------------------------------------
# # analyses
# # ---------------------------------------------------------------------------

# def save_analysis(
#     request_id: str,
#     req: Any,
#     result: dict,
#     response_time_secs: float,
#     client_ip: str | None = None,
# ) -> None:
#     classification = result.get("classification") or {}
#     severity_info  = result.get("severity_assessment") or {}
#     escalation     = result.get("escalation_decision") or {}
#     escalated      = bool(escalation.get("escalate"))

#     with get_conn() as conn:
#         with conn.cursor() as cur:
#             cur.execute(
#                 """
#                 INSERT INTO analyses (
#                     id, created_at, bug_title, issue_description, stack_trace,
#                     user_priority, category, component, severity, confidence,
#                     draft_response, escalated, escalation_reasons, retrieved_issues,
#                     response_time_secs, client_ip
#                 ) VALUES (
#                     %s, %s, %s, %s, %s,
#                     %s, %s, %s, %s, %s,
#                     %s, %s, %s, %s,
#                     %s, %s
#                 )
#                 """,
#                 (
#                     request_id,
#                     _now(),
#                     req.bug_title or req.issue_description[:60],
#                     req.issue_description,
#                     req.stack_trace,
#                     req.user_priority,
#                     classification.get("category"),
#                     classification.get("component"),
#                     severity_info.get("severity"),
#                     result.get("confidence_score"),
#                     result.get("draft_response", ""),
#                     escalated,
#                     json.dumps(escalation.get("reasons", [])),
#                     json.dumps(result.get("retrieved_issues", []), default=str),
#                     round(response_time_secs, 2),
#                     client_ip,
#                 ),
#             )
#             if escalated:
#                 cur.execute(
#                     "INSERT INTO review_queue (id, created_at) VALUES (%s, %s)",
#                     (request_id, _now()),
#                 )


# def count_analyses_today() -> int:
#     """Count rows created since local UTC midnight."""
#     midnight = (
#         datetime.now(timezone.utc)
#         .replace(hour=0, minute=0, second=0, microsecond=0)
#         .isoformat()
#     )
#     with get_conn() as conn:
#         with conn.cursor() as cur:
#             cur.execute(
#                 "SELECT COUNT(*) FROM analyses WHERE created_at >= %s",
#                 (midnight,),
#             )
#             return cur.fetchone()[0]


# def get_analysis_status(analysis_id: str) -> dict | None:
#     with get_conn() as conn:
#         with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
#             cur.execute(
#                 """
#                 SELECT a.id, a.escalated,
#                        r.status AS review_status, r.reviewed_at
#                 FROM   analyses a
#                 LEFT JOIN review_queue r ON r.id = a.id
#                 WHERE  a.id = %s
#                 """,
#                 (analysis_id,),
#             )
#             row = cur.fetchone()

#     if row is None:
#         return None
#     return {
#         "id"           : row["id"],
#         "escalated"    : bool(row["escalated"]),
#         "review_status": row["review_status"],
#         "reviewed_at"  : row["reviewed_at"],
#     }


# def get_analysis(analysis_id: str) -> dict | None:
#     """Return the raw analysis row (used by /chat endpoint for context)."""
#     with get_conn() as conn:
#         with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
#             cur.execute(
#                 """
#                 SELECT id, bug_title, issue_description, stack_trace,
#                        user_priority, draft_response
#                 FROM   analyses
#                 WHERE  id = %s
#                 """,
#                 (analysis_id,),
#             )
#             row = cur.fetchone()
#     return dict(row) if row else None


# # ---------------------------------------------------------------------------
# # review_queue
# # ---------------------------------------------------------------------------

# def list_review_queue(limit: int = 200) -> list[dict]:
#     with get_conn() as conn:
#         with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
#             cur.execute(
#                 """
#                 SELECT a.id, a.bug_title, a.issue_description, a.user_priority,
#                        a.draft_response, a.escalation_reasons, a.severity, a.confidence,
#                        r.created_at AS timestamp, r.status,
#                        r.reviewer_note, r.reviewed_by, r.reviewed_at
#                 FROM   review_queue r
#                 JOIN   analyses     a ON a.id = r.id
#                 ORDER BY (r.status = 'pending') DESC, r.created_at DESC
#                 LIMIT  %s
#                 """,
#                 (limit,),
#             )
#             rows = cur.fetchall()

#     items = []
#     for row in rows:
#         item = dict(row)
#         item["escalation_reasons"] = json.loads(item["escalation_reasons"] or "[]")
#         item["confidence"]         = item["confidence"] or 0.0
#         item["severity"]           = item["severity"] or "Unknown"
#         item["reviewer_note"]      = item["reviewer_note"] or ""
#         items.append(item)
#     return items


# def update_review(
#     item_id: str,
#     status: str,
#     reviewer_note: str = "",
#     reviewed_by: str | None = None,
# ) -> bool:
#     with get_conn() as conn:
#         with conn.cursor() as cur:
#             cur.execute(
#                 """
#                 UPDATE review_queue
#                 SET    status = %s, reviewer_note = %s,
#                        reviewed_by = %s, reviewed_at = %s
#                 WHERE  id = %s
#                 """,
#                 (status, reviewer_note, reviewed_by, _now(), item_id),
#             )
#             return cur.rowcount > 0


# # ---------------------------------------------------------------------------
# # feedback
# # ---------------------------------------------------------------------------

# def save_feedback(
#     vote: str,
#     analysis_id: str | None = None,
#     bug_title: str = "",
#     solution_snippet: str = "",
# ) -> str:
#     feedback_id = str(uuid.uuid4())
#     with get_conn() as conn:
#         with conn.cursor() as cur:
#             cur.execute(
#                 """
#                 INSERT INTO feedback (id, analysis_id, vote, bug_title, solution_snippet, created_at)
#                 VALUES (%s, %s, %s, %s, %s, %s)
#                 ON CONFLICT (analysis_id) DO UPDATE
#                     SET vote       = EXCLUDED.vote,
#                         created_at = EXCLUDED.created_at
#                 """,
#                 (feedback_id, analysis_id or None, vote, bug_title, solution_snippet, _now()),
#             )
#     return feedback_id


# def feedback_summary(recent: int = 10) -> dict:
#     with get_conn() as conn:
#         with conn.cursor() as cur:
#             cur.execute(
#                 """
#                 SELECT COUNT(*),
#                        COALESCE(SUM(CASE WHEN vote = 'up' THEN 1 ELSE 0 END), 0)
#                 FROM   feedback
#                 """
#             )
#             total_row = cur.fetchone()

#         with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
#             cur.execute(
#                 "SELECT * FROM feedback ORDER BY created_at DESC LIMIT %s",
#                 (recent,),
#             )
#             recents = [dict(r) for r in cur.fetchall()]

#     total   = total_row[0]
#     upvotes = int(total_row[1])
#     return {
#         "total"        : total,
#         "upvotes"      : upvotes,
#         "downvotes"    : total - upvotes,
#         "approval_rate": round(upvotes / total * 100, 1) if total else 0.0,
#         "recent"       : recents,
#     }


# # ---------------------------------------------------------------------------
# # users
# # ---------------------------------------------------------------------------

# def create_user(username: str, password_hash: str, role: str) -> None:
#     with get_conn() as conn:
#         with conn.cursor() as cur:
#             cur.execute(
#                 """
#                 INSERT INTO users (username, password_hash, role, is_active, created_at)
#                 VALUES (%s, %s, %s, TRUE, %s)
#                 ON CONFLICT (username) DO UPDATE
#                     SET password_hash = EXCLUDED.password_hash,
#                         role          = EXCLUDED.role,
#                         is_active     = TRUE
#                 """,
#                 (username, password_hash, role, _now()),
#             )


# def get_user(username: str) -> dict | None:
#     with get_conn() as conn:
#         with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
#             cur.execute(
#                 "SELECT username, password_hash, role, is_active FROM users WHERE username = %s",
#                 (username,),
#             )
#             row = cur.fetchone()
#     return dict(row) if row else None


# def set_user_active(username: str, active: bool) -> bool:
#     with get_conn() as conn:
#         with conn.cursor() as cur:
#             cur.execute(
#                 "UPDATE users SET is_active = %s WHERE username = %s",
#                 (active, username),
#             )
#             return cur.rowcount > 0


# def list_users() -> list[dict]:
#     with get_conn() as conn:
#         with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
#             cur.execute(
#                 "SELECT username, role, is_active, created_at FROM users ORDER BY created_at"
#             )
#             rows = cur.fetchall()
#     return [dict(r) for r in rows]

"""
services/db.py — PostgreSQL backend (replaces SQLite)

Drop-in replacement: every public function keeps its original signature.
All callers in app.py, auth.py, create_user.py are unchanged.

Env vars
--------
DATABASE_URL  postgresql://user:pass@host:5432/dbname   (required in prod)
              falls back to   postgresql://localhost/buganalyzer   for local dev
DB_POOL_MIN   min pool connections  (default 2)
DB_POOL_MAX   max pool connections  (default 20)
"""

from __future__ import annotations

import json
import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

import psycopg2
import psycopg2.extras
from psycopg2.pool import ThreadedConnectionPool

from logger import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Connection pool
# ---------------------------------------------------------------------------

_pool: ThreadedConnectionPool | None = None


def _get_pool() -> ThreadedConnectionPool:
    global _pool
    if _pool is None:
        dsn = os.environ.get(
            "DATABASE_URL", "postgresql://localhost/buganalyzer"
        )
        minconn = int(os.environ.get("DB_POOL_MIN", "2"))
        maxconn = int(os.environ.get("DB_POOL_MAX", "20"))
        _pool = ThreadedConnectionPool(minconn=minconn, maxconn=maxconn, dsn=dsn)
        log.info(f"[DB] ThreadedConnectionPool created (min={minconn} max={maxconn})")
    return _pool


def close_pool() -> None:
    """Call this during app shutdown (lifespan teardown)."""
    global _pool
    if _pool:
        _pool.closeall()
        _pool = None
        log.info("[DB] Connection pool closed")


@contextmanager
def get_conn():
    """Yield a psycopg2 connection, committing on success or rolling back on error."""
    pool = _get_pool()
    conn = pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_SCHEMA: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS analyses (
        id                 TEXT             PRIMARY KEY,
        created_at         TEXT             NOT NULL,
        bug_title          TEXT,
        issue_description  TEXT             NOT NULL,
        stack_trace        TEXT,
        user_priority      TEXT,
        category           TEXT,
        component          TEXT,
        severity           TEXT,
        confidence         DOUBLE PRECISION,
        draft_response     TEXT,
        escalated          BOOLEAN          NOT NULL DEFAULT FALSE,
        escalation_reasons TEXT,
        retrieved_issues   TEXT,
        response_time_secs DOUBLE PRECISION,
        client_ip          TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_analyses_created ON analyses(created_at)",
    "ALTER TABLE analyses ADD COLUMN IF NOT EXISTS evidence TEXT",
    "ALTER TABLE analyses ADD COLUMN IF NOT EXISTS severity_assessment TEXT",
    """
    CREATE TABLE IF NOT EXISTS review_queue (
        id            TEXT PRIMARY KEY REFERENCES analyses(id) ON DELETE CASCADE,
        status        TEXT NOT NULL DEFAULT 'pending'
                      CHECK (status IN ('pending', 'approved', 'rejected')),
        reviewer_note TEXT DEFAULT '',
        reviewed_by   TEXT,
        reviewed_at   TEXT,
        created_at    TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_review_status ON review_queue(status, created_at)",
    """
    CREATE TABLE IF NOT EXISTS feedback (
        id               TEXT PRIMARY KEY,
        analysis_id      TEXT UNIQUE,
        vote             TEXT NOT NULL CHECK (vote IN ('up', 'down')),
        bug_title        TEXT,
        solution_snippet TEXT,
        created_at       TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS users (
        username      TEXT PRIMARY KEY,
        password_hash TEXT    NOT NULL,
        role          TEXT    NOT NULL CHECK (role IN ('admin', 'viewer')),
        is_active     BOOLEAN NOT NULL DEFAULT TRUE,
        created_at    TEXT    NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS chat_messages (
        id          BIGSERIAL PRIMARY KEY,
        analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
        role        TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
        content     TEXT NOT NULL,
        created_at  TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_chat_analysis ON chat_messages(analysis_id, id)",
    "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS vote TEXT CHECK (vote IN ('up', 'down'))",
    "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS vote_reason TEXT",
    "ALTER TABLE chat_messages ADD COLUMN IF NOT EXISTS is_retry BOOLEAN NOT NULL DEFAULT FALSE",
    # ── Review loop: the Jira ticket of each escalated analysis, revision rounds, decision history ──
    "ALTER TABLE analyses ADD COLUMN IF NOT EXISTS jira_key TEXT",
    "ALTER TABLE analyses ADD COLUMN IF NOT EXISTS jira_url TEXT",
    "ALTER TABLE analyses ADD COLUMN IF NOT EXISTS revision INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE review_queue ADD COLUMN IF NOT EXISTS next_step TEXT",
    "ALTER TABLE review_queue ADD COLUMN IF NOT EXISTS revising BOOLEAN NOT NULL DEFAULT FALSE",
    """
    CREATE TABLE IF NOT EXISTS review_events (
        id          BIGSERIAL PRIMARY KEY,
        analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
        round       INTEGER NOT NULL DEFAULT 0,
        action      TEXT NOT NULL,
        note        TEXT DEFAULT '',
        actor       TEXT,
        created_at  TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_review_events_analysis ON review_events(analysis_id, id)",
]


def init_db() -> None:
    """Create tables and indexes if they do not already exist."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            for stmt in _SCHEMA:
                cur.execute(stmt)
    log.info("[DB] PostgreSQL schema ready")


# ---------------------------------------------------------------------------
# analyses
# ---------------------------------------------------------------------------

def save_analysis(
    request_id: str,
    req: Any,
    result: dict,
    response_time_secs: float,
    client_ip: str | None = None,
) -> None:
    classification = result.get("classification") or {}
    severity_info  = result.get("severity_assessment") or {}
    escalation     = result.get("escalation_decision") or {}
    escalated      = bool(escalation.get("escalate"))

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO analyses (
                    id, created_at, bug_title, issue_description, stack_trace,
                    user_priority, category, component, severity, confidence,
                    draft_response, escalated, escalation_reasons, retrieved_issues, evidence,
                    severity_assessment,
                    response_time_secs, client_ip,
                    jira_key, jira_url
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s
                )
                """,
                (
                    request_id,
                    _now(),
                    req.bug_title or req.issue_description[:60],
                    req.issue_description,
                    req.stack_trace,
                    req.user_priority,
                    classification.get("category"),
                    classification.get("component"),
                    severity_info.get("severity"),
                    result.get("confidence_score"),
                    result.get("draft_response", ""),
                    escalated,
                    json.dumps(escalation.get("reasons", [])),
                    json.dumps(result.get("retrieved_issues", []), default=str),
                    json.dumps(result.get("evidence", []), default=str),
                    json.dumps(severity_info, default=str),
                    round(response_time_secs, 2),
                    client_ip,
                    escalation.get("jira_ticket_key"),
                    escalation.get("jira_ticket_url"),
                ),
            )
            if escalated:
                cur.execute(
                    "INSERT INTO review_queue (id, created_at) VALUES (%s, %s)",
                    (request_id, _now()),
                )


def count_analyses_today() -> int:
    """Count rows created since local UTC midnight."""
    midnight = (
        datetime.now(timezone.utc)
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .isoformat()
    )
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM analyses WHERE created_at >= %s",
                (midnight,),
            )
            return cur.fetchone()[0]


def get_analysis_status(analysis_id: str) -> dict | None:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT a.id, a.escalated, a.revision, a.draft_response, a.confidence, a.evidence,
                       r.status AS review_status, r.reviewed_at, r.reviewer_note,
                       r.next_step, r.revising
                FROM   analyses a
                LEFT JOIN review_queue r ON r.id = a.id
                WHERE  a.id = %s
                """,
                (analysis_id,),
            )
            row = cur.fetchone()

    if row is None:
        return None
    out = {
        "id"           : row["id"],
        "escalated"    : bool(row["escalated"]),
        "review_status": row["review_status"],
        "reviewed_at"  : row["reviewed_at"],
        "reviewer_note": row["reviewer_note"] or "",
        "next_step"    : row["next_step"],
        "revising"     : bool(row["revising"]),
        "revision"     : row["revision"] or 0,
    }
    if out["revision"] > 0:
        # The answer was rewritten after a reviewer's feedback: the page must show the new one
        try:
            evidence = json.loads(row["evidence"] or "[]")
        except Exception:
            evidence = []
        out.update({"draft_response": row["draft_response"] or "",
                    "confidence": row["confidence"] or 0.0, "evidence": evidence})
    return out



def get_analysis(analysis_id: str) -> dict | None:
    """Return the raw analysis row (used by /chat endpoint for context)."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, bug_title, issue_description, stack_trace,
                       user_priority, draft_response,
                       category, component, severity, confidence,
                       escalated, escalation_reasons,
                       evidence, retrieved_issues, severity_assessment,
                       revision, jira_key, jira_url
                FROM   analyses
                WHERE  id = %s
                """,
                (analysis_id,),
            )
            row = cur.fetchone()
    return dict(row) if row else None


def get_analysis_result(analysis_id: str) -> dict | None:
    """
    The stored finished analysis, shaped like the live 'result' event, for the results page to
    rebuild itself from when the temporary live copy has expired. Deliberately omits the bug
    description, stack trace, client IP and Jira details.
    """
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, bug_title, user_priority, category, component, confidence,
                       draft_response, escalated, escalation_reasons, evidence,
                       severity_assessment, response_time_secs, revision
                FROM   analyses
                WHERE  id = %s
                """,
                (analysis_id,),
            )
            row = cur.fetchone()
    if row is None:
        return None

    def loads(x, default):
        try:
            v = json.loads(x) if isinstance(x, (str, bytes)) else x
            return v if v is not None else default
        except Exception:
            return default

    return {
        "request_id"         : row["id"],
        "analysis_id"        : row["id"],
        "bug_title"          : row["bug_title"] or "",
        "user_priority"      : row["user_priority"] or "",
        "final_response"     : row["draft_response"] or "",
        "classification"     : {"category": row["category"], "component": row["component"]},
        "severity_assessment": loads(row["severity_assessment"], {}),
        "confidence_score"   : row["confidence"] or 0.0,
        "escalated"          : bool(row["escalated"]),
        "escalation_reasons" : loads(row["escalation_reasons"], []),
        "retrieved_issues"   : loads(row["evidence"], []),
        "response_time_secs" : row["response_time_secs"],
        "revision"           : row["revision"] or 0,
    }


# ---------------------------------------------------------------------------
# review_queue
# ---------------------------------------------------------------------------

def list_review_queue(limit: int = 200) -> list[dict]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT a.id, a.bug_title, a.issue_description, a.user_priority,
                       a.draft_response, a.escalation_reasons, a.severity, a.confidence,
                       a.jira_key, a.jira_url, a.revision,
                       r.created_at AS timestamp, r.status,
                       r.reviewer_note, r.reviewed_by, r.reviewed_at,
                       r.next_step, r.revising
                FROM   review_queue r
                JOIN   analyses     a ON a.id = r.id
                ORDER BY (r.status = 'pending') DESC, r.created_at DESC
                LIMIT  %s
                """,
                (limit,),
            )
            rows = cur.fetchall()

    history = list_review_events([r["id"] for r in rows])
    items = []
    for row in rows:
        item = dict(row)
        item["escalation_reasons"] = json.loads(item["escalation_reasons"] or "[]")
        item["confidence"]         = item["confidence"] or 0.0
        item["severity"]           = item["severity"] or "Unknown"
        item["reviewer_note"]      = item["reviewer_note"] or ""
        item["revision"]           = item["revision"] or 0
        item["revising"]           = bool(item["revising"])
        item["history"]            = history.get(item["id"], [])
        items.append(item)
    return items


def _add_review_event(cur, analysis_id: str, round_: int, action: str, note: str, actor: str | None) -> None:
    cur.execute(
        "INSERT INTO review_events (analysis_id, round, action, note, actor, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (analysis_id, round_, action, note or "", actor, _now()),
    )


def list_review_events(analysis_ids: list[str]) -> dict[str, list[dict]]:
    """Decision history (oldest first) for each analysis id."""
    if not analysis_ids:
        return {}
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT analysis_id, round, action, note, actor, created_at "
                "FROM review_events WHERE analysis_id = ANY(%s) ORDER BY id",
                (list(analysis_ids),),
            )
            rows = cur.fetchall()
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["analysis_id"], []).append(
            {"round": r["round"], "action": r["action"], "note": r["note"] or "",
             "actor": r["actor"], "created_at": r["created_at"]}
        )
    return out


def update_review(
    item_id: str,
    status: str,
    reviewer_note: str = "",
    reviewed_by: str | None = None,
    next_step: str | None = None,
    max_revisions: int = 2,
) -> dict | None:
    """
    Record a reviewer's decision on a PENDING item.

    Returns None if the item does not exist, {"conflict": True, ...} if it was already decided
    (so a double click or two reviewers can't decide twice), otherwise what was recorded.
    A rejection carries next_step: "retry" (the AI drafts a revised answer from the reviewer's note;
    only while fewer than max_revisions rounds were used) or "handoff" (the reviewer takes it from here).
    """
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT r.status, a.revision, a.jira_key, a.jira_url, a.bug_title,
                       a.user_priority, a.confidence
                FROM   review_queue r JOIN analyses a ON a.id = r.id
                WHERE  r.id = %s
                FOR UPDATE OF r
                """,
                (item_id,),
            )
            row = cur.fetchone()
            if row is None:
                return None
            if row["status"] != "pending":
                return {"conflict": True, "status": row["status"]}

            revision = row["revision"] or 0
            if status == "approved":
                next_step = None
            else:
                next_step = next_step if next_step in ("retry", "handoff") else "handoff"
                if next_step == "retry" and revision >= max_revisions:
                    next_step = "handoff"
            revising = (status == "rejected" and next_step == "retry")

            cur.execute(
                """
                UPDATE review_queue
                SET    status = %s, reviewer_note = %s, reviewed_by = %s, reviewed_at = %s,
                       next_step = %s, revising = %s
                WHERE  id = %s
                """,
                (status, reviewer_note, reviewed_by, _now(), next_step, revising, item_id),
            )
            _add_review_event(cur, item_id, revision, status, reviewer_note, reviewed_by)

    return {
        "id": item_id, "status": status, "next_step": next_step, "revision": revision,
        "jira_key": row["jira_key"], "jira_url": row["jira_url"],
        "bug_title": row["bug_title"], "user_priority": row["user_priority"],
        "confidence": row["confidence"] or 0.0,
    }


def finish_revision(analysis_id: str, draft_response: str, confidence: float, evidence: list) -> int | None:
    """
    Store the AI's revised answer and put the item back in the queue for the next review round.
    Returns the new revision number, or None if the analysis is gone.
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE analyses
                SET    draft_response = %s, confidence = %s, evidence = %s, revision = revision + 1
                WHERE  id = %s
                RETURNING revision
                """,
                (draft_response, confidence, json.dumps(evidence, default=str), analysis_id),
            )
            row = cur.fetchone()
            if row is None:
                return None
            cur.execute(
                """
                UPDATE review_queue
                SET    status = 'pending', reviewer_note = '', reviewed_by = NULL, reviewed_at = NULL,
                       next_step = NULL, revising = FALSE, created_at = %s
                WHERE  id = %s
                """,
                (_now(), analysis_id),
            )
            _add_review_event(cur, analysis_id, row[0], "revised", "", "AI")
            return row[0]


def fail_revision(analysis_id: str, reason: str = "") -> None:
    """The AI could not revise the answer: hand the item to the human reviewer."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE review_queue SET revising = FALSE, next_step = 'handoff' "
                "WHERE id = %s AND revising",
                (analysis_id,),
            )
            if cur.rowcount:
                cur.execute("SELECT revision FROM analyses WHERE id = %s", (analysis_id,))
                rev = (cur.fetchone() or [0])[0]
                _add_review_event(cur, analysis_id, rev, "revision_failed", reason, "AI")


def fail_stale_revisions() -> list[str]:
    """At startup: a revision that was running when the server stopped will never finish."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE review_queue SET revising = FALSE, next_step = 'handoff' "
                "WHERE revising RETURNING id"
            )
            ids = [r[0] for r in cur.fetchall()]
            for i in ids:
                _add_review_event(cur, i, 0, "revision_failed", "Interrupted by a server restart", "AI")
            return ids




def save_feedback(
    vote: str,
    analysis_id: str | None = None,
    bug_title: str = "",
    solution_snippet: str = "",
) -> str:
    feedback_id = str(uuid.uuid4())
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO feedback (id, analysis_id, vote, bug_title, solution_snippet, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (analysis_id) DO UPDATE
                    SET vote       = EXCLUDED.vote,
                        created_at = EXCLUDED.created_at
                """,
                (feedback_id, analysis_id or None, vote, bug_title, solution_snippet, _now()),
            )
    return feedback_id


def feedback_summary(recent: int = 10) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*),
                       COALESCE(SUM(CASE WHEN vote = 'up' THEN 1 ELSE 0 END), 0)
                FROM   feedback
                """
            )
            total_row = cur.fetchone()

        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT * FROM feedback ORDER BY created_at DESC LIMIT %s",
                (recent,),
            )
            recents = [dict(r) for r in cur.fetchall()]

    total   = total_row[0]
    upvotes = int(total_row[1])
    return {
        "total"        : total,
        "upvotes"      : upvotes,
        "downvotes"    : total - upvotes,
        "approval_rate": round(upvotes / total * 100, 1) if total else 0.0,
        "recent"       : recents,
    }


# ---------------------------------------------------------------------------
# users
# ---------------------------------------------------------------------------

def create_user(username: str, password_hash: str, role: str) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (username, password_hash, role, is_active, created_at)
                VALUES (%s, %s, %s, TRUE, %s)
                ON CONFLICT (username) DO UPDATE
                    SET password_hash = EXCLUDED.password_hash,
                        role          = EXCLUDED.role,
                        is_active     = TRUE
                """,
                (username, password_hash, role, _now()),
            )


def get_user(username: str) -> dict | None:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT username, password_hash, role, is_active FROM users WHERE username = %s",
                (username,),
            )
            row = cur.fetchone()
    return dict(row) if row else None


def set_user_active(username: str, active: bool) -> bool:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET is_active = %s WHERE username = %s",
                (active, username),
            )
            return cur.rowcount > 0


def list_users() -> list[dict]:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT username, role, is_active, created_at FROM users ORDER BY created_at"
            )
            rows = cur.fetchall()
    return [dict(r) for r in rows]


def list_analyses(limit: int = 50) -> list[dict]:
    """Return recent analyses (admin dashboard)."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, created_at, bug_title, category, severity,
                       escalated, response_time_secs, client_ip
                FROM   analyses
                ORDER  BY created_at DESC
                LIMIT  %s
                """,
                (limit,),
            )
            rows = cur.fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# chat_messages — follow-up conversation for one analysis
# ---------------------------------------------------------------------------

def add_chat_messages(
    analysis_id: str,
    turns: list[tuple[str, str]],
    retry: bool = False,
) -> list[int]:
    """
    Save one exchange (question + answer) in a single transaction, in order.
    Returns the new row ids in the same order. With retry=True the assistant row
    is marked as a retry, so it can't be retried again.
    """
    ids: list[int] = []
    with get_conn() as conn:
        with conn.cursor() as cur:
            for role, content in turns:
                cur.execute(
                    """
                    INSERT INTO chat_messages (analysis_id, role, content, created_at, is_retry)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (analysis_id, role, content, _now(), bool(retry and role == "assistant")),
                )
                ids.append(cur.fetchone()[0])
    return ids


def list_chat_messages(analysis_id: str, limit: int = 100) -> list[dict]:
    """Earlier follow-up messages, oldest first, with the vote (if any) on each answer."""
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, role, content, vote, vote_reason, is_retry
                FROM   chat_messages
                WHERE  analysis_id = %s
                ORDER  BY id
                LIMIT  %s
                """,
                (analysis_id, limit),
            )
            rows = cur.fetchall()
    return [dict(r) for r in rows]


def set_chat_vote(
    analysis_id: str,
    message_id: int,
    vote: str,
    reason: str | None = None,
) -> bool:
    """
    Record 'up' or 'down' (plus a reason for 'down') on one assistant answer.
    Voting again overwrites. Returns False if that answer doesn't belong to this analysis.
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE chat_messages
                SET    vote = %s, vote_reason = %s
                WHERE  id = %s AND analysis_id = %s AND role = 'assistant'
                """,
                (vote, reason if vote == "down" else None, message_id, analysis_id),
            )
            return cur.rowcount > 0