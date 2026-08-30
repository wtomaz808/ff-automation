# DWFFL — Fantasy Football Draft & Season Assistant (CBS Sports, NFL 2026)

Personal fantasy football assistant for **Dirty Water Fantasy Football League** (10-team,
PPR, CBS Sports). Draft position: **3rd overall**, snake draft, 17 rounds.

⚠️ **Draft time flag:** CBS's draft settings show **8/30/26 8:00 PM ET**, not 2pm — double check
which is actually correct before making other plans.

## League facts (from CBS league settings, scoring format confirmed by user)
- 10 teams, live snake draft, 17 rounds, 90 sec/pick, draft-robot auto-picks if clock expires
- Scoring: **PPR (1 pt/reception)**, 6 pts/passing TD (+2 bonus for 41-110 yd TDs), distance-bonus
  FGs, standard defensive/ST scoring.
- Starters (9 total): QB1, RB2, WR2, TE1, FLEX1 (RB/WR/TE), K1, DST1
- Bench: 7-8 spots, no dedicated IR/practice-squad slots
- Max roster per position: QB4, RB7, WR7, TE3, K3, DST3

## ⚠️ Security notes
- CBS Sports credentials are **never** stored in this repo or in chat. If you need them
  for the Phase 1 season-management scraper, put them in a local `.env` file
  (copy `.env.example`) which is git-ignored.
- Since the CBS password was shared in a chat session, **change it** after the draft.

## Phase 0 — Draft Day Assistant (live now)
Data source: [Fantasy Football Calculator](https://fantasyfootballcalculator.com/) public ADP API
(free, no login, no scraping of CBS needed), fetched using **PPR** scoring to match this league.

Note: no free ADP source models 6-pt passing TDs exactly (most assume 4), so QB value in this
league likely runs a bit higher than plain ADP suggests — the app surfaces this as a note on
QB recommendations.

### Run the web UI
```powershell
.\.venv\Scripts\python.exe -m uvicorn webapp.app:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000 in your browser. As picks happen on CBS's live draft room, mark them
here (any player, any team) — the app tracks snake-draft turn order automatically and shows
top recommendations for your team.

### Mock draft / testing
Use the header buttons to test before the real draft:
- **Simulate to My Turn** — auto-drafts for every other team, stops right when it's your pick.
- **Run Full Mock Draft** — auto-drafts all 170 picks (including yours) for an end-to-end dry run.
Click **Reset Draft** afterward to start clean for the real thing.

### Backup: static cheat sheet
```powershell
.\.venv\Scripts\python.exe scripts\build_cheat_sheet.py
```
Generates `data/cheat_sheet.csv` and `data/cheat_sheet.html` (tiered rankings, ADP, bye weeks).

### MCP server (ask Copilot directly in chat)
`.vscode/mcp.json` registers the `dwffl-draft-assistant` MCP server for this workspace.
Draft tools: `get_draft_board`, `get_available_players`, `get_recommendations`, `draft_player`,
`undo_last_pick`, `simulate_until_my_turn`, `simulate_full_mock_draft`, `get_team_roster`,
`set_team_name`, `reset_draft`.
Season-management tools: `get_cbs_my_roster`, `get_cbs_standings`, `get_cbs_free_agents`.
It shares the same `data/draft_state.json` as the web UI, so you can use either interface,
or both at once, and stay in sync.

### League configuration
Edit `core/config.py` to adjust team count, scoring format, draft position, and roster slots
if anything changes.

## Phase 1 — Season Management (built 2026-08-30)
Read-only scraper (`cbs/`) for roster, standings, and free agents/waiver wire, using Playwright.

**Important:** CBS's login form is protected by CAPTCHA/bot-detection that blocks scripted
credential submission, so this app never automates your login. Instead:
```powershell
.\.venv\Scripts\python.exe scripts\cbs_login.py
```
Opens a real Microsoft Edge window (with its own dedicated profile under `data/edge_profile/`,
git-ignored) - log in there yourself once. That profile then stays logged in for the scraper
to reuse headlessly. Re-run this script whenever the scraper reports the session has expired.

Once logged in, use the MCP tools above (`get_cbs_my_roster`, `get_cbs_standings`,
`get_cbs_free_agents`) or call `cbs/scraper.py` functions directly.

**Known limitations (v1):**
- Free agents list shows whichever position tab CBS defaults to; switching positions
  (RB/WR/TE/etc.) isn't automated yet.
- The free-agent stat table has duplicate column names across passing/rushing/receiving
  (e.g. three "Yds" columns) - only the last one survives in the parsed dict. Player name,
  team, opponent, rostered %, start %, and total projected points are unaffected and reliable.
- Not yet built: start/sit recommendations, trade analyzer, injury alerts (planned next).

## Project layout
```
core/          shared logic: config, models, ADP fetch, draft state, recommendation engine
webapp/        FastAPI + vanilla JS live draft UI
mcp_server/    MCP server wrapping the same core logic for chat-based use
cbs/           read-only CBS Sports scraper (season management)
scripts/       one-off utilities (cheat sheet export, CBS login helper)
data/          generated/local state (git-ignored except cheat sheet outputs you choose to keep)
```
