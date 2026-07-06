import pytest

from reelkb.pipeline import runner
from reelkb.reels import get_reel, insert_reel


@pytest.fixture
def calls(monkeypatch):
    made = {"stages": [], "enqueued": []}
    monkeypatch.setitem(runner.STAGES, "download", lambda c, r: made["stages"].append("download"))
    monkeypatch.setitem(runner.STAGES, "transcribe", lambda c, r: made["stages"].append("transcribe"))
    monkeypatch.setitem(runner.STAGES, "reason", lambda c, r: made["stages"].append("reason"))
    monkeypatch.setattr(runner, "enqueue_stage", lambda s, r: made["enqueued"].append(s))
    return made


def test_stage_success_chains_to_next(conn, calls, monkeypatch):
    monkeypatch.setattr(runner, "get_conn", lambda: conn)
    monkeypatch.setattr(conn, "close", lambda: None)
    rid = insert_reel(conn, "RUN1", "https://www.instagram.com/reel/RUN1/")
    runner.run_stage("download", rid)
    assert calls["stages"] == ["download"]
    assert calls["enqueued"] == ["transcribe"]


def test_last_stage_marks_done(conn, calls, monkeypatch):
    monkeypatch.setattr(runner, "get_conn", lambda: conn)
    monkeypatch.setattr(conn, "close", lambda: None)
    rid = insert_reel(conn, "RUN2", "https://www.instagram.com/reel/RUN2/")
    runner.run_stage("reason", rid)
    assert calls["enqueued"] == []
    assert get_reel(conn, rid)["status"] == "done"


def test_stage_failure_records_and_reraises(conn, calls, monkeypatch):
    monkeypatch.setattr(runner, "get_conn", lambda: conn)
    monkeypatch.setattr(conn, "close", lambda: None)
    monkeypatch.setitem(
        runner.STAGES, "download",
        lambda c, r: (_ for _ in ()).throw(RuntimeError("dl failed")),
    )
    rid = insert_reel(conn, "RUN3", "https://www.instagram.com/reel/RUN3/")
    with pytest.raises(RuntimeError):
        runner.run_stage("download", rid)
    reel = get_reel(conn, rid)
    assert reel["status"] == "failed"
    assert "dl failed" in reel["last_error"]
    assert calls["enqueued"] == []
