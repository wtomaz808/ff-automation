"""FastAPI backend for the live draft assistant web UI."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.config import LEAGUE_NAME, LEAGUE_URL, DRAFT_DATETIME_DISPLAY
from core.draft_state import DraftState
from cbs.draft_sync import DraftBoardSync

app = FastAPI(title=LEAGUE_NAME)
board_sync = DraftBoardSync()


def _state() -> DraftState:
    # Fresh instance per call so we always reflect the latest state on disk -
    # the background CBS sync poller writes to the same file from its own
    # DraftState instances, so a single long-lived global here would go stale.
    return DraftState()

BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


class DraftPickRequest(BaseModel):
    player_id: int
    team_slot: int | None = None


class TeamNameRequest(BaseModel):
    slot: int
    name: str


class ChatRequest(BaseModel):
    message: str
    history: list[dict] | None = None


@app.get("/", response_class=HTMLResponse)
def index():
    return (BASE_DIR / "templates" / "index.html").read_text(encoding="utf-8")


@app.get("/api/league_info")
def get_league_info():
    return {
        "name": LEAGUE_NAME,
        "url": LEAGUE_URL,
        "draft_time": DRAFT_DATETIME_DISPLAY,
    }


@app.get("/api/board")
def get_board():
    return _state().board()


@app.get("/api/available")
def get_available(position: str | None = None):
    return [p.to_dict() for p in _state().available_players(position)]


@app.get("/api/recommendations")
def get_recommendations(team_slot: int | None = None, top_n: int = 10):
    return _state().get_recommendations(top_n=top_n, team_slot=team_slot)


@app.get("/api/roster/{slot}")
def get_roster(slot: int):
    return [p.to_dict() for p in _state().team_roster(slot)]


@app.get("/api/team_names")
def get_team_names():
    return _state().team_names


@app.post("/api/draft")
def draft_player(req: DraftPickRequest):
    try:
        player = _state().draft_player(req.player_id, req.team_slot)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return player.to_dict()


@app.post("/api/undo")
def undo_last():
    player = _state().undo_last()
    if not player:
        raise HTTPException(status_code=400, detail="No picks to undo")
    return player.to_dict()


@app.post("/api/reset")
def reset_draft():
    _state().reset()
    return {"status": "reset"}


@app.post("/api/simulate/one")
def simulate_one():
    player = _state().auto_pick()
    if not player:
        raise HTTPException(status_code=400, detail="Draft is complete or no players available")
    return player.to_dict()


@app.post("/api/simulate/until-my-turn")
def simulate_until_my_turn():
    picked = _state().simulate_until_my_turn()
    return [p.to_dict() for p in picked]


@app.post("/api/simulate/full-mock")
def simulate_full_mock():
    picked = _state().simulate_full_mock_draft()
    return {"picks_made": len(picked)}


@app.post("/api/team_name")
def set_team_name(req: TeamNameRequest):
    state = _state()
    state.set_team_name(req.slot, req.name)
    return state.team_names


@app.post("/api/chat")
def chat(req: ChatRequest):
    from core.chat import get_chat_reply
    reply = get_chat_reply(req.message, req.history)
    return {"reply": reply}


@app.post("/api/sync/start")
def sync_start():
    board_sync.start()
    return board_sync.status()


@app.post("/api/sync/stop")
def sync_stop():
    board_sync.stop()
    return board_sync.status()


@app.get("/api/sync/status")
def sync_status():
    return board_sync.status()
