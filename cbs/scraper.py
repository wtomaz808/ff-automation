"""Read-only scraping functions for CBS Sports fantasy football pages.
Selectors were reverse-engineered from the live Dirty Water league site
(2026-08-30) and may need adjustment if CBS changes their page layout.
"""
from cbs.client import CBSClient


def get_draft_board_cells(page) -> list:
    """Parse /draft/board's pick cells. Returns list of dicts:
    {overall_pick, status, text} where status is 'pending', 'on_the_clock',
    or 'filled'. Caller is responsible for navigating `page` to /draft/board
    first (kept separate from CBSClient so a poller can reuse one page).
    """
    return page.evaluate(
        """
        () => {
            const cells = Array.from(document.querySelectorAll('td[id^="cellpick"]'));
            return cells.map(td => {
                const overallPick = parseInt(td.id.replace('cellpick', ''), 10);
                const sticker = td.querySelector('.sticker');
                const cls = sticker ? sticker.className : '';
                let status = 'pending';
                if (cls.includes('on-the-clock')) status = 'on_the_clock';
                else if (!cls.includes('pending')) status = 'filled';
                return { overallPick, status, text: (sticker ? sticker.innerText : '').trim() };
            });
        }
        """
    )



def get_my_roster() -> list:
    """Scrape the logged-in user's own roster from /teams."""
    with CBSClient() as cbs:
        page = cbs.get_page("/teams")
        rows = page.evaluate(
            """
            () => {
                const table = document.querySelector('table.data3');
                if (!table) return [];
                return Array.from(table.querySelectorAll('tr')).map(
                    r => Array.from(r.querySelectorAll('td')).map(c => c.innerText.trim())
                );
            }
            """
        )
        page.close()

    roster = []
    for row in rows:
        if len(row) == 3 and row[1] not in ("Pos", ""):
            pos, name = row[1], row[2]
            roster.append({"slot": pos, "player": None if name == "EMPTY" else name})
    return roster


def get_standings() -> list:
    """Scrape league standings from /standings/overall."""
    with CBSClient() as cbs:
        page = cbs.get_page("/standings/overall")
        rows = page.evaluate(
            """
            () => {
                const tables = Array.from(document.querySelectorAll('table'));
                const t = tables.find(t => t.innerText.includes('PCT'));
                if (!t) return [];
                return Array.from(t.querySelectorAll('tr')).map(
                    r => Array.from(r.querySelectorAll('td,th')).map(c => c.innerText.trim())
                );
            }
            """
        )
        page.close()

    header = None
    standings = []
    for row in rows:
        if not row:
            continue
        if row[0] == "TEAM":
            header = row
            continue
        if header and len(row) == len(header):
            standings.append(dict(zip([h.lower() for h in header], row)))
    return standings


def get_free_agents(limit: int = 30) -> list:
    """Scrape the free-agent/waiver-wire list from /stats/stats-main.
    NOTE: shows whichever position tab CBS defaults to (currently QB
    pre-season) - switching positions via the UI is not yet automated."""
    with CBSClient() as cbs:
        page = cbs.get_page("/stats/stats-main")
        rows = page.evaluate(
            """
            () => {
                const tables = Array.from(document.querySelectorAll('table'));
                const t = tables.sort((a, b) => b.querySelectorAll('tr').length - a.querySelectorAll('tr').length)[0];
                if (!t) return [];
                return Array.from(t.querySelectorAll('tr')).map(
                    r => Array.from(r.querySelectorAll('td,th')).map(c => c.innerText.trim())
                );
            }
            """
        )
        page.close()

    header = None
    free_agents = []
    for row in rows:
        if not row:
            continue
        if row[0] == "Action":
            header = [h.lower() for h in row]
            continue
        if header and len(row) == len(header) and len(free_agents) < limit:
            free_agents.append(dict(zip(header, row)))
    return free_agents
