// Admin Analytics: live CTF & games numbers, refreshed every 10 seconds.
document.addEventListener("DOMContentLoaded", () => {
  const root = document.querySelector("[data-ctf-url]");
  if (!root) return;
  const NS = "http://www.w3.org/2000/svg";
  const $ = (sel) => root.querySelector(sel);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const svgEl = (tag, attrs, parent) => { const n = document.createElementNS(NS, tag); Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, String(v))); if (parent) parent.appendChild(n); return n; };
  const fmt = (n) => Number(n || 0).toLocaleString("en-IN");
  const ago = (iso) => {
    const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
    if (s < 60) return `${s}s ago`;
    if (s < 3600) return `${Math.round(s / 60)} min ago`;
    if (s < 86400) return `${Math.round(s / 3600)} h ago`;
    return `${Math.round(s / 86400)} d ago`;
  };
  let lastOk = null;

  const kpi = (label, value, note, hero) => {
    const box = el("div", `an-kpi${hero ? " an-kpi-hero an-kpi-live" : ""}`);
    box.append(el("span", "an-kpi-label", label), el("strong", "an-kpi-value", value));
    if (note) box.append(el("small", "an-kpi-note", note));
    return box;
  };
  const bars = (list, rows, unit) => {
    list.textContent = "";
    const max = Math.max(1, ...rows.map((r) => r.count));
    rows.forEach((r) => {
      const li = el("li", "an-bar-row");
      li.append(el("span", "an-bar-label", r.label));
      const track = svgEl("svg", { class: "an-bar-track", width: "100%", height: 8, "aria-hidden": "true" });
      if (r.count) svgEl("rect", { class: "an-bar-fill", x: 0, y: 0, width: `${(r.count / max) * 100}%`, height: 8, rx: 4 }, track);
      li.append(track, el("span", "an-bar-value", `${fmt(r.count)}`));
      li.title = `${r.label}: ${fmt(r.count)} ${unit}`;
      list.appendChild(li);
    });
  };

  const render = (d) => {
    const opens = (d.opens.arena || 0) + (d.opens.lab || 0);
    const joins = (d.gate.find((g) => g.label.startsWith("Clicked")) || {}).count || 0;
    const k = $("[data-ctf-kpis]");
    k.textContent = "";
    k.append(
      kpi("Playing right now", fmt(d.live_now), "active in the last 5 minutes", true),
      kpi("Players", fmt(d.players_total), `${fmt(d.players_24h)} in the last 24 h`),
      kpi("Flags captured", fmt(d.flags_total), "Arena + Lab + recon"),
      kpi("Game opens", fmt(opens), `Arena ${fmt(d.opens.arena || 0)} · Lab ${fmt(d.opens.lab || 0)}`),
      kpi("Hints used", fmt(d.hints), "across both games"),
      kpi("Joined via gate", fmt(joins), "clicked through to Discord"),
    );
    const tracks = $("[data-ctf-tracks]");
    tracks.textContent = "";
    d.tracks.forEach((t) => {
      const card = el("article", "an-card");
      const head = el("header", "an-card-head");
      head.append(el("h2", "", t.name), el("p", "", `${fmt(t.players)} players · ${fmt(t.completed)} completed it`));
      const list = el("ul", "an-bars");
      bars(list, t.levels.map((l, i) => ({ label: `${i + 1}. ${l.label}`, count: l.count })), "players captured it");
      card.append(head, list);
      tracks.appendChild(card);
    });
    bars($("[data-ctf-gate]"), d.gate, "players");
    // Hourly columns
    const box = $("[data-ctf-hourly]");
    box.textContent = "";
    const max = Math.max(1, ...d.hourly);
    const svg = svgEl("svg", { class: "an-ctf-hours", viewBox: "0 0 480 120", preserveAspectRatio: "none", role: "img", "aria-label": `Game events per hour, last 24 hours: ${d.hourly.join(", ")}` }, box);
    svgEl("line", { x1: 0, y1: 110, x2: 480, y2: 110, class: "an-axis" }, svg);
    d.hourly.forEach((v, i) => {
      const h = (v / max) * 100;
      const r = svgEl("rect", { x: i * 20 + 3, y: 110 - h, width: 14, height: Math.max(h, v ? 2 : 0), rx: 3, class: `an-ctf-hour${i === 23 ? " now" : ""}` }, svg);
      svgEl("title", {}, r).textContent = `${v} events`;
    });
    const total = d.hourly.reduce((a, b) => a + b, 0);
    box.appendChild(el("p", "an-kpi-note", `${fmt(total)} events in the last 24 hours`));
    // Feed
    const feed = $("[data-ctf-feed]");
    feed.textContent = "";
    if (!d.recent.length) feed.appendChild(el("li", "an-empty", "No one has played yet. Share the site and watch this fill up."));
    d.recent.forEach((e) => {
      const li = el("li");
      li.append(el("b", "", e.who), document.createTextNode(` ${e.what}`), el("span", "an-muted", ` · ${ago(e.at)}`));
      feed.appendChild(li);
    });
  };

  const stamp = () => {
    const u = $("[data-ctf-updated]");
    u.textContent = lastOk ? `Updated ${ago(lastOk.toISOString())}` : "Waiting for data…";
  };
  const refresh = async () => {
    if (document.hidden) return;
    try {
      const res = await fetch(root.dataset.ctfUrl, { credentials: "same-origin", headers: { Accept: "application/json" } });
      if (!res.ok) throw new Error(String(res.status));
      render(await res.json());
      lastOk = new Date();
      root.classList.remove("is-stale");
    } catch (e) {
      root.classList.add("is-stale");
    }
    stamp();
  };
  refresh();
  setInterval(refresh, 10000);
  setInterval(stamp, 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
});
