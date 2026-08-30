# Architecture

## Overview
DWFFL is a personal fantasy football assistant for the CBS Sports "Dirty Water Fantasy
Football League" (10-team PPR, NFL 2026). It has two phases:

- **Phase 0 - Draft Day Assistant**: live draft-pick recommendations, tiering, mock draft
  simulation, and a RAG chat panel.
- **Phase 1 - Season Management**: read-only CBS Sports scraping for roster/standings/
  free agents, plus a live draft-board auto-sync poller.

## Components
```mermaid
graph TD
    UI[Web UI<br/>webapp/templates,static] --> API[FastAPI backend<br/>webapp/app.py]
    MCP[MCP Server<br/>mcp_server/server.py] --> Core
    API --> Core[core/ - shared logic]
    Core --> FFC[Fantasy Football Calculator API<br/>ADP/rankings, public, no auth]
    Core --> AOAI[Azure OpenAI<br/>RAG draft chat]
    API --> CBS[cbs/ - CBS Sports scraper]
    CBS --> CBSSite[CBS Sports live site<br/>dwater.football.cbssports.com]
    CBS --> EdgeProfile[(Persistent Edge profile<br/>data/edge_profile)]
    Core --> State[(data/draft_state.json)]
```

### core/
Shared, framework-agnostic logic:
- `config.py` - league settings (teams, scoring, roster slots, draft position), Azure OpenAI
  connection info.
- `models.py` - `Player` dataclass.
- `data_sources.py` - fetches ADP/rankings from the Fantasy Football Calculator public API.
- `draft_state.py` - `DraftState`: available/drafted players, snake-order turn tracking,
  persisted to `data/draft_state.json`. Includes mock-draft simulation (`auto_pick`,
  `simulate_until_my_turn`, `simulate_full_mock_draft`).
- `recommend.py` - pick recommendation engine (ADP-primary, small need-based nudges - see
  "Key design decisions" below).
- `chat.py` - RAG chat: builds a context block from live `DraftState`, calls Azure OpenAI,
  falls back to a deterministic recommendation-based reply if Azure is unreachable.

### webapp/
FastAPI + vanilla JS single-page UI. `app.py` exposes REST endpoints for board/available
players/recommendations/roster/draft actions/mock-draft simulation/chat/CBS sync control.

### mcp_server/
FastMCP server (`server.py`) wrapping the same `core/` logic as chat-callable tools
(draft tools + CBS season-management tools), registered in `.vscode/mcp.json`.

### cbs/
Read-only CBS Sports integration:
- `client.py` - `CBSClient`: launches a **real Microsoft Edge** browser (not bare Chromium)
  with a dedicated persistent profile (`data/edge_profile/`), because CBS's login form has
  CAPTCHA/bot-detection that blocks scripted logins and flags throwaway Chromium instances.
  You log in manually once via `scripts/cbs_login.py`; the profile stays authenticated for
  all future headless scraping.
  - `EDGE_PROFILE_DIR` must be reachable and it needs `channel="msedge"` support (an actual
    Edge binary), which is why this doesn't containerize on a plain Linux image without
    extra work.
- `scraper.py` - roster/standings/free-agent scraping, plus draft-board cell parsing helpers.
- `draft_sync.py` - `DraftBoardSync`: background poller that watches CBS's live
  `/draft/board` page every 5s and reconciles new picks into `DraftState`, never guessing
  a wrong player (only commits on an unambiguous name match; otherwise flags for manual
  entry). Read-only - never submits/clicks anything on CBS.

### data/
Local, git-ignored runtime state: `draft_state.json`, `edge_profile/` (Edge session),
generated cheat sheets.

## Key design decisions
- **Recommendation ranking is ADP-primary, not raw VBD.** An early version ranked picks by
  per-position value-over-replacement gaps and badly over-valued scarce positions (e.g.
  recommended a TE over elite RBs at pick 3) because ADP-gap magnitudes aren't comparable
  across positions. Fixed to rank primarily by market ADP with only small (+/-4 to 10
  ADP-equivalent-pick) need-based nudges as a tie-breaker.
- **No automated CBS login.** CBS's CAPTCHA blocks scripted credential submission outright.
  All CBS interactions are either (a) manual one-time login via a real, visible Edge window,
  or (b) read-only scraping using the resulting authenticated session. The app never submits
  picks or performs write actions on CBS - the live draft room remains the source of truth.
- **Azure OpenAI auth is key-less (Azure AD RBAC)**, not API keys - see `AZURE_DEPLOYMENT.md`.
