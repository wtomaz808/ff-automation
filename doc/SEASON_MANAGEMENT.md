# Season Management (Phase 1)

Read-only integration with CBS Sports for post-draft team management. Nothing here writes
to CBS - it only reads roster/standings/free-agent pages using an authenticated session.

## One-time setup
CBS's login form is protected by CAPTCHA/bot-detection that blocks any scripted credential
submission (confirmed by direct testing - headless Chromium gets "Error during captcha
validation" every time, even with the correct form field selectors). So login is manual:

```powershell
.\.venv\Scripts\python.exe scripts\cbs_login.py
```
This opens a **real Microsoft Edge window** (not bare Chromium - CAPTCHA is far less
aggressive against an actual Edge binary) using a dedicated profile at
`data/edge_profile/` (git-ignored). Log in yourself, solve any CAPTCHA. The profile then
stays authenticated for all future headless scraping - you shouldn't need to repeat this
unless the session expires (scraper calls will raise `CBSSessionExpired` with instructions
to re-run this script).

## Available data
- `cbs.scraper.get_my_roster()` - your current CBS roster (position + player, or `None` for
  empty slots).
- `cbs.scraper.get_standings()` - full league standings table.
- `cbs.scraper.get_free_agents(limit=30)` - available free agents with CBS's projected
  stats. **Known limitation:** only shows whichever position tab CBS defaults to (currently
  QB pre-season); position switching isn't automated yet. The stat table also has duplicate
  column names across passing/rushing/receiving (three "Yds"/"TD" columns), so only the
  last (receiving) values survive in the parsed dict - name/team/opponent/rostered%/total
  projected points are unaffected.

## Via chat (MCP)
`.vscode/mcp.json` registers these as MCP tools: `get_cbs_my_roster`, `get_cbs_standings`,
`get_cbs_free_agents`. Ask Copilot chat directly once the MCP server is enabled in VS Code.

## Not yet built
Start/sit recommendations, trade analyzer, injury alerts, free-agent position switching,
fixing the duplicate-column stat parsing.
