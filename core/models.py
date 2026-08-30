"""Data models shared across the draft assistant."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Player:
    player_id: int
    name: str
    position: str  # normalized: QB, RB, WR, TE, K, DST
    team: str
    adp: float
    bye: int = 0
    tier: Optional[int] = None
    drafted: bool = False
    drafted_by: Optional[str] = None  # team name/slot
    drafted_round: Optional[int] = None
    drafted_pick: Optional[int] = None  # overall pick number

    def to_dict(self) -> dict:
        return {
            "player_id": self.player_id,
            "name": self.name,
            "position": self.position,
            "team": self.team,
            "adp": self.adp,
            "bye": self.bye,
            "tier": self.tier,
            "drafted": self.drafted,
            "drafted_by": self.drafted_by,
            "drafted_round": self.drafted_round,
            "drafted_pick": self.drafted_pick,
        }
