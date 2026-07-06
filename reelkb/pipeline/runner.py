from reelkb.db import get_conn
from reelkb.pipeline.download import download_stage
from reelkb.pipeline.queue import enqueue_stage
from reelkb.pipeline.transcribe import transcribe_stage
from reelkb.reels import record_failure, set_status

CHAIN = ["download", "transcribe", "reason"]

STATUS_FOR = {
    "download": "downloading",
    "transcribe": "transcribing",
    "reason": "reasoning",
}


def _not_implemented(name):
    def fn(conn, reel_id):
        raise NotImplementedError(f"stage '{name}' not implemented yet")
    return fn


STAGES = {
    "download": download_stage,
    "transcribe": transcribe_stage,
    "reason": _not_implemented("reason"),
}


def run_stage(stage: str, reel_id: str) -> None:
    conn = get_conn()
    try:
        set_status(conn, reel_id, STATUS_FOR[stage])
        STAGES[stage](conn, reel_id)
        i = CHAIN.index(stage)
        if i + 1 < len(CHAIN):
            enqueue_stage(CHAIN[i + 1], reel_id)
        else:
            set_status(conn, reel_id, "done")
    except Exception as exc:
        record_failure(conn, reel_id, repr(exc))
        raise
    finally:
        conn.close()
