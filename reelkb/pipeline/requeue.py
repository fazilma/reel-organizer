from reelkb.db import get_conn
from reelkb.pipeline.queue import enqueue_stage
from reelkb.reels import STATUS_TO_STAGE, unfinished_reels


def main() -> None:
    conn = get_conn()
    reels = unfinished_reels(conn)
    for reel in reels:
        stage = STATUS_TO_STAGE.get(reel["status"])
        if stage:
            enqueue_stage(stage, str(reel["id"]))
            print(f"requeued {reel['shortcode']} at stage {stage}")
    conn.close()
    print(f"{len(reels)} unfinished reels examined")


if __name__ == "__main__":
    main()
