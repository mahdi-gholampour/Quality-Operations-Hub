"""Explicit SQLite connections and write transactions."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path):
    uri = Path(path).resolve().as_uri() + "?mode=rw"
    conn = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


@contextmanager
def connection(path):
    conn = connect(path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def write(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def initialize(path):
    path = Path(path)
    # Exclusive creation: never overwrite an existing database.
    with path.open("xb"):
        pass
    try:
        with connection(path) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def require_schema(path):
    with connection(path) as conn:
        if conn.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Unsupported database schema; initialize a new demo database.")
