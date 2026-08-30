const state = { availableCache: [], myTeamSlot: null, chatHistory: [], syncEnabled: false };

async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || res.statusText);
  }
  return res.json();
}

async function refreshAll() {
  await Promise.all([refreshLeagueInfo(), refreshBoard(), refreshAvailable(), refreshRecommendations(), refreshMyRoster(), refreshSyncStatus()]);
}

async function refreshSyncStatus() {
  const status = await api("/api/sync/status");
  state.syncEnabled = status.running;
  const btn = document.getElementById("sync-toggle-btn");
  btn.textContent = status.running ? "Disable CBS Auto-Sync" : "Enable CBS Auto-Sync";

  const banner = document.getElementById("sync-banner");
  if (!status.running) {
    banner.style.display = "none";
    return;
  }
  banner.style.display = "block";
  if (status.last_error) {
    banner.className = "sync-banner";
    banner.textContent = "CBS Auto-Sync error: " + status.last_error + " (fix and re-enable, or draft manually)";
  } else if (status.unmatched.length) {
    banner.className = "sync-banner";
    banner.textContent = "CBS Auto-Sync: couldn't confidently match pick(s) " +
      status.unmatched.map(u => `#${u.overall_pick} ("${u.text}")`).join(", ") +
      " - please enter manually below.";
  } else {
    banner.className = "sync-banner ok";
    banner.textContent = "CBS Auto-Sync active - picks are syncing automatically from the live draft board.";
  }
}

let leagueInfoLoaded = false;
async function refreshLeagueInfo() {
  if (leagueInfoLoaded) return;
  const info = await api("/api/league_info");
  document.getElementById("league-name").textContent = info.name;
  document.getElementById("draft-time").textContent = `Draft: ${info.draft_time} (${info.url})`;
  document.title = info.name;
  leagueInfoLoaded = true;
}

async function refreshBoard() {
  const board = await api("/api/board");
  state.myTeamSlot = board.my_slot;

  const banner = document.getElementById("turn-banner");
  banner.textContent = board.is_my_turn
    ? `YOUR TURN — Pick #${board.current_overall_pick} (Round ${board.current_round})`
    : `On the clock: ${board.on_clock_team} — Pick #${board.current_overall_pick} (Round ${board.current_round})`;
  banner.className = "turn-banner" + (board.is_my_turn ? " my-turn" : "");

  const container = document.getElementById("board-container");
  const teams = board.grid[0].length;
  const grid = document.createElement("div");
  grid.className = "board-grid";
  grid.style.gridTemplateColumns = `repeat(${teams}, 1fr)`;
  board.grid.forEach(row => {
    row.forEach(cell => {
      const div = document.createElement("div");
      div.className = "board-cell" + (cell.team_slot === board.my_slot ? " my-team" : "");
      const label = cell.player ? `${cell.player.name} (${cell.player.position})` : cell.team_name;
      div.innerHTML = `<div class="pick-num">#${cell.overall_pick}</div>${label}`;
      grid.appendChild(div);
    });
  });
  container.innerHTML = "";
  container.appendChild(grid);

  // populate team slot selector once
  const sel = document.getElementById("team-slot-select");
  if (!sel.options.length) {
    const teamNames = await api("/api/team_names");
    Object.entries(teamNames).forEach(([slot, name]) => {
      const opt = document.createElement("option");
      opt.value = slot;
      opt.textContent = name + (parseInt(slot) === board.my_slot ? " (me)" : "");
      if (parseInt(slot) === board.my_slot) opt.selected = true;
      sel.appendChild(opt);
    });
  }
}

async function refreshAvailable() {
  const position = document.getElementById("position-filter").value;
  const players = await api(`/api/available${position ? "?position=" + position : ""}`);
  state.availableCache = players;
  renderAvailable();
}

function renderAvailable() {
  const search = document.getElementById("search-box").value.toLowerCase();
  const tbody = document.querySelector("#available-table tbody");
  tbody.innerHTML = "";
  state.availableCache
    .filter(p => p.name.toLowerCase().includes(search))
    .slice(0, 150)
    .forEach(p => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${p.adp.toFixed(1)}</td>
        <td>${p.tier ?? ""}</td>
        <td>${p.name}</td>
        <td>${p.position}</td>
        <td>${p.team}</td>
        <td>${p.bye || ""}</td>
        <td><button class="draft-btn" data-id="${p.player_id}">Draft</button></td>
      `;
      tbody.appendChild(tr);
    });
  tbody.querySelectorAll(".draft-btn").forEach(btn => {
    btn.addEventListener("click", () => draftPlayer(parseInt(btn.dataset.id)));
  });
}

async function refreshRecommendations() {
  const teamSlot = document.getElementById("team-slot-select").value || "";
  const recs = await api(`/api/recommendations${teamSlot ? "?team_slot=" + teamSlot : ""}`);
  const container = document.getElementById("recommendations-list");
  container.innerHTML = "";
  recs.forEach(r => {
    const div = document.createElement("div");
    div.className = "rec-card";
    div.innerHTML = `
      <div class="name">${r.player.name} <span class="meta">(${r.player.position} - ${r.player.team})</span></div>
      <div class="meta">ADP ${r.player.adp.toFixed(1)} | Tier ${r.player.tier ?? "?"} | Score ${r.score}</div>
      <ul>${r.reasons.map(x => `<li>${x}</li>`).join("")}</ul>
      <button class="draft-btn" data-id="${r.player.player_id}">Draft This Player</button>
    `;
    div.querySelector(".draft-btn").addEventListener("click", () => draftPlayer(r.player.player_id));
    container.appendChild(div);
  });
}

async function refreshMyRoster() {
  const slot = state.myTeamSlot;
  if (!slot) return;
  const roster = await api(`/api/roster/${slot}`);
  const container = document.getElementById("my-roster-list");
  container.innerHTML = "";
  roster.forEach(p => {
    const div = document.createElement("div");
    div.className = "roster-slot";
    div.innerHTML = `<span>${p.name} (${p.position})</span><span>R${p.drafted_round}, Pick ${p.drafted_pick}</span>`;
    container.appendChild(div);
  });
}

async function draftPlayer(playerId) {
  const teamSlot = parseInt(document.getElementById("team-slot-select").value);
  try {
    await api("/api/draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ player_id: playerId, team_slot: teamSlot }),
    });
    await refreshAll();
  } catch (e) {
    alert(e.message);
  }
}

document.getElementById("undo-btn").addEventListener("click", async () => {
  try { await api("/api/undo", { method: "POST" }); await refreshAll(); }
  catch (e) { alert(e.message); }
});

document.getElementById("sim-until-turn-btn").addEventListener("click", async () => {
  try { await api("/api/simulate/until-my-turn", { method: "POST" }); await refreshAll(); }
  catch (e) { alert(e.message); }
});

document.getElementById("sim-full-mock-btn").addEventListener("click", async () => {
  if (!confirm("Auto-draft the ENTIRE mock draft, including your own picks?")) return;
  try { await api("/api/simulate/full-mock", { method: "POST" }); await refreshAll(); }
  catch (e) { alert(e.message); }
});

document.getElementById("reset-btn").addEventListener("click", async () => {
  if (!confirm("Reset the entire draft? This clears all picks.")) return;
  await api("/api/reset", { method: "POST" });
  location.reload();
});

document.getElementById("sync-toggle-btn").addEventListener("click", async () => {
  try {
    if (state.syncEnabled) {
      await api("/api/sync/stop", { method: "POST" });
    } else {
      await api("/api/sync/start", { method: "POST" });
    }
    await refreshSyncStatus();
  } catch (e) {
    alert(e.message);
  }
});

document.getElementById("position-filter").addEventListener("change", refreshAvailable);
document.getElementById("search-box").addEventListener("input", renderAvailable);
document.getElementById("team-slot-select").addEventListener("change", refreshRecommendations);

function appendChatMessage(role, text) {
  const container = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.className = "chat-msg " + role;
  div.textContent = text;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

document.getElementById("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("chat-input");
  const message = input.value.trim();
  if (!message) return;
  appendChatMessage("user", message);
  input.value = "";
  input.disabled = true;
  try {
    const res = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, history: state.chatHistory }),
    });
    appendChatMessage("assistant", res.reply);
    state.chatHistory.push({ role: "user", content: message });
    state.chatHistory.push({ role: "assistant", content: res.reply });
  } catch (err) {
    appendChatMessage("assistant", "Error: " + err.message);
  } finally {
    input.disabled = false;
    input.focus();
  }
});

refreshAll();
setInterval(refreshAll, 10000);
