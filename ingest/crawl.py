"""Incremental crawl of your Saved posts. Run: python -m ingest.crawl [--max-new N] [--headed]"""
import argparse
import random

from playwright.sync_api import sync_playwright

from reelkb.config import IG_PROFILE_DIR, IG_USERNAME
from reelkb.db import get_conn
from reelkb.pipeline.queue import enqueue_stage
from reelkb.reels import insert_reel
from ingest.extract import extract_shortcodes

MAX_SCROLLS = 40


def collect_shortcodes(max_new: int, headed: bool) -> list[str]:
    if not IG_USERNAME:
        raise SystemExit("Set IG_USERNAME in .env first")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(IG_PROFILE_DIR), headless=not headed
        )
        page = ctx.new_page()
        page.goto(f"https://www.instagram.com/{IG_USERNAME}/saved/all-posts/")
        page.wait_for_timeout(4000)
        if "accounts/login" in page.url:
            ctx.close()
            raise SystemExit("Not logged in — run: python -m ingest.login")
        seen: set[str] = set()
        shortcodes: list[str] = []
        for _ in range(MAX_SCROLLS):
            hrefs = page.eval_on_selector_all(
                "a[href]", "els => els.map(e => e.getAttribute('href'))"
            )
            for sc in extract_shortcodes(hrefs):
                if sc not in seen:
                    seen.add(sc)
                    shortcodes.append(sc)
            if len(shortcodes) >= max_new:
                break
            page.mouse.wheel(0, 2400)
            page.wait_for_timeout(random.randint(1500, 3500))
        ctx.close()
    return shortcodes[:max_new]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-new", type=int, default=50)
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    shortcodes = collect_shortcodes(args.max_new, args.headed)
    conn = get_conn()
    queued = 0
    for sc in shortcodes:
        rid = insert_reel(conn, sc, f"https://www.instagram.com/reel/{sc}/")
        if rid:
            enqueue_stage("download", rid)
            queued += 1
    conn.close()
    print(f"found {len(shortcodes)} reels, queued {queued} new")


if __name__ == "__main__":
    main()
