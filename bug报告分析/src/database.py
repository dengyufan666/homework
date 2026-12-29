"""SQLite 存储层：核心数据库 data/requests_issues.db，核心表 issues。"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from .config import DB_PATH, DB_TABLE
from .models import Issue

CREATE_SQL = f"""
CREATE TABLE IF NOT EXISTS {DB_TABLE} (
    number            INTEGER PRIMARY KEY,
    title             TEXT NOT NULL,
    body              TEXT,
    state             TEXT NOT NULL,
    state_reason      TEXT,
    created_at        TEXT NOT NULL,
    closed_at         TEXT,
    updated_at        TEXT,
    comments          INTEGER DEFAULT 0,
    labels            TEXT,
    author            TEXT,
    author_association TEXT,
    milestone         TEXT,
    reactions_total   INTEGER DEFAULT 0,
    locked            INTEGER DEFAULT 0,
    is_pr             INTEGER DEFAULT 0,
    title_length      INTEGER DEFAULT 0,
    body_length       INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_issues_created ON {DB_TABLE}(created_at);
CREATE INDEX IF NOT EXISTS idx_issues_state ON {DB_TABLE}(state);
"""

COLUMNS = (
    "number, title, body, state, state_reason, created_at, closed_at, updated_at, "
    "comments, labels, author, author_association, milestone, reactions_total, "
    "locked, is_pr, title_length, body_length"
)

INSERT_SQL = (
    f"INSERT OR REPLACE INTO {DB_TABLE} ({COLUMNS}) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(CREATE_SQL)
    conn.commit()


def save_issues(
    db_path: Path, issues: Iterable[Issue], reset: bool = True
) -> int:
    """把 Issue 写入 issues 表；reset=True 时先清空旧数据。"""
    issues = list(issues)
    conn = connect(db_path)
    try:
        init_db(conn)
        if reset:
            conn.execute(f"DELETE FROM {DB_TABLE}")
        conn.executemany(INSERT_SQL, [it.to_db_tuple() for it in issues])
        conn.commit()
    finally:
        conn.close()
    return len(issues)


def load_issues(db_path: Path = DB_PATH) -> list[Issue]:
    """按编号升序读出全部 issue。"""
    conn = connect(db_path)
    try:
        init_db(conn)
        rows = conn.execute(
            f"SELECT {COLUMNS} FROM {DB_TABLE} ORDER BY number ASC"
        ).fetchall()
    finally:
        conn.close()
    return [Issue.from_db_row(tuple(r)) for r in rows]


def count_issues(db_path: Path = DB_PATH) -> int:
    conn = connect(db_path)
    try:
        init_db(conn)
        return int(conn.execute(f"SELECT COUNT(*) FROM {DB_TABLE}").fetchone()[0])
    finally:
        conn.close()


def query_scalar(db_path: Path, sql: str, params: tuple = ()) -> object:
    """执行单值查询（便于测试与外部核对）。"""
    conn = connect(db_path)
    try:
        init_db(conn)
        row = conn.execute(sql, params).fetchone()
        return row[0] if row is not None else None
    finally:
        conn.close()