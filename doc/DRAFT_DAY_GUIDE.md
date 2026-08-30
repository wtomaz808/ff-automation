# Draft Day Guide

## Before the draft
1. Start the web UI:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn webapp.app:app --host 127.0.0.1 --port 8000
   ```
   Open http://127.0.0.1:8000
2. Confirm league settings in `core/config.py` match CBS (teams, scoring, draft position,
   starter slots). Restart uvicorn after any change here (see Troubleshooting).
3. (Optional) Practice with **Simulate to My Turn** / **Run Full Mock Draft**, then click
   **Reset Draft** to clear it back to pick #1 before the real draft.
4. (Optional) Generate a static backup cheat sheet:
   ```powershell
   .\.venv\Scripts\python.exe scripts\build_cheat_sheet.py
   ```
   Produces `data/cheat_sheet.html` / `.csv`.

## During the draft
- CBS's live draft room (in your browser) is the actual draft - make your real picks there
  as normal.
- Click **Enable CBS Auto-Sync** in the app header once the draft starts. This polls CBS's
  live `/draft/board` every 5s and automatically marks every pick (yours and everyone
  else's) as drafted/unavailable here - no manual entry needed in the common case.
  - Green banner = syncing fine.
  - Amber banner = a pick couldn't be confidently matched to a player name - manually click
    **Draft** on that player yourself; sync will catch up on the next pick.
  - Red banner = an error (e.g. CBS session expired) - re-run `scripts/cbs_login.py`, then
    click the sync button again.
- If you'd rather not rely on auto-sync, mark every pick manually via the **Draft** button
  in Available Players (works for any team, not just yours) - the app never talks to CBS
  unless auto-sync is explicitly enabled.
- Use **Recommended Picks** (ADP + positional-need blended) and **Draft Chat** (ask
  free-form questions - grounded in your live roster/available players) to decide.
- **Undo Last Pick** fixes a mis-click. **Reset Draft** wipes everything (confirm first).

## If something breaks mid-draft
- The static cheat sheet (`data/cheat_sheet.html`) always works with zero dependencies -
  use it as a pure fallback if the app itself is having issues.
- Auto-sync issues never block manual drafting - the **Draft** button always works.
