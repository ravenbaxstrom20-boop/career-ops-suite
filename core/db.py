import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "career_ops.sqlite"

def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def _add_column_if_missing(conn, table: str, column: str, col_def: str):
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")

def init_db():
    with get_conn() as conn:
        # Create baseline table (safe if it already exists)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT,
            title TEXT,
            notes TEXT,
            job_description TEXT
        );
        """)

        # Migrate: add new columns if they don't exist yet
        _add_column_if_missing(conn, "jobs", "status", "TEXT DEFAULT 'Saved'")
        _add_column_if_missing(conn, "jobs", "date_applied", "TEXT")
        _add_column_if_missing(conn, "jobs", "next_followup", "TEXT")
        _add_column_if_missing(conn, "jobs", "link", "TEXT")
        _add_column_if_missing(conn, "jobs", "salary_range", "TEXT")
        _add_column_if_missing(conn, "jobs", "fit_score", "INTEGER")
        _add_column_if_missing(conn, "jobs", "fit_hits", "TEXT")
        _add_column_if_missing(conn, "jobs", "fit_misses", "TEXT")
        _add_column_if_missing(conn, "jobs", "tailored_bullets", "TEXT")
