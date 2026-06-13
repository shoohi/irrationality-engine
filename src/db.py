"""Storage layer: schema + insert/query helpers, backend-agnostic.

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
     ever change randomization logic later, historical rows still tell the truth.
  3. It denormalizes slightly, but for an append-only analytics store that
     trade-off favors simple, fast reads — standard for event/telemetry data.

We deliberately collect NO personally identifying information. A participant is
only ever a random `session_uuid`.

Backend portability (SQLAlchemy Core)
-------------------------------------
The app stores data in SQLite locally, but on Streamlit Cloud SQLite is
ephemeral, so production uses hosted Postgres. Rather than hand-write two SQL
dialects, we describe the schema once with SQLAlchemy Core and let it emit
dialect-correct SQL (e.g. INTEGER autoincrement vs SERIAL) and use bound
parameters that work on both. The backend is chosen by a connection URL:
  - explicit sqlite file path (tests pass this) -> sqlite,
  - else env var DATABASE_URL (set from Streamlit secrets in the cloud),
  - else the default local sqlite file.
Query helpers return dict-like RowMapping objects so callers keep using
row["column"] exactly as before.
"""

import os
from datetime import datetime, timezone

from sqlalchemy import (
    MetaData, Table, Column, Integer, Float, String, ForeignKey, Index,
    create_engine, insert, select, update, delete, func, event,
)
from sqlalchemy.engine import Engine

from src import config


# ---------------------------------------------------------------------------
# Schema (described once, portable across SQLite and Postgres)
# ---------------------------------------------------------------------------
metadata = MetaData()

participants = Table(
    "participants", metadata,
    Column("id", Integer, primary_key=True),        # SERIAL on Postgres, AUTOINCREMENT on SQLite
    Column("session_uuid", String, unique=True, nullable=False),  # only identifier we keep
    Column("started_at", String, nullable=False),
    Column("completed_at", String),
    Column("status", String, nullable=False),        # in_progress | completed | simulated
)

responses = Table(
    "responses", metadata,
    Column("id", Integer, primary_key=True),
    Column("participant_id", Integer, ForeignKey("participants.id"), nullable=False),
    Column("experiment_key", String, nullable=False),
    Column("condition", String, nullable=False),     # the arm the participant was shown
    Column("prompt_shown", String),                  # exact stimulus text (audit trail)
    Column("response_raw", String),                  # raw answer as a string
    Column("response_numeric", Float),               # parsed numeric answer when applicable
    Column("response_time_ms", Integer),
    Column("created_at", String, nullable=False),
    Index("idx_responses_experiment", "experiment_key", "condition"),
    Index("idx_responses_participant", "participant_id"),
)


# ---------------------------------------------------------------------------
# Engine resolution + caching
# ---------------------------------------------------------------------------
_ENGINES = {}  # url -> Engine, so we reuse one pooled engine per backend


def _resolve_url(db_path=None):
    """Pick the connection URL. Precedence: explicit path > env > default sqlite."""
    if db_path is not None:
        return f"sqlite:///{db_path}"
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        # Supabase/Heroku-style URLs start with postgres:// or postgresql://;
        # SQLAlchemy wants an explicit driver, so normalize to psycopg2.
        if env_url.startswith("postgres://"):
            env_url = "postgresql+psycopg2://" + env_url[len("postgres://"):]
        elif env_url.startswith("postgresql://"):
            env_url = "postgresql+psycopg2://" + env_url[len("postgresql://"):]
        return env_url
    return f"sqlite:///{config.DB_PATH}"


def get_engine(db_path=None):
    """Return a cached SQLAlchemy Engine for the resolved backend."""
    url = _resolve_url(db_path)
    if url not in _ENGINES:
        if url.startswith("sqlite"):
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        _ENGINES[url] = create_engine(url, future=True)
    return _ENGINES[url]


# SQLite doesn't enforce foreign keys unless told to, per-connection. Turn it on
# for any SQLite connection so responses can't reference a missing participant.
@event.listens_for(Engine, "connect")
def _enable_sqlite_fk(dbapi_conn, _rec):
    if dbapi_conn.__class__.__module__.startswith("sqlite3"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


def _utc_now_iso():
    """Current UTC time as an ISO-8601 string (UTC avoids timezone ambiguity)."""
    return datetime.now(timezone.utc).isoformat()


def init_db(db_path=None):
    """Create the schema if absent. Idempotent — safe to call repeatedly."""
    metadata.create_all(get_engine(db_path))


# ---------------------------------------------------------------------------
# Insert helpers
# ---------------------------------------------------------------------------
def create_participant(session_uuid, status=config.STATUS_IN_PROGRESS,
                       completed_at=None, db_path=None):
    """Insert a participant (or return the existing id for this session_uuid).

    We select-then-insert inside one transaction instead of a dialect-specific
    UPSERT, so a refresh that resubmits the same session_uuid never creates a
    duplicate and always returns the same id.
    """
    engine = get_engine(db_path)
    with engine.begin() as conn:
        existing = conn.execute(
            select(participants.c.id).where(participants.c.session_uuid == session_uuid)
        ).scalar()
        if existing is not None:
            return existing
        return conn.execute(
            insert(participants).values(
                session_uuid=session_uuid, started_at=_utc_now_iso(),
                completed_at=completed_at, status=status,
            ).returning(participants.c.id)
        ).scalar()


def mark_completed(session_uuid, db_path=None):
    """Stamp a participant as completed (sets completed_at + status)."""
    with get_engine(db_path).begin() as conn:
        conn.execute(
            update(participants)
            .where(participants.c.session_uuid == session_uuid)
            .values(completed_at=_utc_now_iso(), status=config.STATUS_COMPLETED)
        )


def insert_response(participant_id, experiment_key, condition, prompt_shown=None,
                    response_raw=None, response_numeric=None, response_time_ms=None,
                    created_at=None, db_path=None):
    """Insert one response row and return its id."""
    with get_engine(db_path).begin() as conn:
        return conn.execute(
            insert(responses).values(
                participant_id=participant_id, experiment_key=experiment_key,
                condition=condition, prompt_shown=prompt_shown,
                response_raw=response_raw, response_numeric=response_numeric,
                response_time_ms=response_time_ms,
                created_at=created_at or _utc_now_iso(),
            ).returning(responses.c.id)
        ).scalar()


def bulk_insert_simulated(records, db_path=None):
    """Insert many simulated participants + their responses in ONE transaction.

    `records` is a list of (participant_values, [response_values_without_pid]).
    Used by src/simulate.py so generating hundreds of participants is fast and
    atomic. Each participant is stamped status='simulated' by the caller.
    """
    engine = get_engine(db_path)
    with engine.begin() as conn:
        for p_vals, resp_list in records:
            pid = conn.execute(
                insert(participants).values(**p_vals).returning(participants.c.id)
            ).scalar()
            if resp_list:
                conn.execute(insert(responses),
                             [{**r, "participant_id": pid} for r in resp_list])


# ---------------------------------------------------------------------------
# Query helpers (return dict-like RowMapping so callers use row["col"])
# ---------------------------------------------------------------------------
def get_participant(session_uuid, db_path=None):
    """Return the participant row mapping for a session_uuid, or None."""
    with get_engine(db_path).connect() as conn:
        row = conn.execute(
            select(participants).where(participants.c.session_uuid == session_uuid)
        ).mappings().first()
        return row


def get_responses(experiment_key=None, include_simulated=True,
                  simulated_only=False, db_path=None):
    """Return response row mappings, optionally filtered by experiment / status.

    - include_simulated=False drops simulated rows — the guardrail that keeps
      synthetic data out of reported results.
    - simulated_only=True returns ONLY simulated rows (used by the simulator's
      ground-truth summary).
    """
    stmt = select(responses).select_from(
        responses.join(participants, participants.c.id == responses.c.participant_id)
    )
    if experiment_key is not None:
        stmt = stmt.where(responses.c.experiment_key == experiment_key)
    if simulated_only:
        stmt = stmt.where(participants.c.status == config.STATUS_SIMULATED)
    elif not include_simulated:
        stmt = stmt.where(participants.c.status != config.STATUS_SIMULATED)
    with get_engine(db_path).connect() as conn:
        return conn.execute(stmt).mappings().all()


def count_participants(db_path=None):
    """Total number of participants."""
    with get_engine(db_path).connect() as conn:
        return conn.execute(select(func.count()).select_from(participants)).scalar()


def count_by_status(db_path=None):
    """{status: n} — used by the dashboard's real-vs-simulated tallies."""
    with get_engine(db_path).connect() as conn:
        rows = conn.execute(
            select(participants.c.status, func.count())
            .group_by(participants.c.status)
        ).all()
    return {status: n for status, n in rows}


def clear_simulated(db_path=None):
    """Delete all simulated participants and their responses. Returns count.

    Only ever touches status='simulated' rows, so real data is untouchable here.
    """
    engine = get_engine(db_path)
    with engine.begin() as conn:
        ids = conn.execute(
            select(participants.c.id).where(participants.c.status == config.STATUS_SIMULATED)
        ).scalars().all()
        if ids:
            conn.execute(delete(responses).where(responses.c.participant_id.in_(ids)))
            conn.execute(delete(participants).where(participants.c.id.in_(ids)))
        return len(ids)


def delete_participant(participant_id, db_path=None):
    """Delete a single participant and its responses (used by check_setup cleanup)."""
    with get_engine(db_path).begin() as conn:
        conn.execute(delete(responses).where(responses.c.participant_id == participant_id))
        conn.execute(delete(participants).where(participants.c.id == participant_id))
