"""Background poller: watches CBS's live /draft/board page (read-only) and
auto-syncs picks into our local DraftState as they happen. You should only
need to make your OWN pick in CBS - every pick (yours and everyone else's)
gets detected here automatically. Never guesses: if a scraped cell's text
doesn't uniquely match exactly one available player, it's left for manual
entry instead of risking a wrong auto-pick.
"""
import re
import threading
from typing import List, Optional

from cbs.client import CBSClient, CBSSessionExpired
from cbs.scraper import get_draft_board_cells
from core.draft_state import DraftState
from core.models import Player

_SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}


def _normalize(s: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", s.lower())


def _match_player(text: str, players: List[Player]) -> Optional[Player]:
    text_norm = _normalize(text)
    candidates = []
    for p in players:
        tokens = [t for t in _normalize(p.name).split() if t not in _SUFFIXES]
        if tokens and all(t in text_norm for t in tokens):
            candidates.append(p)
    return candidates[0] if len(candidates) == 1 else None


class DraftBoardSync:
    def __init__(self, poll_interval: float = 5.0):
        self.poll_interval = poll_interval
        self._stop = threading.Event()
        self._thread = None
        self.running = False
        self.last_error = None
        self.unmatched = []  # [{overall_pick, text}] needing manual confirmation

    def start(self):
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self.running = True

    def stop(self):
        self._stop.set()
        self.running = False

    def status(self) -> dict:
        return {"running": self.running, "last_error": self.last_error, "unmatched": self.unmatched}

    def _run(self):
        try:
            with CBSClient(headless=True) as cbs:
                page = cbs.get_page("/draft/board")
                while not self._stop.is_set():
                    try:
                        page.reload(wait_until="domcontentloaded", timeout=15000)
                        cells = get_draft_board_cells(page)
                        self._reconcile(cells)
                        self.last_error = None
                    except Exception as e:
                        self.last_error = str(e)
                    self._stop.wait(self.poll_interval)
        except CBSSessionExpired as e:
            self.last_error = str(e)
        except Exception as e:
            self.last_error = str(e)
        finally:
            self.running = False

    def _reconcile(self, cells):
        state = DraftState()
        filled = sorted(
            (c for c in cells if c["status"] == "filled"),
            key=lambda c: c["overallPick"],
        )
        for cell in filled:
            overall_pick = cell["overallPick"]
            # Only ever process the next expected pick, in order, so a stale/
            # out-of-order cell can't corrupt turn tracking.
            if overall_pick != len(state.pick_history) + 1:
                continue
            player = _match_player(cell["text"], state.available_players())
            if player:
                state.draft_player(player.player_id)
                self.unmatched = [u for u in self.unmatched if u["overall_pick"] != overall_pick]
            elif not any(u["overall_pick"] == overall_pick for u in self.unmatched):
                self.unmatched.append({"overall_pick": overall_pick, "text": cell["text"]})
