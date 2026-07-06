import json

import pytest
from fastapi.testclient import TestClient

from reelkb.reels import insert_reel, set_status


@pytest.fixture
def client(test_db):
    from reelkb.api.main import app

    return TestClient(app)


def _seed(conn):
    rid = insert_reel(conn, "API1", "https://www.instagram.com/reel/API1/")
    conn.execute(
        "INSERT INTO knowledge_cards (reel_id, title, one_line_summary, detailed_summary, "
        "main_topic, content_type, card_json) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (rid, "Docker Compose Basics", "Compose in one minute", "Full compose walkthrough",
         "docker", "tutorial", json.dumps({})),
    )
    conn.execute(
        "INSERT INTO reel_transcripts (reel_id, full_text) VALUES (%s, %s)",
        (rid, "docker compose up"),
    )
    conn.commit()
    set_status(conn, rid, "done")
    return rid


def test_list_and_detail(client, conn):
    rid = _seed(conn)
    resp = client.get("/reels")
    assert resp.status_code == 200
    assert any(r["id"] == rid for r in resp.json())

    detail = client.get(f"/reels/{rid}").json()
    assert detail["card"]["title"] == "Docker Compose Basics"
    assert detail["transcript"]["full_text"] == "docker compose up"

    assert client.get("/reels/00000000-0000-0000-0000-000000000000").status_code == 404


def test_search_endpoint(client, conn):
    _seed(conn)
    results = client.get("/search", params={"q": "docker compose"}).json()
    assert results and results[0]["title"] == "Docker Compose Basics"


def test_stats_and_notes(client, conn):
    rid = _seed(conn)
    stats = client.get("/stats").json()
    assert stats["counts"].get("done", 0) >= 1
    assert stats["total"] >= 1

    resp = client.post(f"/reels/{rid}/notes", json={"body": "great explainer"})
    assert resp.status_code == 201
    assert resp.json()["body"] == "great explainer"


def test_reels_limit_is_bounded(client, conn):
    _seed(conn)
    assert client.get("/reels", params={"limit": 0}).status_code == 422
    assert client.get("/reels", params={"limit": 100000}).status_code == 422
    assert client.get("/reels", params={"limit": 1}).status_code == 200
