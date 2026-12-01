import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path

# Lists (e.g. hashtags) are stored as JSON text; columns declared JSON decode back on read.
sqlite3.register_adapter(list, json.dumps)
sqlite3.register_adapter(datetime, datetime.isoformat)
sqlite3.register_converter("JSON", json.loads)


def _dict_row(cursor, row):
    return {col[0]: value for col, value in zip(cursor.description, row)}


def get_conn(path: str | None = None) -> sqlite3.Connection:
    db_path = path or os.environ.get("DATABASE_PATH", "data/reelkb.db")
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI can run a request's dependency and handler on different threads.
    conn = sqlite3.connect(
        db_path, timeout=30, detect_types=sqlite3.PARSE_DECLTYPES, check_same_thread=False
    )
    conn.row_factory = _dict_row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")  # lets the API read while a worker writes
    return conn


def apply_schema(conn: sqlite3.Connection, schema_path: str | Path = "db/schema.sql") -> None:
    root = Path(__file__).resolve().parent.parent
    conn.executescript((root / schema_path).read_text())
