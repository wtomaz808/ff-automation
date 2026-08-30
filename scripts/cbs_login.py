"""Interactive one-time (or periodic) CBS login helper.

CBS's login form has bot/CAPTCHA protection that blocks automated credential
submission (and flags a throwaway Chromium instance almost immediately). This
opens a real Microsoft Edge window with its own dedicated profile - you log in
yourself (and solve any CAPTCHA), and once you land back on the league site,
that Edge profile stays logged in for the read-only scraper (cbs/scraper.py)
to reuse on future runs.

Run this again whenever the scraper reports the session has expired.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright

from cbs.client import EDGE_PROFILE_DIR, LEAGUE_URL, LOGIN_URL


def main():
    EDGE_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(EDGE_PROFILE_DIR),
            channel="msedge",
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
        print("An Edge window has opened. Log in to CBS Sports there (solve any")
        print("CAPTCHA if prompted). Waiting up to 5 minutes for you to finish...")
        # Poll the URL directly rather than wait_for_url()/expect_navigation,
        # which can miss a navigation that already completed by the time this
        # call starts listening.
        import time
        deadline = time.time() + 5 * 60
        while time.time() < deadline:
            if LEAGUE_URL in page.url:
                break
            time.sleep(2)
        else:
            print("Timed out waiting for login. Run this script again to retry.")
            context.close()
            return
        print(f"Login successful - Edge profile saved to {EDGE_PROFILE_DIR}")
        context.close()


if __name__ == "__main__":
    main()
