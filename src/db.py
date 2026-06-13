"""SQLite storage layer: connection, schema creation, and insert/query helpers.

Design notes
------------
We use one table for *who* (participants) and one for *what they did*
(responses). This is an "event-style" / long-format schema: one row per
response, and we copy the assigned `condition` onto every response row.

Why store the condition on every response row instead of only once at
assignment time?
  1. Analysis becomes a trivial GROUP BY: "mean estimate by condition" is a
     single query with no joins back to an assignment table.
  2. It is an immutable record of *what the participant actually saw*. If we
     ever change randomization logic later, historical rows still tell the
     truth about the condition that produced that response.
  3. It denormalizes slightly (the condition is redundant if a participant only
     ever has one row per experiment), but for an append-only analytics store
     that trade-off favors simple, fast reads — the standard choice for
     event/telemetry data.

We deliberately collect NO personally identifying information. A participant is
only ever a random `session_uuid`.
"""

import sqlite3
from datetime import datetime, timezone

from src import config


# ---------------------------------------------------------------------------
# Connection
# ---------------------------------------------------------------------------
def get_connection(db_path=None):
    """Open a SQLite connection with sensible defaults.

    - `row_factory = sqlite3.Row` lets us access columns by name (row["status"]).
    - `PRAGMA foreign_keys = ON` enforces the responses->participants foreign key;
      SQLite leaves FK enforcement OFF by default, which silently lets orphan rows
      in, so we turn it on for every connection.
    """
    db_path = db_path or config.DB_PATH
    # Ensure the data/ directory exists before SQLite tries to create the file.
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _utc_now_iso():
    """Current UTC time as an ISO-8601 string.

    We store timestamps as TEXT in UTC. Storing UTC (not local time) avoids
    timezone ambiguity when the app runs on a cloud server in another region.
    """
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
# `IF NOT EXISTS` makes init_db idempotent: running it repeatedly never errors
# and never drops existing data. This is what makes every script re-runnable.
SCHEMA = """
CREATE TABLE IF NOT EXISTS participants (
    id            INTEGER PRIMARY KEY,
    session_uuid  TEXT UNIQUE NOT NULL,   -- the only identifier we ever keep
    started_at    TEXT NOT NULL,
    completed_at  TEXT,
    status        TEXT NOT NULL           -- in_progress | completed | simulated
);

CREATE TABLE IF NOT EXISTS responses (
    id                INTEGER PRIMARY KEY,
    participant_id    INTEGER NOT NULL REFERENCES participants(id),
    experiment_key    TEXT NOT NULL,      -- e.g. 'anchoring' (from config.EXPERIMENTS)
    condition         TEXT NOT NULL,      -- the arm the participant was shown
    prompt_shown      TEXT,               -- exact stimulus text they saw (audit trail)
    response_raw      TEXT,               -- raw answer as a string (e.g. 'sure', '2400')
    response_numeric  REAL,               -- parsed numeric answer when applicable
    response_time_ms  INTEGER,            -- reaction time, for data-quality checks
    created_at        TEXT NOT NULL
);

-- Index the columns we filter/group by most in analysis.
CREATE INDEX IF NOT EXISTS idx_responses_experiment ON responses(experiment_key, condition);
CREATE INDEX IF NOT EXISTS idx_responses_participant ON responses(participant_id);
"""


def init_db(db_path=None):
    """Create the schema if it does not already exist. Safe to call repeatedly."""
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Insert helpers
# ---------------------------------------------------------------------------
def create_participant(session_uuid, status=config.STATUS_IN_PROGRESS, db_path=None):
    """Insert a new participant and return its integer id.

    `INSERT OR IGNORE` + a follow-up SELECT makes this safe if the same
    session_uuid is submitted twice (e.g. a browser refresh): we never create a
    duplicate participant, and we always return the existing id.
    """
    conn = get_connection(db_path)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO participants (session_uuid, started_at, status) VALUES (?, ?, ?)",
            (session_uuid, _utc_now_iso(), status),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id FROM participants WHERE session_uuid = ?", (session_uuid,)
        ).fetchone()
        return row["id"]
    finally:
        conn.close()


def mark_completed(session_uuid, db_path=None):
    """Stamp a participant as completed (sets completed_at + status)."""
    conn = get_connection(db_path)
    try:
        conn.execute(
            "UPDATE participants SET completed_at = ?, status = ? WHERE session_uuid = ?",
            (_utc_now_iso(), config.STATUS_COMPLETED, session_uuid),
        )
        conn.commit()
    finally:
        conn.close()


def insert_response(
    participant_id,
    experiment_key,
    condition,
    prompt_shown=None,
    response_raw=None,
    response_numeric=None,
    response_time_ms=None,
    db_path=None,
):
    """Insert one response row and return its id."""
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            """INSERT INTO responses
               (participant_id, experiment_key, condition, prompt_shown,
                response_raw, response_numeric, response_time_ms, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                participant_id,
                experiment_key,
                condition,
                prompt_shown,
                response_raw,
                response_numeric,
                response_time_ms,
                _utc_now_iso(),
            ),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Query helpers
# ---------------------------------------------------------------------------
def get_participant(session_uuid, db_path=None):
    """Return the participant row for a session_uuid, or None if not found."""
    conn = get_connection(db_path)
    try:
        return conn.execute(
            "SELECT * FROM participants WHERE session_uuid = ?", (session_uuid,)
        ).fetchone()
    finally:
        conn.close()


def get_responses(experiment_key=None, include_simulated=True, db_path=None):
    """Return response rows, optionally filtered by experiment and/or real-only.

    `include_simulated=False` joins to participants and drops any row whose
    participant has status='simulated'. This is the guardrail that keeps
    synthetic data out of *reported* results (the dashboard exposes this as a
    toggle).
    """
    conn = get_connection(db_path)
    try:
        sql = (
            "SELECT r.* FROM responses r "
            "JOIN participants p ON p.id = r.participant_id "
            "WHERE 1=1"
        )
        params = []
        if experiment_key is not None:
            sql += " AND r.experiment_key = ?"
            params.append(experiment_key)
        if not include_simulated:
            sql += " AND p.status != ?"
            params.append(config.STATUS_SIMULATED)
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def count_participants(db_path=None):
    """Total number of participants (handy for quick sanity checks)."""
    conn = get_connection(db_path)
    try:
        return conn.execute("SELECT COUNT(*) AS n FROM participants").fetchone()["n"]
    finally:
        conn.close()
