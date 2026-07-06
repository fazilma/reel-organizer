"""One-time interactive login. Run: python -m ingest.login"""
from playwright.sync_api import sync_playwright

from reelkb.config import IG_PROFILE_DIR


def main() -> None:
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(IG_PROFILE_DIR), headless=False)
        page = ctx.new_page()
        page.goto("https://www.instagram.com/accounts/login/")
        input("Log in (incl. 2FA) in the browser window, then press Enter here... ")
        ctx.close()
    print(f"Session saved to {IG_PROFILE_DIR}")


if __name__ == "__main__":
    main()
