.PHONY: up down logs venv install test api worker seed requeue

up:
	docker compose up -d postgres redis

down:
	docker compose down

logs:
	docker compose logs -f

venv:
	python3 -m venv .venv

install:
	.venv/bin/pip install -e ".[dev]"

test:
	.venv/bin/pytest -v

api:
	.venv/bin/uvicorn reelkb.api.main:app --reload --port 8000

worker:
	OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES .venv/bin/rq worker download transcribe reason --url $${REDIS_URL:-redis://localhost:6379/0}

seed:
	.venv/bin/python -m reelkb.seed

requeue:
	.venv/bin/python -m reelkb.pipeline.requeue
