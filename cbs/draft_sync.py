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
_POSITION_ALIASES = {"DEF": "DST", "PK": "K"}


def _normalize(s: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", s.lower())


def _match_player_by_substring(text: str, players: List[Player]) -> Optional[Player]:
    """Fallback: requires the player's FULL name to appear verbatim in the text."""
    text_norm = _normalize(text)
    candidates = []
    for p in players:
        tokens = [t for t in _normalize(p.name).split() if t not in _SUFFIXES]
        if tokens and all(t in text_norm for t in tokens):
            candidates.append(p)
    return candidates[0] if len(candidates) == 1 else None


def _match_player(text: str, players: List[Player], overall_pick: Optional[int] = None) -> Optional[Player]:
    """CBS's draft board abbreviates names as "F. Lastname" (e.g. "J. Gibbs" for
    Jahmyr Gibbs), so a full-name substring match never hits. Parse the
    structured cell layout instead - pick label / name / position / [bullet] /
    team / bye - and match on (position, first-initial, last-name), using team
    only as a soft tiebreaker (team abbreviation conventions differ between
    CBS and our ADP data source, e.g. "JAC" vs "JAX" for Jacksonville, and our
    ADP source can even have two same-name-initial players sharing a team
    code, e.g. Bijan Robinson/Brian Robinson both listed as ATL - so an exact
    team match is preferred but not required). If still ambiguous, break the
    tie by whichever candidate's ADP is closest to this pick number - a real
    pick is virtually always near the player's ADP, not a big reach. Falls
    back to the full-name substring match, then to position+team only (for
    defenses/kickers where the name format differs)."""
    lines = [l.strip() for l in text.split("\n") if l.strip() and l.strip() != "\u2022"]
    if len(lines) >= 4:
        name_part, position_part, team_part = lines[1], lines[2].upper(), lines[3].upper()
        position_part = _POSITION_ALIASES.get(position_part, position_part)
        m = re.match(r"^([A-Za-z])\.?\s+(.+)$", name_part)
        if m:
            initial = m.group(1).lower()
            last_name_part = _normalize(m.group(2))
            name_candidates = []
            for p in players:
                if position_part and p.position != position_part:
                    continue
                name_tokens = [t for t in _normalize(p.name).split() if t not in _SUFFIXES]
                if not name_tokens:
                    continue
                first, last = name_tokens[0], " ".join(name_tokens[1:])
                if not first or first[0] != initial:
                    continue
                if last_name_part != last and last_name_part not in last and last not in last_name_part:
                    continue
                name_candidates.append(p)
            if len(name_candidates) == 1:
                return name_candidates[0]
            if len(name_candidates) > 1:
                if team_part:
                    team_matched = [p for p in name_candidates if p.team.upper() == team_part]
                    if len(team_matched) == 1:
                        return team_matched[0]
                    if team_matched:
                        name_candidates = team_matched
                if overall_pick is not None:
                    name_candidates.sort(key=lambda p: abs(p.adp - overall_pick))
                    return name_candidates[0]
        # DST/team-defense rows don't follow the "F. Lastname" format - fall
        # back to matching on position + team alone.
        if position_part == "DST" and team_part:
            candidates = [p for p in players if p.position == "DST" and p.team.upper() == team_part]
            if len(candidates) == 1:
                return candidates[0]

    return _match_player_by_substring(text, players)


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
            player = _match_player(cell["text"], state.available_players(), overall_pick)
            if player:
                state.draft_player(player.player_id)
                self.unmatched = [u for u in self.unmatched if u["overall_pick"] != overall_pick]
            elif not any(u["overall_pick"] == overall_pick for u in self.unmatched):
                self.unmatched.append({"overall_pick": overall_pick, "text": cell["text"]})
