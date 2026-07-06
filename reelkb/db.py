import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def get_conn(dsn: str | None = None) -> psycopg.Connection:
    url = dsn or os.environ.get(
        "DATABASE_URL", "postgresql://reelkb:reelkb@localhost:5432/reelkb"
    )
    return psycopg.connect(url, row_factory=dict_row)


def apply_schema(conn: psycopg.Connection, schema_path: str | Path = "db/schema.sql") -> None:
    root = Path(__file__).resolve().parent.parent
    sql = (root / schema_path).read_text()
    conn.execute(sql)
    conn.commit()
