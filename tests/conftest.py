import pytest


@pytest.fixture
def test_db(tmp_path, monkeypatch):
    """A fresh SQLite file per test, with the schema applied; the API reads it via DATABASE_PATH."""
    from reelkb.db import apply_schema, get_conn

    path = str(tmp_path / "test.db")
    c = get_conn(path)
    apply_schema(c)
    c.close()
    monkeypatch.setenv("DATABASE_PATH", path)
    return path


@pytest.fixture
def conn(test_db):
    from reelkb.db import get_conn

    c = get_conn(test_db)
    yield c
    c.close()
