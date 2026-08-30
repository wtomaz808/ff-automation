"""MCP server exposing the draft assistant as tools for chat-based access
(e.g. GitHub Copilot). Shares the same on-disk state file as the web UI, so
both interfaces stay in sync during a live draft."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.fastmcp import FastMCP

from core.draft_state import DraftState
from cbs.client import CBSSessionExpired

mcp = FastMCP("dwffl-draft-assistant")


def _state() -> DraftState:
    # Re-instantiate per call so we always read the latest state from disk,
    # since the web UI may have written to it in the meantime.
    return DraftState()


@mcp.tool()
def get_draft_board() -> dict:
    """Get the full draft board: every pick made so far, who's on the clock,
    and whether it's currently my turn."""
    return _state().board()


@mcp.tool()
def get_available_players(position: str = "", limit: int = 50) -> list:
    """List available (undrafted) players sorted by ADP.

    Args:
        position: optional filter - one of QB, RB, WR, TE, K, DST
        limit: max number of players to return
    """
    players = _state().available_players(position or None)
    return [p.to_dict() for p in players[:limit]]


@mcp.tool()
def get_recommendations(team_slot: int = 0, top_n: int = 10) -> list:
    """Get ranked draft pick recommendations for a team (defaults to my team),
    blending best-player-available (ADP) with positional roster needs.
    """
    return _state().get_recommendations(top_n=top_n, team_slot=team_slot or None)


@mcp.tool()
def draft_player(player_id: int, team_slot: int = 0) -> dict:
    """Mark a player as drafted. Defaults to whichever team is currently on
    the clock (per snake-draft order) if team_slot is not given.
    """
    state = _state()
    player = state.draft_player(player_id, team_slot or None)
    return player.to_dict()


@mcp.tool()
def undo_last_pick() -> dict:
    """Undo the most recent draft pick (use if a pick was entered by mistake)."""
    player = _state().undo_last()
    if not player:
        return {"status": "no picks to undo"}
    return player.to_dict()


@mcp.tool()
def simulate_until_my_turn() -> list:
    """Mock-draft mode: auto-draft for every OTHER team using the recommendation
    engine until it's my turn again. Leaves my own pick for me to make."""
    picked = _state().simulate_until_my_turn()
    return [p.to_dict() for p in picked]


@mcp.tool()
def simulate_full_mock_draft() -> dict:
    """Mock-draft mode: auto-draft EVERY pick, including mine, for a full
    hands-off test run. Call reset_draft afterward to start a real draft clean."""
    picked = _state().simulate_full_mock_draft()
    return {"picks_made": len(picked)}


@mcp.tool()
def get_team_roster(team_slot: int = 0) -> list:
    """Get the drafted roster for a team (defaults to my team)."""
    state = _state()
    slot = team_slot or state.my_slot
    return [p.to_dict() for p in state.team_roster(slot)]


@mcp.tool()
def set_team_name(team_slot: int, name: str) -> dict:
    """Rename a team slot to match its real CBS Sports league name/owner."""
    state = _state()
    state.set_team_name(team_slot, name)
    return state.team_names


@mcp.tool()
def reset_draft() -> dict:
    """Reset the entire draft: re-fetch fresh ADP data and clear all picks."""
    _state().reset()
    return {"status": "reset"}


@mcp.tool()
def get_cbs_my_roster() -> list:
    """Season management: get my actual CBS Sports roster (post-draft), scraped
    live from the league site. Requires a valid CBS session - if this errors,
    run scripts/cbs_login.py to log back in."""
    from cbs.scraper import get_my_roster
    try:
        return get_my_roster()
    except CBSSessionExpired as e:
        return {"error": str(e)}


@mcp.tool()
def get_cbs_standings() -> list:
    """Season management: get current league standings, scraped live from CBS."""
    from cbs.scraper import get_standings
    try:
        return get_standings()
    except CBSSessionExpired as e:
        return {"error": str(e)}


@mcp.tool()
def get_cbs_free_agents(limit: int = 30) -> list:
    """Season management: get available free agents/waiver-wire players with
    projected stats, scraped live from CBS. Currently shows whichever position
    tab CBS defaults to (position switching not yet automated)."""
    from cbs.scraper import get_free_agents
    try:
        return get_free_agents(limit=limit)
    except CBSSessionExpired as e:
        return {"error": str(e)}


if __name__ == "__main__":
    mcp.run()
