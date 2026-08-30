"""Generates a printable static cheat sheet (CSV + HTML) as a fallback in
case the live web UI/MCP tools aren't usable during the draft."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import csv
from core.data_sources import fetch_adp_players
from core.recommend import assign_tiers

OUT_DIR = Path(__file__).resolve().parent.parent / "data"


def main():
    players = fetch_adp_players()
    assign_tiers(players)

    csv_path = OUT_DIR / "cheat_sheet.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Rank", "Tier", "Name", "Position", "Team", "ADP", "Bye"])
        for i, p in enumerate(players, start=1):
            writer.writerow([i, p.tier, p.name, p.position, p.team, p.adp, p.bye])

    html_path = OUT_DIR / "cheat_sheet.html"
    rows = "".join(
        f"<tr><td>{i}</td><td>{p.tier}</td><td>{p.name}</td><td>{p.position}</td>"
        f"<td>{p.team}</td><td>{p.adp:.1f}</td><td>{p.bye}</td></tr>"
        for i, p in enumerate(players, start=1)
    )
    html_path.write_text(
        "<html><head><meta charset='utf-8'><title>DWFFL Cheat Sheet</title>"
        "<style>body{font-family:sans-serif} table{border-collapse:collapse;width:100%}"
        "td,th{border:1px solid #ccc;padding:4px 8px;text-align:left}"
        "tr:nth-child(even){background:#f2f2f2}</style></head><body>"
        "<h1>DWFFL 2026 Draft Cheat Sheet</h1>"
        "<table><tr><th>Rank</th><th>Tier</th><th>Name</th><th>Pos</th>"
        f"<th>Team</th><th>ADP</th><th>Bye</th></tr>{rows}</table></body></html>",
        encoding="utf-8",
    )

    print(f"Wrote {len(players)} players to:\n  {csv_path}\n  {html_path}")


if __name__ == "__main__":
    main()
