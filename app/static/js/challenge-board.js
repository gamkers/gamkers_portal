// Live challenge leaderboard: refreshes every few seconds and ticks running clocks.
document.addEventListener("DOMContentLoaded", () => {
  const fullscreen = document.querySelector("[data-fullscreen]");
  if (fullscreen && document.documentElement.requestFullscreen) {
    fullscreen.addEventListener("click", () => {
      if (document.fullscreenElement) document.exitFullscreen();
      else document.body.requestFullscreen().catch(() => {});
    });
  } else if (fullscreen) {
    fullscreen.hidden = true;
  }

  const board = document.querySelector("[data-board]");
  if (!board || !board.dataset.stateUrl) return;
  const rowsEl = board.querySelector("[data-rows]");
  const podium = board.querySelector("[data-podium]");
  const limit = Number(board.dataset.limit);
  let offset = Number(board.dataset.serverNow) - Date.now();
  let seen = new Set([...rowsEl.querySelectorAll(".cp-tr")].map((row) => row.dataset.key));

  const fmt = (ms) => {
    ms = Math.max(0, Math.floor(ms));
    const tenths = Math.floor(ms / 100) % 10;
    const total = Math.floor(ms / 1000);
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h ? `${h}:${pad(m)}:${pad(s)}.${tenths}` : `${pad(m)}:${pad(s)}.${tenths}`;
  };

  const cell = (cls, text, extra = "") => {
    const span = document.createElement("span");
    span.className = `${cls} ${extra}`.trim();
    span.setAttribute("role", "cell");
    span.textContent = text;
    return span;
  };

  const renderPodium = (ranked) => {
    [2, 1, 3].forEach((place) => {
      const box = podium.querySelector(`.cp-place-${place}`);
      const p = ranked[place - 1];
      box.classList.toggle("is-empty", !p);
      box.querySelector(".cp-place-name").textContent = p ? p.name : "Waiting for a finisher";
      box.querySelector(".cp-place-college").textContent = p ? p.college : "";
      box.querySelector(".cp-place-time").textContent = p ? p.time : "--:--.-";
    });
  };

  const render = (state) => {
    const frag = document.createDocumentFragment();
    const nextSeen = new Set();
    state.participants.forEach((p) => {
      const key = `${p.number}:${p.status}`;
      nextSeen.add(key);
      const row = document.createElement("div");
      row.className = `cp-tr is-${p.status}${p.rank && p.rank <= 3 ? " is-top" : ""}${seen.has(key) ? "" : " is-new"}`;
      row.setAttribute("role", "row");
      row.dataset.status = p.status;
      row.dataset.started = p.started_ms || "";
      row.dataset.key = key;
      const time = cell("cp-time", p.time || "--:--.-", "r");
      time.dataset.time = "";
      row.append(
        cell("cp-rank", p.rank ? String(p.rank) : "–"),
        cell("cp-num", `#${p.number}`),
        cell("cp-name", p.name),
        cell("cp-college", p.college),
        cell("cp-state", p.status_label),
        time,
      );
      frag.append(row);
    });
    if (!state.participants.length) {
      const empty = document.createElement("p");
      empty.className = "cp-empty";
      empty.textContent = "No one has started yet. Times appear here the moment the first timer starts.";
      frag.append(empty);
    }
    rowsEl.replaceChildren(frag);
    seen = nextSeen;
    renderPodium(state.participants.filter((p) => p.rank));
    Object.entries(state.counts).forEach(([key, value]) => {
      const el = board.querySelector(`[data-count="${key}"]`);
      if (el) el.textContent = value;
    });
    tick();
  };

  const tick = () => {
    const now = Date.now() + offset;
    rowsEl.querySelectorAll('.cp-tr[data-status="running"]').forEach((row) => {
      row.querySelector("[data-time]").textContent = fmt(Math.min(limit, now - Number(row.dataset.started)));
    });
  };

  const refresh = async () => {
    if (document.hidden) return;
    try {
      const response = await fetch(board.dataset.stateUrl, { cache: "no-store", credentials: "same-origin" });
      if (!response.ok) return;
      const state = await response.json();
      offset = state.server_now_ms - Date.now();
      render(state);
    } catch (error) { /* keep showing the last results */ }
  };

  setInterval(tick, 100);
  setInterval(refresh, 4000);
});
