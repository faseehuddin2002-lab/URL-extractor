import os
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = """
CREATE TABLE IF NOT EXISTS extractions (
    id             BIGSERIAL PRIMARY KEY,
    requested_url  TEXT        NOT NULL,
    final_url      TEXT,
    canonical_url  TEXT,
    title          TEXT,
    content        TEXT,
    word_count     INTEGER     NOT NULL DEFAULT 0,
    status         TEXT        NOT NULL CHECK (status IN ('success','empty','fetch_error')),
    error          TEXT,
    http_status    INTEGER,
    content_type   TEXT,
    metadata       JSONB       NOT NULL DEFAULT '{}'::jsonb,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_extractions_created ON extractions (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_extractions_canonical ON extractions (canonical_url);
"""

COLS = ("id, requested_url, final_url, canonical_url, title, content, word_count, "
        "status, error, http_status, content_type, metadata, created_at")


def _dsn() -> str:
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is not set")
    return dsn


def connect():
    return psycopg.connect(_dsn(), row_factory=dict_row, connect_timeout=5)


def init_db():
    with connect() as conn:
        conn.execute(SCHEMA)


def insert(rec: dict) -> dict:
    with connect() as conn:
        row = conn.execute(
            f"""INSERT INTO extractions
            (requested_url, final_url, canonical_url, title, content, word_count,
             status, error, http_status, content_type, metadata)
            VALUES (%(requested_url)s, %(final_url)s, %(canonical_url)s, %(title)s,
                    %(content)s, %(word_count)s, %(status)s, %(error)s,
                    %(http_status)s, %(content_type)s, %(metadata)s)
            RETURNING {COLS}""",
            {**rec, "metadata": Jsonb(rec.get("metadata") or {})},
        ).fetchone()
        return row


def get(rec_id: int):
    with connect() as conn:
        return conn.execute(f"SELECT {COLS} FROM extractions WHERE id=%s", (rec_id,)).fetchone()


def list_recent(limit: int = 25):
    with connect() as conn:
        return conn.execute(
            "SELECT id, requested_url, canonical_url, title, word_count, status, error, created_at "
            "FROM extractions ORDER BY created_at DESC LIMIT %s", (limit,)).fetchall()
