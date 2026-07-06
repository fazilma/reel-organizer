import json

from reelkb.ollama_client import chat_json
from reelkb.reels import get_reel

CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "one_line_summary": {"type": "string"},
        "detailed_summary": {"type": "string"},
        "main_topic": {"type": "string"},
        "content_type": {
            "type": "string",
            "enum": [
                "tutorial", "review", "meme", "news", "ad",
                "opinion", "motivational", "entertainment", "other",
            ],
        },
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "title", "one_line_summary", "detailed_summary",
        "main_topic", "content_type", "tags",
    ],
}

PROMPT_TEMPLATE = """You are building a personal knowledge base from saved Instagram Reels.
Analyze this reel and produce a structured knowledge card as JSON.

Creator: {creator}
Caption: {caption}
Hashtags: {hashtags}
Transcript:
{transcript}

Rules:
- title: a short, specific, searchable title (not clickbait).
- one_line_summary: one sentence, what the reel teaches or shows.
- detailed_summary: 2-5 sentences covering the key points.
- main_topic: the single dominant topic.
- content_type: the best-fitting category.
- tags: 3-8 short lowercase topical tags (technologies, concepts, domains).
"""


def reason_stage(conn, reel_id: str) -> None:
    reel = get_reel(conn, reel_id)
    tr = conn.execute(
        "SELECT full_text FROM reel_transcripts WHERE reel_id = %s", (reel_id,)
    ).fetchone()
    transcript = (tr["full_text"] if tr else "") or "(no speech detected)"

    prompt = PROMPT_TEMPLATE.format(
        creator=reel["creator_username"] or "unknown",
        caption=reel["caption"] or "(none)",
        hashtags=" ".join(reel["hashtags"] or []) or "(none)",
        transcript=transcript[:8000],
    )
    card = chat_json(prompt, CARD_SCHEMA)
    save_card(conn, reel_id, card)


def save_card(conn, reel_id: str, card: dict) -> None:
    conn.execute(
        "INSERT INTO knowledge_cards "
        "(reel_id, title, one_line_summary, detailed_summary, main_topic, content_type, card_json) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (reel_id) DO UPDATE SET "
        "title = EXCLUDED.title, one_line_summary = EXCLUDED.one_line_summary, "
        "detailed_summary = EXCLUDED.detailed_summary, main_topic = EXCLUDED.main_topic, "
        "content_type = EXCLUDED.content_type, card_json = EXCLUDED.card_json",
        (
            reel_id, card["title"], card["one_line_summary"], card["detailed_summary"],
            card["main_topic"], card["content_type"], json.dumps(card),
        ),
    )
    for raw in card.get("tags", []):
        name = raw.strip().lower()
        if not name:
            continue
        tag = conn.execute(
            "INSERT INTO tags (name, type) VALUES (%s, 'keyword') "
            "ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name RETURNING id",
            (name,),
        ).fetchone()
        conn.execute(
            "INSERT INTO reel_tags (reel_id, tag_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (reel_id, tag["id"]),
        )
    conn.commit()
