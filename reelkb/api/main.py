from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel

from reelkb.db import get_conn
from reelkb.search import keyword_search

app = FastAPI(title="Reel KB")


def db():
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()


def _jsonable(row: dict) -> dict:
    return {k: (str(v) if k in ("id", "reel_id") else v) for k, v in row.items()}


@app.get("/reels")
def list_reels(status: str | None = None, limit: int = Query(50, ge=1, le=200), conn=Depends(db)):
    if status:
        rows = conn.execute(
            "SELECT * FROM reels WHERE status = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (status, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM reels ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_jsonable(r) for r in rows]


@app.get("/reels/{reel_id}")
def reel_detail(reel_id: str, conn=Depends(db)):
    reel = conn.execute("SELECT * FROM reels WHERE id = ?", (reel_id,)).fetchone()
    if not reel:
        raise HTTPException(status_code=404, detail="reel not found")
    card = conn.execute(
        "SELECT reel_id, title, one_line_summary, detailed_summary, main_topic, "
        "content_type, card_json FROM knowledge_cards WHERE reel_id = ?",
        (reel_id,),
    ).fetchone()
    transcript = conn.execute(
        "SELECT reel_id, language, full_text FROM reel_transcripts WHERE reel_id = ?",
        (reel_id,),
    ).fetchone()
    return {
        "reel": _jsonable(reel),
        "card": _jsonable(card) if card else None,
        "transcript": _jsonable(transcript) if transcript else None,
    }


@app.get("/search")
def search(q: str = "", conn=Depends(db)):
    return [_jsonable(r) for r in keyword_search(conn, q)]


@app.get("/stats")
def stats(conn=Depends(db)):
    rows = conn.execute(
        "SELECT status, count(*) AS n FROM reels GROUP BY status"
    ).fetchall()
    counts = {r["status"]: r["n"] for r in rows}
    return {"counts": counts, "total": sum(counts.values())}


class NoteIn(BaseModel):
    body: str


@app.post("/reels/{reel_id}/notes", status_code=201)
def add_note(reel_id: str, note: NoteIn, conn=Depends(db)):
    reel = conn.execute("SELECT id FROM reels WHERE id = ?", (reel_id,)).fetchone()
    if not reel:
        raise HTTPException(status_code=404, detail="reel not found")
    row = conn.execute(
        "INSERT INTO notes (reel_id, body) VALUES (?, ?) RETURNING id, reel_id, body, created_at",
        (reel_id, note.body),
    ).fetchone()
    conn.commit()
    return _jsonable(row)
