"""Read-only Playwright client for CBS Sports fantasy football.

CBS's login form is protected by CAPTCHA/bot-detection, which flags a fresh
throwaway Chromium instance almost immediately. Locally, we drive a real
Microsoft Edge browser (channel="msedge") with its own dedicated, persistent
profile directory (data/edge_profile/) - much less likely to be flagged, and
once you've logged in there once, the profile stays logged in across runs.

Run `scripts/cbs_login.py` once (or whenever your session expires) to log in
yourself in that Edge profile; this client then reuses it for read-only page
fetches. In a container (no Edge binary installed), we fall back to
Playwright's bundled Chromium reusing the SAME profile directory - this only
works for already-authenticated scraping (Chromium/Edge share the same
underlying cookie storage format), not for a fresh login, which always
requires a real, human-interactive Edge session (see doc/AZURE_DEPLOYMENT.md).
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

LEAGUE_URL = "https://dwater.football.cbssports.com"
LOGIN_URL = (
    "https://www.cbssports.com/login?product_abbrev=mgmt"
    "&xurl=https%3A%2F%2Fdwater.football.cbssports.com%2F&master_product=41403"
)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
EDGE_PROFILE_DIR = DATA_DIR / "edge_profile"


class CBSSessionExpired(RuntimeError):
    pass


class CBSClient:
    """Use as a context manager: `with CBSClient() as cbs: cbs.get_page("/teams")`."""

    def __init__(self, headless: bool = True):
        self.headless = headless
        self._playwright = None
        self._context = None

    def __enter__(self):
        if not EDGE_PROFILE_DIR.exists():
            raise CBSSessionExpired(
                "No CBS session found. Run `scripts/cbs_login.py` once to log in "
                "(a real Edge window will open for you to sign in manually)."
            )
        self._playwright = sync_playwright().start()
        launch_args = {
            "user_data_dir": str(EDGE_PROFILE_DIR),
            "headless": self.headless,
            "args": ["--disable-blink-features=AutomationControlled"],
        }
        try:
            self._context = self._playwright.chromium.launch_persistent_context(
                channel="msedge", **launch_args
            )
        except Exception:
            # No Edge binary available (e.g. in a container) - fall back to
            # bundled Chromium, reusing the same authenticated profile.
            self._context = self._playwright.chromium.launch_persistent_context(**launch_args)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._context:
            self._context.close()
        if self._playwright:
            self._playwright.stop()

    def get_page(self, path: str):
        """Navigate to a path under the league site. Raises CBSSessionExpired
        if the cached session cookies are no longer valid."""
        page = self._context.new_page()
        page.goto(f"{LEAGUE_URL}{path}", wait_until="domcontentloaded", timeout=20000)
        if "cbssports.com/login" in page.url or page.locator("text=Log In").count() > 0:
            raise CBSSessionExpired(
                "CBS session expired. Run `scripts/cbs_login.py` again to log back in."
            )
        return page
