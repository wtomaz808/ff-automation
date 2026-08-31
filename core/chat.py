"""RAG-lite draft chat: retrieves live draft context, then either asks Azure
OpenAI (if reachable) or falls back to a deterministic rules-based responder
grounded in the same context - so chat keeps working even if Azure is
unavailable during the live draft.
"""
from typing import Dict, List, Optional

from core.config import (
    AZURE_OPENAI_API_VERSION,
    AZURE_OPENAI_DEPLOYMENT,
    AZURE_OPENAI_ENDPOINT,
    LEAGUE,
    STARTER_SLOTS,
)
from core.draft_state import DraftState

SYSTEM_PROMPT = (
    "You are a fantasy football draft assistant for the Dirty Water Fantasy Football "
    "League (CBS Sports, 10-team PPR, NFL 2026). Give concise, actionable draft advice. "
    "Use the CONTEXT block (live draft state) as ground truth - don't contradict it. If "
    "asked who to draft, recommend specific players from the available list with brief "
    "reasoning."
)


def _build_context(state: DraftState) -> str:
    board = state.board()
    my_roster = state.team_roster(state.my_slot)
    counts = state.team_roster_counts(state.my_slot)
    recs = state.get_recommendations(top_n=8)
    available = state.available_players()[:25]

    lines = [
        f"League: {LEAGUE['teams']} teams, {LEAGUE['scoring'].upper()} scoring, snake draft, "
        f"I draft from slot {state.my_slot}.",
        f"Starter requirements: {STARTER_SLOTS}",
        f"Current pick: #{board['current_overall_pick']} (Round {board['current_round']}), "
        f"on the clock: {board['on_clock_team']}{' (ME)' if board['is_my_turn'] else ''}.",
        f"My roster so far ({len(my_roster)} players, by position count {counts}):",
    ]
    lines += [f"  - {p.name} ({p.position}, {p.team})" for p in my_roster] or ["  (none yet)"]
    lines.append("Top available players (ADP order):")
    lines += [f"  - {p.name} ({p.position}, {p.team}) ADP {p.adp:.1f} Tier {p.tier}" for p in available]
    lines.append("Current top recommendations for my team:")
    lines += [f"  - {r['player']['name']} ({r['player']['position']}): {'; '.join(r['reasons'])}" for r in recs]
    return "\n".join(lines)


def _fallback_reply(state: DraftState) -> str:
    """Deterministic, no-LLM response using the recommendation engine directly."""
    recs = state.get_recommendations(top_n=5)
    lines = ["(Azure OpenAI unavailable - showing live recommendations instead)", ""]
    for r in recs:
        p = r["player"]
        lines.append(f"- {p['name']} ({p['position']}, {p['team']}) - {'; '.join(r['reasons'])}")
    return "\n".join(lines)


def get_chat_reply(message: str, history: Optional[List[Dict[str, str]]] = None) -> str:
    state = DraftState()
    context = _build_context(state)

    try:
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider, AzureAuthorityHosts
        from openai import AzureOpenAI

        # DefaultAzureCredential + the Gov Cloud authority works both locally
        # (falls back to the signed-in `az login` session) and in Azure
        # Container Apps (uses the system-assigned managed identity) without
        # any code change between environments - no API keys either way.
        credential = DefaultAzureCredential(authority=AzureAuthorityHosts.AZURE_GOVERNMENT)
        token_provider = get_bearer_token_provider(credential, "https://cognitiveservices.azure.us/.default")
        client = AzureOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            azure_ad_token_provider=token_provider,
            api_version=AZURE_OPENAI_API_VERSION,
        )
        messages = [{"role": "system", "content": SYSTEM_PROMPT + "\n\nCONTEXT:\n" + context}]
        for turn in (history or [])[-6:]:
            messages.append(turn)
        messages.append({"role": "user", "content": message})

        response = client.chat.completions.create(
            model=AZURE_OPENAI_DEPLOYMENT,
            messages=messages,
            max_tokens=500,
            temperature=0.4,
        )
        return response.choices[0].message.content
    except Exception:
        return _fallback_reply(state)
