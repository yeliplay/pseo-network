"""SQLite state for the discovery pipeline (WAL for concurrent cron + agent access)."""
from __future__ import annotations

import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "pseo_pipeline.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS keywords(
  id INTEGER PRIMARY KEY, seed_term TEXT, discovered_phrase TEXT UNIQUE,
  intent_pattern TEXT, autocomplete_rank INT, status TEXT DEFAULT 'new', discovered_at TEXT);
CREATE TABLE IF NOT EXISTS entities(
  id INTEGER PRIMARY KEY, category TEXT, name TEXT, slug TEXT, source_url TEXT,
  raw_json TEXT, data_point_count INT, updated_at TEXT, UNIQUE(category, slug));
CREATE TABLE IF NOT EXISTS page_matrix(
  id INTEGER PRIMARY KEY, slug TEXT UNIQUE, page_type TEXT,
  primary_entity_id INT, secondary_entity_id INT, target_keyword TEXT,
  quality_score INT, status TEXT, generated_at TEXT);
CREATE TABLE IF NOT EXISTS run_logs(
  id INTEGER PRIMARY KEY, job_name TEXT, status TEXT, items_processed INT,
  error_message TEXT, timestamp TEXT);
CREATE INDEX IF NOT EXISTS idx_matrix_status ON page_matrix(status);
CREATE INDEX IF NOT EXISTS idx_keywords_status ON keywords(status);
"""


def connect(path: str = DB_PATH) -> sqlite3.Connection:
    """Open DB with WAL mode; create schema if absent."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    con.row_factory = sqlite3.Row
    return con


def slugify(text: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def log(con: sqlite3.Connection, job: str, status: str, items: int = 0, error: str = "") -> None:
    con.execute("INSERT INTO run_logs(job_name,status,items_processed,error_message,timestamp)"
                " VALUES(?,?,?,?,datetime('now'))", (job, status, items, error[:500]))
    con.commit()


def counts(con: sqlite3.Connection) -> dict[str, int]:
    out = {}
    for t in ("keywords", "entities", "page_matrix"):
        out[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    out["matrix_ready"] = con.execute(
        "SELECT COUNT(*) FROM page_matrix WHERE status='ready'").fetchone()[0]
    out["keywords_new"] = con.execute(
        "SELECT COUNT(*) FROM keywords WHERE status='new'").fetchone()[0]
    return out
