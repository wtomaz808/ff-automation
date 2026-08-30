"""Central draft state: available/drafted players, snake-order tracking,
persisted to a JSON file so both the web UI and MCP server share one source
of truth (single local draft session)."""
import json
import os
import random
from typing import Dict, List, Optional

from core.config import LEAGUE
from core.models import Player
from core.data_sources import fetch_adp_players
from core.recommend import assign_tiers, recommend

STATE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "draft_state.json")


def team_on_the_clock(overall_pick: int, teams: int):
    """Standard snake draft math: returns (round_number, team_slot) both 1-indexed."""
    round_num = (overall_pick - 1) // teams + 1
    pick_in_round = (overall_pick - 1) % teams + 1
    slot = pick_in_round if round_num % 2 == 1 else teams - pick_in_round + 1
    return round_num, slot


class DraftState:
    def __init__(self, state_path: str = STATE_PATH):
        self.state_path = state_path
        self.teams = LEAGUE["teams"]
        self.my_slot = LEAGUE["my_draft_position"]
        self.players: Dict[int, Player] = {}
        self.pick_history: List[int] = []
        self.team_names: Dict[str, str] = {str(i): f"Team {i}" for i in range(1, self.teams + 1)}
        self._load_or_init()

    # ---------- persistence ----------
    def _load_or_init(self):
        if os.path.exists(self.state_path):
            with open(self.state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.players = {
                int(pid): Player(**pdata) for pid, pdata in data["players"].items()
            }
            self.pick_history = data["pick_history"]
            self.team_names = data.get("team_names", self.team_names)
        else:
            self._fresh_pool()
            self.save()

    def _fresh_pool(self):
        players = fetch_adp_players()
        assign_tiers(players)
        self.players = {p.player_id: p for p in players}
        self.pick_history = []

    def save(self):
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        data = {
            "players": {str(pid): p.to_dict() for pid, p in self.players.items()},
            "pick_history": self.pick_history,
            "team_names": self.team_names,
        }
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def reset(self):
        self._fresh_pool()
        self.save()

    # ---------- turn tracking ----------
    def current_overall_pick(self) -> int:
        return len(self.pick_history) + 1

    def current_round_and_slot(self):
        return team_on_the_clock(self.current_overall_pick(), self.teams)

    def is_my_turn(self) -> bool:
        _, slot = self.current_round_and_slot()
        return slot == self.my_slot

    def is_draft_complete(self) -> bool:
        return len(self.pick_history) >= self.teams * LEAGUE["rounds"]

    # ---------- player queries ----------
    def available_players(self, position: Optional[str] = None) -> List[Player]:
        players = [p for p in self.players.values() if not p.drafted]
        if position:
            players = [p for p in players if p.position == position.upper()]
        players.sort(key=lambda p: p.adp)
        return players

    def team_roster(self, slot: int) -> List[Player]:
        team_name = self.team_names[str(slot)]
        roster = [p for p in self.players.values() if p.drafted and p.drafted_by == team_name]
        roster.sort(key=lambda p: p.drafted_pick or 0)
        return roster

    def team_roster_counts(self, slot: int) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for p in self.team_roster(slot):
            counts[p.position] = counts.get(p.position, 0) + 1
        return counts

    # ---------- draft actions ----------
    def draft_player(self, player_id: int, team_slot: Optional[int] = None) -> Player:
        if player_id not in self.players:
            raise ValueError(f"Unknown player_id {player_id}")
        player = self.players[player_id]
        if player.drafted:
            raise ValueError(f"{player.name} is already drafted")

        round_num, auto_slot = self.current_round_and_slot()
        slot = team_slot or auto_slot
        overall_pick = self.current_overall_pick()

        player.drafted = True
        player.drafted_by = self.team_names[str(slot)]
        player.drafted_round = round_num
        player.drafted_pick = overall_pick

        self.pick_history.append(player_id)
        self.save()
        return player

    def undo_last(self) -> Optional[Player]:
        if not self.pick_history:
            return None
        last_id = self.pick_history.pop()
        player = self.players[last_id]
        player.drafted = False
        player.drafted_by = None
        player.drafted_round = None
        player.drafted_pick = None
        self.save()
        return player

    def set_team_name(self, slot: int, name: str):
        old_name = self.team_names[str(slot)]
        self.team_names[str(slot)] = name
        for p in self.players.values():
            if p.drafted_by == old_name:
                p.drafted_by = name
        self.save()

    # ---------- recommendations ----------
    def get_recommendations(self, top_n: int = 10, team_slot: Optional[int] = None) -> List[dict]:
        slot = team_slot or self.my_slot
        counts = self.team_roster_counts(slot)
        return recommend(self.available_players(), counts, top_n)

    # ---------- mock draft simulation ----------
    def auto_pick(self, team_slot: Optional[int] = None, randomize: bool = True) -> Optional[Player]:
        """Auto-draft one pick for whoever is on the clock (or the given team),
        using the same recommendation engine a human would see. `randomize`
        picks among the top few candidates (weighted) instead of always the
        single best, to mimic realistic human draft behavior for mock drafts."""
        if self.is_draft_complete():
            return None
        round_num, auto_slot = self.current_round_and_slot()
        slot = team_slot or auto_slot
        counts = self.team_roster_counts(slot)
        candidates = recommend(self.available_players(), counts, top_n=5)
        if not candidates:
            return None
        if randomize and len(candidates) > 1:
            weights = [0.55, 0.2, 0.12, 0.08, 0.05][: len(candidates)]
            choice = random.choices(candidates, weights=weights, k=1)[0]
        else:
            choice = candidates[0]
        return self.draft_player(choice["player"]["player_id"], slot)

    def simulate_until_my_turn(self, randomize: bool = True) -> List[Player]:
        """Auto-draft for every OTHER team until it's my turn again (or the
        draft ends). Leaves my own picks for me to make."""
        picked = []
        while not self.is_draft_complete() and not self.is_my_turn():
            player = self.auto_pick(randomize=randomize)
            if not player:
                break
            picked.append(player)
        return picked

    def simulate_full_mock_draft(self, randomize: bool = True) -> List[Player]:
        """Auto-draft EVERY pick, including mine - a full hands-off mock draft
        for testing the app end-to-end. Call reset() afterward to start clean."""
        picked = []
        while not self.is_draft_complete():
            player = self.auto_pick(randomize=randomize)
            if not player:
                break
            picked.append(player)
        return picked

    # ---------- board ----------
    def board(self) -> dict:
        rounds = LEAGUE["rounds"]
        grid = []
        for r in range(1, rounds + 1):
            row = []
            for slot in range(1, self.teams + 1):
                round_num, s = team_on_the_clock((r - 1) * self.teams + 1, self.teams)
                # recompute the actual slot for this round/column combo
                pick_in_round = slot if r % 2 == 1 else self.teams - slot + 1
                overall_pick = (r - 1) * self.teams + pick_in_round
                drafted_id = self.pick_history[overall_pick - 1] if overall_pick - 1 < len(self.pick_history) else None
                player = self.players[drafted_id] if drafted_id else None
                row.append({
                    "overall_pick": overall_pick,
                    "team_slot": slot,
                    "team_name": self.team_names[str(slot)],
                    "player": player.to_dict() if player else None,
                })
            grid.append(row)
        round_num, on_clock_slot = self.current_round_and_slot()
        return {
            "grid": grid,
            "current_overall_pick": self.current_overall_pick(),
            "current_round": round_num,
            "on_clock_slot": on_clock_slot,
            "on_clock_team": self.team_names[str(on_clock_slot)],
            "is_my_turn": self.is_my_turn(),
            "my_slot": self.my_slot,
        }
