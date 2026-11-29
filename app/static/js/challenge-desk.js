// Challenge control desk: Start/Stop without reloads, live timers, and a
// sync every few seconds so several volunteers' devices agree.
document.addEventListener("DOMContentLoaded", () => {
  const desk = document.querySelector("[data-desk]");
  if (!desk) return;

  const list = desk.querySelector("[data-list]");
  const toast = desk.querySelector("[data-toast]");
  const search = desk.querySelector("[data-search]");
  const csrf = document.querySelector('meta[name="csrf-token"]').content;
  const limit = Number(desk.dataset.limit);
  let offset = Number(desk.dataset.serverNow) - Date.now(); // server clock minus ours
  let filter = "all";
  let state = null;
  let busy = false;
  let lastSignature = "";

  const LABELS = { registered: "Waiting", running: "Running", finished: "Finished", time_up: "Time up", disqualified: "Disqualified" };
  const ORDER = { running: 0, registered: 1, finished: 2, time_up: 3, disqualified: 4 };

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

  const say = (message, isError = false) => {
    toast.textContent = message;
    toast.classList.toggle("is-error", isError);
    toast.hidden = false;
    clearTimeout(say.timer);
    say.timer = setTimeout(() => { toast.hidden = true; }, 3500);
  };

  const post = async (url, body) => {
    const data = body || new FormData();
    data.set("csrf_token", csrf);
    const response = await fetch(url, { method: "POST", body: data, headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" });
    let json = {};
    try { json = await response.json(); } catch (error) { /* non-JSON error page */ }
    if (!response.ok || json.ok === false) throw new Error(json.error || `Request failed (${response.status}).`);
    return json;
  };

  const actionUrl = (id, action) => desk.dataset.actionUrl.replace("PID", id).replace("ACTION", action);

  const button = (label, cls, id, action) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `dk-btn ${cls}`;
    b.textContent = label;
    b.dataset.id = id;
    b.dataset.action = action;
    return b;
  };

  const render = () => {
    if (!state) return;
    const term = (search.value || "").trim().toLowerCase();
    const rows = [...state.participants]
      .sort((a, b) => (ORDER[a.status] - ORDER[b.status])
        || (a.status === "running" ? a.started_ms - b.started_ms : 0)
        || (a.status === "finished" ? a.elapsed_ms - b.elapsed_ms : a.number - b.number));
    const frag = document.createDocumentFragment();
    let shown = 0;
    rows.forEach((p) => {
      const done = ["finished", "time_up", "disqualified"].includes(p.status);
      if (filter === "registered" && p.status !== "registered") return;
      if (filter === "running" && p.status !== "running") return;
      if (filter === "done" && !done) return;
      const text = `${p.name} ${p.college} #${p.number}`.toLowerCase();
      if (term && !text.includes(term)) return;
      shown += 1;
      const row = document.createElement("article");
      row.className = `dk-row is-${p.status}`;
      row.dataset.id = p.id;
      row.dataset.status = p.status;
      row.dataset.started = p.started_ms || "";
      const num = document.createElement("span"); num.className = "dk-num"; num.textContent = `#${p.number}`;
      const who = document.createElement("div"); who.className = "dk-who";
      const name = document.createElement("b"); name.textContent = p.name;
      const college = document.createElement("span"); college.textContent = p.college;
      who.append(name, college);
      const chip = document.createElement("span"); chip.className = "dk-chip";
      chip.textContent = p.status === "finished" && p.rank ? `Finished · rank ${p.rank}` : LABELS[p.status];
      const time = document.createElement("span"); time.className = "dk-time"; time.dataset.time = "";
      time.textContent = p.elapsed_ms != null ? fmt(p.elapsed_ms) : "00:00.0";
      const btns = document.createElement("div"); btns.className = "dk-btns";
      if (p.status === "registered") btns.append(button("Start", "start", p.id, "start"));
      else if (p.status === "running") btns.append(button("Stop", "stop", p.id, "stop"));
      else btns.append(button("Reset", "reset", p.id, "reset"));
      row.append(num, who, chip, time, btns);
      frag.append(row);
    });
    list.replaceChildren(frag);
    if (!shown) {
      const empty = document.createElement("p");
      empty.className = "dk-empty";
      empty.textContent = state.participants.length ? "Nobody matches this search or filter." : "No participants yet. Share the registration page or add a walk-in.";
      list.append(empty);
    }
    Object.entries(state.counts).forEach(([key, value]) => {
      const el = desk.querySelector(`[data-count="${key}"]`);
      if (el) el.textContent = value;
    });
    tick();
  };

  const tick = () => {
    const now = Date.now() + offset;
    let expired = false;
    list.querySelectorAll('.dk-row[data-status="running"]').forEach((row) => {
      const elapsed = now - Number(row.dataset.started);
      const time = row.querySelector("[data-time]");
      if (elapsed >= limit) { time.textContent = fmt(limit); expired = true; return; }
      time.textContent = fmt(elapsed);
      const left = limit - elapsed;
      row.classList.toggle("is-ending", left <= 60000);
    });
    if (expired && !busy) refresh();
  };

  const refresh = async () => {
    try {
      const response = await fetch(desk.dataset.stateUrl, { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin", cache: "no-store" });
      if (!response.ok) return;
      const json = await response.json();
      offset = json.server_now_ms - Date.now();
      // Only rebuild the list when something changed (e.g. another volunteer
      // pressed Start), so a button is never swapped out mid-click.
      const signature = JSON.stringify(json.participants.map((p) => [p.id, p.status, p.started_ms, p.elapsed_ms, p.rank]));
      const changed = signature !== lastSignature;
      lastSignature = signature;
      state = json;
      if (changed) render();
      else tick();
    } catch (error) { /* keep the last state; try again next tick */ }
  };

  list.addEventListener("click", async (event) => {
    const b = event.target.closest(".dk-btn");
    if (!b) return;
    event.preventDefault();
    const form = b.closest("form");
    const id = b.dataset.id || (form && form.action.match(/participants\/(\d+)\//)?.[1]);
    const action = b.dataset.action || (form && form.action.split("/").pop());
    if (!id || !action) return;
    if (action === "reset" && !window.confirm("Reset this participant's timer? Their recorded time will be cleared.")) return;
    busy = true;
    b.disabled = true;
    try {
      const json = await post(actionUrl(id, action));
      offset = json.state.server_now_ms - Date.now();
      state = json.state;
      lastSignature = JSON.stringify(state.participants.map((p) => [p.id, p.status, p.started_ms, p.elapsed_ms, p.rank]));
      render();
      const p = state.participants.find((item) => String(item.id) === String(id));
      if (p && action === "stop") say(`#${p.number} ${p.name}: ${p.status === "time_up" ? "Time up" : p.time}`);
      if (p && action === "start") say(`#${p.number} ${p.name} started.`);
    } catch (error) {
      say(error.message, true);
      b.disabled = false;
    } finally {
      busy = false;
    }
  });

  desk.querySelectorAll("[data-filter]").forEach((chip) => chip.addEventListener("click", () => {
    filter = chip.dataset.filter;
    desk.querySelectorAll("[data-filter]").forEach((c) => c.classList.toggle("is-on", c === chip));
    render();
  }));
  search.addEventListener("input", render);

  const addForm = desk.querySelector("[data-add-form]");
  if (addForm) {
    addForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const msg = addForm.querySelector("[data-add-msg]");
      try {
        const json = await post(desk.dataset.addUrl, new FormData(addForm));
        msg.textContent = `Added ${json.name} as #${json.number}.`;
        addForm.reset();
        refresh();
      } catch (error) {
        msg.textContent = error.message;
      }
    });
  }

  refresh();
  setInterval(tick, 100);
  setInterval(() => { if (!busy && !document.hidden) refresh(); }, 3000);
});
