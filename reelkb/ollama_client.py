import json

import httpx

from reelkb.config import OLLAMA_BASE_URL, OLLAMA_LLM_MODEL


def chat_json(prompt: str, schema: dict, model: str | None = None) -> dict:
    resp = httpx.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json={
            "model": model or OLLAMA_LLM_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "format": schema,
            "stream": False,
            "options": {"temperature": 0.2},
        },
        timeout=600.0,
    )
    resp.raise_for_status()
    return json.loads(resp.json()["message"]["content"])
