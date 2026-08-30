"""External data fetching: player pool + ADP from Fantasy Football Calculator's
public, no-auth JSON API (https://fantasyfootballcalculator.com/api/v1/adp/...).

No CBS login is needed for this data - it's a free public API meant for
programmatic use.
"""
import requests
from typing import List

from core.config import LEAGUE, FFC_POSITION_MAP_REVERSE, SCORING_MAP
from core.models import Player

FFC_BASE_URL = "https://fantasyfootballcalculator.com/api/v1/adp/{scoring}"


def fetch_adp_players(year: int = None, teams: int = None, scoring: str = None) -> List[Player]:
    """Fetch current ADP-ranked player pool. Falls back to the previous season
    if the requested year has no draft data yet (e.g. very early offseason).
    """
    year = year or LEAGUE["year"]
    teams = teams or LEAGUE["teams"]
    scoring = SCORING_MAP.get(scoring or LEAGUE["scoring"], "ppr")

    for candidate_year in (year, year - 1):
        players = _fetch_year(candidate_year, teams, scoring)
        if players:
            return players
    raise RuntimeError("Could not fetch ADP data from Fantasy Football Calculator for any candidate year")


def _fetch_year(year: int, teams: int, scoring: str) -> List[Player]:
    url = FFC_BASE_URL.format(scoring=scoring)
    resp = requests.get(url, params={"teams": teams, "year": year}, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") != "Success" or not data.get("players"):
        return []

    players = []
    for p in data["players"]:
        raw_pos = p["position"]
        position = FFC_POSITION_MAP_REVERSE.get(raw_pos, raw_pos)
        players.append(
            Player(
                player_id=p["player_id"],
                name=p["name"],
                position=position,
                team=p["team"],
                adp=p["adp"],
                bye=p.get("bye", 0),
            )
        )
    players.sort(key=lambda pl: pl.adp)
    return players
