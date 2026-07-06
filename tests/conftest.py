import os

import psycopg
import pytest

ADMIN_URL = os.environ.get(
    "DATABASE_ADMIN_URL", "postgresql://reelkb:reelkb@localhost:5432/reelkb"
)
TEST_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://reelkb:reelkb@localhost:5432/reelkb_test"
)


@pytest.fixture(scope="session")
def test_db():
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        exists = admin.execute(
            "SELECT 1 FROM pg_database WHERE datname='reelkb_test'"
        ).fetchone()
        if not exists:
            admin.execute("CREATE DATABASE reelkb_test")
    from reelkb.db import apply_schema, get_conn

    c = get_conn(TEST_URL)
    apply_schema(c)
    c.close()
    os.environ["DATABASE_URL"] = TEST_URL
    return TEST_URL


@pytest.fixture
def conn(test_db):
    from reelkb.db import get_conn

    c = get_conn(test_db)
    yield c
    c.rollback()
    c.execute(
        "TRUNCATE reels, tags, collections, chat_messages RESTART IDENTITY CASCADE"
    )
    c.commit()
    c.close()
