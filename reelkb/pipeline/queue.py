from redis import Redis
from rq import Queue, Retry

from reelkb import config


def get_queue(name: str) -> Queue:
    return Queue(name, connection=Redis.from_url(config.REDIS_URL))


def enqueue_stage(stage: str, reel_id: str) -> None:
    get_queue(stage).enqueue(
        "reelkb.pipeline.runner.run_stage",
        stage,
        str(reel_id),
        retry=Retry(max=3, interval=[60, 300, 900]),
        job_timeout=1800,
    )
