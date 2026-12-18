"""
load_tickets_postgres.py
------------------------
One-time load of the JIRA CSV into PostgreSQL, so the ticket lookup and keyword-search
tools work on Railway (a 200 MB SQLite file can't be shipped through git).

Builds:
  tickets       — primary key on `key`                       → exact lookup
  tickets.tsv   — generated tsvector column + GIN index      → ranked full-text keyword search

Safe to re-run, and RESUMABLE: the upload is committed chunk by chunk, so if the
connection drops or the disk fills during the index build, run it again with --resume
and it continues instead of re-uploading everything:

    python load_tickets_postgres.py            # fresh load (drops any half-finished tickets_new)
    python load_tickets_postgres.py --resume   # continue after a failure

The finished table is built under a temporary name and swapped in inside one transaction,
so a running app keeps reading the old table until the new one is complete.

Each ticket's discussion is cut to DISCUSSION_CHARS characters (the app shows at most 4,000
of it), which keeps the table, its search vectors and the index small.

Reads DATABASE_URL from the environment. To load into Railway from your laptop, open the
private tunnel first (`railway connect <postgres-service> --tunnel-only`) and use the URL
it prints. Keep that URL out of chat and out of git.
"""

import csv
import io
import os
import sys
import time

import pandas as pd
import psycopg2
from psycopg2 import errors
from dotenv import load_dotenv

load_dotenv()

CSV_PATH     = os.environ.get("JIRA_CSV_PATH", "../jira_demo.csv")
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://localhost/buganalyzer")
CHUNK        = 10_000          # CSV rows per committed chunk
DISCUSSION_CHARS = 20_000      # stored AND indexed; the app displays at most 4,000


def _clean(value) -> str:
    # Postgres text cannot contain NUL bytes
    return str(value if value is not None else "").replace("\x00", "")


def _comment(cur) -> str | None:
    cur.execute("SELECT obj_description(to_regclass('tickets_new'), 'pg_class')")
    row = cur.fetchone()
    return row[0] if row else None


def _size(cur, rel: str) -> str:
    cur.execute("SELECT pg_size_pretty(pg_total_relation_size(%s))", (rel,))
    return cur.fetchone()[0]


def _create_table(cur) -> None:
    cur.execute("DROP TABLE IF EXISTS tickets_new")
    cur.execute(f"""
        CREATE TABLE tickets_new (
            key        TEXT PRIMARY KEY,
            summary    TEXT,
            priority   TEXT,
            resolution TEXT,
            discussion TEXT,
            tsv        TSVECTOR GENERATED ALWAYS AS (
                to_tsvector('english',
                    coalesce(summary, '') || ' ' || coalesce(discussion, ''))
            ) STORED
        )
    """)
    cur.execute("COMMENT ON TABLE tickets_new IS 'chunks:0'")


def load_phase(conn, resume: bool, t0: float) -> int:
    """Upload the CSV in committed chunks. Returns the number of tickets loaded."""
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('tickets_new') IS NOT NULL")
        exists = cur.fetchone()[0]
        state  = _comment(cur) if exists else None

        if resume and exists and state and state.startswith("loaded:"):
            total = int(state.split(":")[1])
            print(f"Upload already complete ({total:,} tickets) — skipping to the index step.")
            return total

        seen: set[str] = set()
        chunks_done = 0
        if resume and exists and state and state.startswith("chunks:"):
            chunks_done = int(state.split(":")[1])
            cur.execute("SELECT key FROM tickets_new")
            seen = {r[0] for r in cur.fetchall()}
            print(f"Resuming after chunk {chunks_done} ({len(seen):,} tickets already uploaded).")
        else:
            if exists:
                print("Discarding the half-finished tickets_new and starting over.")
            _create_table(cur)
        conn.commit()

    print(f"Loading {CSV_PATH} → tickets_new")
    total = len(seen)
    for i, chunk in enumerate(pd.read_csv(CSV_PATH, chunksize=CHUNK, dtype=str, keep_default_na=False)):
        if i < chunks_done:
            continue                                   # already in the table
        buf    = io.StringIO()
        writer = csv.writer(buf)
        for r in chunk.to_dict("records"):
            key = _clean(r.get("key", "")).strip().upper()
            if not key or key in seen:                 # skip blank and duplicate keys (first one wins)
                continue
            seen.add(key)
            writer.writerow([
                key,
                _clean(r.get("summary", "")),
                _clean(r.get("priority.name", "")),
                _clean(r.get("resolution.name", "")),
                _clean(r.get("comments_text", ""))[:DISCUSSION_CHARS],
            ])
            total += 1
        buf.seek(0)
        with conn.cursor() as cur:
            cur.copy_expert(
                "COPY tickets_new (key, summary, priority, resolution, discussion) "
                "FROM STDIN WITH (FORMAT csv)", buf)
            cur.execute(f"COMMENT ON TABLE tickets_new IS 'chunks:{i + 1}'")
        conn.commit()                                  # this chunk is now safe
        print(f"  {total:,} tickets  ({time.time() - t0:.0f}s)", end="\r", flush=True)

    with conn.cursor() as cur:
        cur.execute(f"COMMENT ON TABLE tickets_new IS 'loaded:{total}'")
        print(f"\nUpload complete: {total:,} tickets, table size so far {_size(cur, 'tickets_new')}.")
    conn.commit()
    return total


def index_and_swap(conn, total: int, t0: float) -> None:
    with conn.cursor() as cur:
        print("Building the search index (this can take a few minutes) ...")
        cur.execute("SET maintenance_work_mem = '256MB'")   # fewer temp files on disk
        cur.execute("CREATE INDEX IF NOT EXISTS tickets_new_tsv_idx ON tickets_new USING GIN (tsv)")
        print(f"Table + index size: {_size(cur, 'tickets_new')}")
    conn.commit()

    with conn.cursor() as cur:
        # Swap in atomically: readers see the old table until this transaction commits
        cur.execute("DROP TABLE IF EXISTS tickets")
        cur.execute("ALTER TABLE tickets_new RENAME TO tickets")
        cur.execute("ALTER INDEX tickets_new_tsv_idx RENAME TO tickets_tsv_idx")
        cur.execute("ALTER INDEX tickets_new_pkey RENAME TO tickets_pkey")
        cur.execute("COMMENT ON TABLE tickets IS NULL")
    conn.commit()
    with conn.cursor() as cur:
        cur.execute("ANALYZE tickets")
    conn.commit()
    print(f"Done in {time.time() - t0:.0f}s — {total:,} tickets in table 'tickets'.")


def main(resume: bool = False) -> None:
    t0 = time.time()
    conn = psycopg2.connect(DATABASE_URL)
    try:
        total = load_phase(conn, resume, t0)
        index_and_swap(conn, total, t0)
    except errors.DiskFull:
        conn.rollback()
        print(
            "\n\nThe database disk is full. Your upload is saved. Free space or enlarge the\n"
            "Postgres volume in Railway (Postgres service → volume → Grow), then run:\n"
            "    python load_tickets_postgres.py --resume",
            file=sys.stderr)
        sys.exit(1)
    except Exception:
        conn.rollback()
        print("\n\nFailed. If the upload had started, run again with --resume to continue.", file=sys.stderr)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    if not os.path.exists(CSV_PATH):
        sys.exit(f"CSV not found: {CSV_PATH} (set JIRA_CSV_PATH)")
    main(resume="--resume" in sys.argv[1:])