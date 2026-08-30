"""Tiering and pick-recommendation engine (simplified Value-Based Drafting)."""
import math
from collections import defaultdict
from typing import Dict, List

from core.config import STARTER_SLOTS, FLEX_ELIGIBLE, LEAGUE, QB_PASSING_TD_BONUS_NOTE
from core.models import Player


def assign_tiers(players: List[Player]) -> None:
    """Mutates players in-place, setting .tier per position group based on
    ADP gap breaks (a simple, fast stand-in for clustering)."""
    by_pos: Dict[str, List[Player]] = defaultdict(list)
    for p in players:
        by_pos[p.position].append(p)

    for plist in by_pos.values():
        plist.sort(key=lambda x: x.adp)
        tier = 1
        prev_adp = None
        for p in plist:
            if prev_adp is not None:
                gap = p.adp - prev_adp
                threshold = max(3.0, prev_adp * 0.12)
                if gap > threshold:
                    tier += 1
            p.tier = tier
            prev_adp = p.adp


def _replacement_ranks(teams: int) -> Dict[str, int]:
    """Roughly how many players at each position get drafted as starters
    league-wide, used as the 'replacement level' cutoff for VBD."""
    ranks = {}
    for pos, slots in STARTER_SLOTS.items():
        if pos == "FLEX":
            continue
        ranks[pos] = teams * slots
    flex_total = teams * STARTER_SLOTS.get("FLEX", 0)
    flex_share = flex_total / max(len(FLEX_ELIGIBLE), 1)
    for pos in FLEX_ELIGIBLE:
        ranks[pos] = ranks.get(pos, 0) + flex_share
    return ranks


def _replacement_adp_by_position(available: List[Player], teams: int) -> Dict[str, float]:
    ranks = _replacement_ranks(teams)
    by_pos: Dict[str, List[Player]] = defaultdict(list)
    for p in available:
        by_pos[p.position].append(p)
    replacement_adp = {}
    for pos, rank in ranks.items():
        plist = sorted(by_pos.get(pos, []), key=lambda x: x.adp)
        idx = min(max(int(math.ceil(rank)) - 1, 0), max(len(plist) - 1, 0))
        replacement_adp[pos] = plist[idx].adp if plist else 999.0
    return replacement_adp


def roster_needs(my_roster_counts: Dict[str, int]) -> Dict[str, dict]:
    """Returns per-position need info: direct slot need + whether flex is still open."""
    flex_filled = sum(
        max(0, my_roster_counts.get(pos, 0) - STARTER_SLOTS.get(pos, 0))
        for pos in FLEX_ELIGIBLE
    )
    flex_remaining = max(0, STARTER_SLOTS.get("FLEX", 0) - flex_filled)

    needs = {}
    for pos, slots in STARTER_SLOTS.items():
        if pos == "FLEX":
            continue
        direct_need = max(0, slots - my_roster_counts.get(pos, 0))
        needs[pos] = {
            "direct_need": direct_need,
            "flex_remaining": flex_remaining if pos in FLEX_ELIGIBLE else 0,
        }
    return needs


def recommend(available: List[Player], my_roster_counts: Dict[str, int], top_n: int = 10) -> List[dict]:
    """Rank primarily by overall ADP (the market's cross-position consensus of
    value) and use positional need only as a small nudge - never enough to
    override a clearly-better player on the board. Per-position
    value-over-replacement is still surfaced as informational context."""
    teams = LEAGUE["teams"]
    replacement_adp = _replacement_adp_by_position(available, teams)
    needs = roster_needs(my_roster_counts)

    scored = []
    for p in available:
        value = replacement_adp.get(p.position, p.adp) - p.adp
        need = needs.get(p.position, {"direct_need": 0, "flex_remaining": 0})
        reasons = []

        # Small ADP-equivalent-pick nudges, not big enough to justify a reach.
        if p.position in ("QB", "K", "DST"):
            if need["direct_need"] > 0:
                need_adjustment = 6
                reasons.append(f"Fills your starting {p.position} need")
            else:
                need_adjustment = -10
                reasons.append(f"Backup {p.position} (starter already rostered)")
        else:  # RB / WR / TE
            if need["direct_need"] > 0:
                need_adjustment = 4
                reasons.append(f"Fills your starting {p.position} need")
            elif need["flex_remaining"] > 0:
                need_adjustment = 2
                reasons.append("Eligible for your open FLEX spot")
            else:
                need_adjustment = 0
                reasons.append("Bench depth / bye-week insurance")

        if value > 20:
            reasons.append(f"Strong positional value: ADP {p.adp:.1f} vs. replacement-level {replacement_adp.get(p.position, 0):.1f}")
        if p.tier and p.tier <= 2:
            reasons.append(f"Tier {p.tier} talent at {p.position}")
        if p.position == "QB":
            reasons.append(QB_PASSING_TD_BONUS_NOTE)

        adjusted_adp = p.adp - need_adjustment
        score = -adjusted_adp
        scored.append({
            "player": p.to_dict(),
            "score": round(score, 2),
            "value": round(value, 2),
            "reasons": reasons,
        })

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_n]
