"""League configuration for the DWFFL fantasy draft assistant."""

# --- Your league settings (CBS Sports "Dirty Water Fantasy Football League") ---
LEAGUE_NAME = "Dirty Water Fantasy Football League"
LEAGUE_URL = "https://dwater.football.cbssports.com"
DRAFT_DATETIME_DISPLAY = "8/30/26 8:00 PM ET"  # per CBS draft settings - confirm vs. any other time you were told

LEAGUE = {
    "year": 2026,
    "teams": 10,
    # Confirmed PPR (1 pt/reception) by user.
    # (maps to FFC's ppr/half-ppr/standard ADP data sets)
    "scoring": "ppr",
    "my_draft_position": 3,  # 1-indexed pick slot in round 1 (snake draft)
    "rounds": 17,  # per CBS draft settings (17 rounds, 90 sec/pick, draft robot enabled)
}

# Starting lineup requirements, per CBS roster limits (Starters: 9 total).
STARTER_SLOTS = {
    "QB": 1,
    "RB": 2,
    "WR": 2,
    "TE": 1,
    "FLEX": 1,  # RB/WR/TE eligible
    "K": 1,
    "DST": 1,
}
FLEX_ELIGIBLE = {"RB", "WR", "TE"}

BENCH_SLOTS = 7  # CBS allows 7-8 bench spots, no dedicated IR/practice-squad slots

# Max players you may roster per position (CBS "Roster Total" column) - useful
# later for waiver-wire/roster-building logic, not enforced during drafting.
ROSTER_MAX_PER_POSITION = {"QB": 4, "RB": 7, "WR": 7, "TE": 3, "K": 3, "DST": 3}

# CBS awards 6 pts/passing TD (vs. the typical 4 that most public ADP/ranking
# sources assume) plus long-TD bonuses. No free ADP source models this
# exactly, so "standard" is the closest available proxy - QBs (especially
# dual-threat ones) are likely undervalued by ADP alone in this league.
QB_PASSING_TD_BONUS_NOTE = (
    "Note: this league pays 6 pts/passing TD (vs. the usual 4), so QB value "
    "here likely runs a bit higher than public ADP reflects."
)

# Fantasy Football Calculator uses different codes for K/DST than CBS.
FFC_POSITION_MAP = {
    "QB": "QB",
    "RB": "RB",
    "WR": "WR",
    "TE": "TE",
    "K": "PK",
    "DST": "DEF",
}
FFC_POSITION_MAP_REVERSE = {v: k for k, v in FFC_POSITION_MAP.items()}

SCORING_MAP = {
    "ppr": "ppr",
    "half-ppr": "half-ppr",
    "standard": "standard",
}

# Azure OpenAI (Gov Cloud) - used for the live draft-chat/RAG feature.
# No API key: auth is via Azure AD (AzureCliCredential locally / managed
# identity once deployed), scoped with the "Cognitive Services OpenAI User"
# role on this resource.
AZURE_OPENAI_ENDPOINT = "https://ff-automation-openai.openai.azure.us/"
AZURE_OPENAI_DEPLOYMENT = "gpt-4.1-mini"
AZURE_OPENAI_API_VERSION = "2024-10-21"
