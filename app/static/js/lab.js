// GAMKERS Hardware Lab: six circuit challenges on a workbench.
// Client-side only. Opened from the LAB_01 hexagon on the landing page
// (landing.js loads this file on first use). Progress lives in localStorage.
// Flags are stored encoded so they are not plain text; it is a puzzle, not a vault.
(() => {
  "use strict";
  if (window.GamkersLab) return;

  const STORE_KEY = "gmk-lab-v1";
  const track = (...args) => { if (window.gmkTrack) window.gmkTrack(...args); };
  const ARENA_KEY = "gmk-arena-v1";
  const ARENA_FLAGS = 7;
  const HINTS_TOTAL = 2;
  const NS = "http://www.w3.org/2000/svg";
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const dec = (s) => atob(s.split("").reverse().join(""));
  const FLAGS = [
    "9R2Ms91MoR3XkNjd0M3X3RDbfNXboBzeL10R",
    "9NncwADZf52MwBzXzNDd0c2XjFzZww2eL10R",
    "==Qf0JHMw91Z1J2Mk91MoR3Xk5WdwY2eL10R",
    "=03c5RzdsRzX4J3XwQ3X4R3eL10R",
    "=0HZzkHNsB3My9lM581MzQzeL10R",
    "9R2MsJWbzM3c08Fcxg2Y0NHMod2eL10R",
  ];

  // ── Site data (shared with the Arena) ───────────────────────
  let site = {};
  try { site = JSON.parse((document.getElementById("arena-data") || {}).textContent || "{}"); } catch (e) { site = {}; }
  const productUrl = (slug) => ((site.products || []).find((p) => p.slug === slug) || {}).url || "#products";

  // ── Progress ────────────────────────────────────────────────
  const fresh = () => ({ solved: [], hints: HINTS_TOTAL, hinted: [], claim: null });
  const load = () => { try { return Object.assign(fresh(), JSON.parse(localStorage.getItem(STORE_KEY) || "{}")); } catch (e) { return fresh(); } };
  let progress = load();
  const save = () => { try { localStorage.setItem(STORE_KEY, JSON.stringify(progress)); } catch (e) { /* private mode */ } };
  const solved = (i) => progress.solved.includes(i);
  const arenaDone = () => {
    try { return (JSON.parse(localStorage.getItem(ARENA_KEY) || "{}").solved || []).length >= ARENA_FLAGS; } catch (e) { return false; }
  };

  // ── DOM helpers ─────────────────────────────────────────────
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const sv = (tag, attrs = {}, parent = null, text) => {
    const e = document.createElementNS(NS, tag);
    Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, String(v)));
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  };
  const button = (label, cls, onClick) => {
    const b = el("button", `lab-btn ${cls || ""}`.trim(), label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  };
  const pressable = (node, label, onActivate) => {
    node.setAttribute("tabindex", "0");
    node.setAttribute("role", "button");
    node.setAttribute("aria-label", label);
    node.addEventListener("click", onActivate);
    node.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onActivate(); } });
    return node;
  };

  let root, svg, tabsEl, hintsEl, kickerEl, titleEl, taskEl, extraEl, controlsEl, statusEl, afterEl;
  let current = 0, cleanup = null, lastFocus = null;

  const setStatus = (msg, kind = "") => { statusEl.textContent = msg; statusEl.className = `lab-status ${kind}`.trim(); };
  const wait = (ms) => new Promise((r) => setTimeout(r, reduceMotion ? 0 : ms));

  // ── Drawing kit: gradients, PCB, parts ─────────────────────
  const defs = () => {
    const d = sv("defs", {}, svg);
    const lin = (id, stops, x2 = 0, y2 = 1) => { const g = sv("linearGradient", { id, x1: 0, y1: 0, x2, y2 }, d); stops.forEach(([o, c]) => sv("stop", { offset: o, "stop-color": c }, g)); };
    const rad = (id, stops) => { const g = sv("radialGradient", { id }, d); stops.forEach(([o, c, op = 1]) => sv("stop", { offset: o, "stop-color": c, "stop-opacity": op }, g)); };
    lin("g-pcb", [[0, "#11703f"], [0.55, "#0c5a32"], [1, "#083f23"]], 1, 1);
    lin("g-pcb-blue", [[0, "#1c4f8c"], [1, "#0f2f57"]], 1, 1);
    lin("g-pcb-red", [[0, "#c62828"], [1, "#7f1414"]], 1, 1);
    lin("g-chip", [[0, "#3a3f3b"], [1, "#141614"]]);
    lin("g-metal", [[0, "#f4f6f4"], [0.45, "#b7bcb7"], [0.55, "#d9ddd9"], [1, "#9aa09a"]], 1, 1);
    lin("g-case", [[0, "#3a3d3a"], [1, "#1f211f"]]);
    lin("g-batt", [[0, "#2f6fd6"], [0.5, "#1c4fa8"], [1, "#12357a"]], 1, 0);
    lin("g-res", [[0, "#efe3c4"], [0.5, "#d6c59a"], [1, "#b8a678"]]);
    rad("g-pad", [[0, "#fff1b8"], [0.55, "#e2b84e"], [1, "#9c7a22"]]);
    rad("g-glow-red", [[0, "#ff5c5c", 0.95], [0.4, "#ff3b3b", 0.45], [1, "#ff3b3b", 0]]);
    rad("g-glow-green", [[0, "#7dffa6", 0.95], [0.4, "#4ade80", 0.45], [1, "#4ade80", 0]]);
    const hatch = sv("pattern", { id: "p-hatch", width: 8, height: 8, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, d);
    sv("rect", { width: 8, height: 8, fill: "rgba(0,0,0,0)" }, hatch);
    sv("line", { x1: 0, y1: 0, x2: 0, y2: 8, stroke: "rgba(233,242,236,0.35)", "stroke-width": 2 }, hatch);
    const f = sv("filter", { id: "f-shadow", x: "-20%", y: "-20%", width: "140%", height: "160%" }, d);
    sv("feDropShadow", { dx: 0, dy: 3, stdDeviation: 3, "flood-color": "#000", "flood-opacity": 0.45 }, f);
  };
  const T = (x, y, txt, cls = "lab-silk sm", anchor = "start", parent = svg) => sv("text", { x, y, class: cls, "text-anchor": anchor }, parent, txt);
  const via = (x, y, p = svg) => { sv("circle", { cx: x, cy: y, r: 4.5, class: "lab-via" }, p); sv("circle", { cx: x, cy: y, r: 1.8, fill: "#062b17" }, p); };
  const hole = (x, y) => { sv("circle", { cx: x, cy: y, r: 11, class: "lab-hole-ring" }, svg); sv("circle", { cx: x, cy: y, r: 6, fill: "#0b1a2a" }, svg); };
  const smd = (x, y, kind = "r", rot = 0, label) => {
    const g = sv("g", { transform: `rotate(${rot} ${x} ${y})`, class: "lab-smd" }, svg);
    sv("rect", { x: x - 9, y: y - 5, width: 4, height: 10, class: "lab-cap-end" }, g);
    sv("rect", { x: x + 5, y: y - 5, width: 4, height: 10, class: "lab-cap-end" }, g);
    sv("rect", { x: x - 5, y: y - 4.5, width: 10, height: 9, fill: kind === "c" ? "#b98b5a" : "#1b1d1b" }, g);
    if (label) T(x, y - 9, label, "lab-silk xs", "middle");
  };
  const ic = (x, y, w, h, { label, sub, legs = "lr", n = 4, pin1 = true, parent = svg } = {}) => {
    const g = sv("g", { filter: "url(#f-shadow)" }, parent);
    const leg = (lx, ly, lw, lh) => sv("rect", { x: lx, y: ly, width: lw, height: lh, rx: 1, class: "lab-leg" }, g);
    const step = (len, i) => (len / (n + 1)) * (i + 1);
    for (let i = 0; i < n; i++) {
      if (legs.includes("l")) leg(x - 7, y + step(h, i) - 2.5, 8, 5);
      if (legs.includes("r")) leg(x + w - 1, y + step(h, i) - 2.5, 8, 5);
      if (legs.includes("t")) leg(x + step(w, i) - 2.5, y - 7, 5, 8);
      if (legs.includes("b")) leg(x + step(w, i) - 2.5, y + h - 1, 5, 8);
    }
    sv("rect", { x, y, width: w, height: h, rx: 3, fill: "url(#g-chip)", stroke: "#0b0c0b" }, g);
    if (pin1) sv("circle", { cx: x + 8, cy: y + 8, r: 3, fill: "#4b524c" }, g);
    if (label) T(x + w / 2, y + h / 2 + (sub ? -2 : 4), label, "lab-chip-txt", "middle", g);
    if (sub) T(x + w / 2, y + h / 2 + 13, sub, "lab-chip-txt sm", "middle", g);
    return g;
  };
  // A PCB with mounting holes, fiducials, logo, vias and a title block.
  const board = (title, { fill = "url(#g-pcb)", x = 24, y = 24, w = 752, h = 412, rev = "GAMKERS HW-LAB rev 1.3" } = {}) => {
    defs();
    sv("rect", { x, y, width: w, height: h, rx: 18, fill, class: "lab-board", filter: "url(#f-shadow)" }, svg);
    sv("rect", { x: x + 8, y: y + 8, width: w - 16, height: h - 16, rx: 12, class: "lab-board-edge" }, svg);
    [[x + 22, y + 22], [x + w - 22, y + 22], [x + 22, y + h - 22], [x + w - 22, y + h - 22]].forEach(([hx, hy]) => hole(hx, hy));
    [[x + 48, y + h - 22], [x + w - 48, y + 22]].forEach(([fx, fy]) => { sv("circle", { cx: fx, cy: fy, r: 4, fill: "#e8d9a6" }, svg); sv("circle", { cx: fx, cy: fy, r: 8, fill: "none", stroke: "rgba(233,242,236,0.4)" }, svg); });
    T(x + 44, y + 36, title, "lab-silk");
    T(x + w - 44, y + h - 16, rev, "lab-silk xs", "end");
    T(x + 70, y + h - 16, "⬡ GAMKERS · MADE IN INDIA", "lab-silk xs");
  };
  const led = (cx, cy, colour = "red", r = 5, parent = svg) => {
    const g = sv("g", { class: `lab-sled ${colour}` }, parent);
    sv("circle", { cx, cy, r: r * 3, fill: `url(#g-glow-${colour === "red" ? "red" : "green"})`, class: "halo" }, g);
    sv("rect", { x: cx - r, y: cy - r * 0.7, width: r * 2, height: r * 1.4, rx: 1.5, class: "lens" }, g);
    return g;
  };

  // ── Wiring: click a pad, then another, to lay a jumper wire ─
  const wiring = (pins, onChange) => {
    const wireLayer = sv("g", { class: "lab-wires" }, svg);
    const pinLayer = sv("g", {}, svg);
    const byId = new Map();
    const wires = [];
    let sel = null, colour = 0;
    const pos = (id) => byId.get(id).pin;
    const keyOf = (a, b) => [a, b].sort().join("|");
    const draw = () => {
      wireLayer.textContent = "";
      wires.forEach((w) => {
        const a = pos(w.a), b = pos(w.b);
        const droop = Math.max(50, Math.abs(a.x - b.x) * 0.25);
        const d = `M${a.x} ${a.y} C${a.x} ${a.y + droop}, ${b.x} ${b.y + droop}, ${b.x} ${b.y}`;
        const g = sv("g", {}, wireLayer);
        const hit = sv("path", { d, class: "lab-wire-hit" }, g);
        sv("path", { d, class: "lab-wire-outline" }, g);
        sv("path", { d, class: `lab-wire w${w.c}` }, g);
        sv("path", { d, class: "lab-wire-shine" }, g);
        sv("path", { d, class: "lab-wire-flow" }, g);
        pressable(hit, `Remove wire ${w.a} to ${w.b}`, () => { wires.splice(wires.indexOf(w), 1); draw(); onChange(api); });
      });
    };
    const choose = (id) => {
      if (sel === null) { sel = id; byId.get(id).node.classList.add("is-sel"); return; }
      byId.get(sel).node.classList.remove("is-sel");
      if (sel !== id && !wires.some((w) => keyOf(w.a, w.b) === keyOf(sel, id))) {
        wires.push({ a: sel, b: id, c: colour++ % 6 });
        draw();
        onChange(api);
      }
      sel = null;
    };
    pins.forEach((pin) => {
      const node = sv("g", { class: "lab-pin" }, pinLayer);
      sv("circle", { cx: pin.x, cy: pin.y, r: 16, class: "ring" }, node);
      sv("circle", { cx: pin.x, cy: pin.y, r: 10, class: "pad" }, node);
      sv("circle", { cx: pin.x, cy: pin.y, r: 3.5, class: "drill" }, node);
      if (pin.label) sv("text", { x: pin.x + (pin.lx || 15), y: pin.y + (pin.ly || 4), "text-anchor": pin.anchor || "start" }, node, pin.label);
      pressable(node, `Pad ${pin.name || pin.label || pin.id}`, () => choose(pin.id));
      byId.set(pin.id, { pin, node });
    });
    const api = {
      wires,
      flow: (on) => wireLayer.classList.toggle("flowing", !!on),
      has: (a, b) => wires.some((w) => keyOf(w.a, w.b) === keyOf(a, b)),
      reset: () => { wires.length = 0; if (sel) byId.get(sel).node.classList.remove("is-sel"); sel = null; draw(); },
      net: () => {
        const parent = {};
        const find = (x) => { parent[x] = parent[x] || x; return parent[x] === x ? x : (parent[x] = find(parent[x])); };
        pins.forEach((p) => find(p.id));
        wires.forEach((w) => { parent[find(w.a)] = find(w.b); });
        return find;
      },
    };
    return api;
  };

  const meter = (label, unit) => {
    const m = el("div", "lab-meter");
    const value = el("b", "", "--.--");
    m.append(el("span", "", label), value);
    return { node: m, set: (v, kind = "") => { value.textContent = `${v} ${unit}`.trim(); m.className = `lab-meter ${kind}`.trim(); } };
  };

  // ── Levels ──────────────────────────────────────────────────
  const LEVELS = [
    {
      title: "Light it up",
      task: "Wire the 5 V battery, resistor R1 and LED D1 into one loop so the LED glows. Click a gold pad, then another, to lay a jumper wire. Click a wire to remove it. Watch the ammeter.",
      hint: "Current flows + → R1 → LED long leg (A) → short leg (K) → −. R1 can sit on either side of the LED, but it must be in the loop.",
      learned: "An LED only conducts one way, from anode (A, the long leg) to cathode (K). With 5 V and a 2 V red LED, R1 drops 3 V: I = 3 V ÷ 220 Ω ≈ 13.6 mA, a safe glow. Without R1 the current spikes and the LED burns out. That's Ohm's law, V = I × R.",
      setup({ status, solve, extra }) {
        board("LAB_01 // LIGHT IT UP");
        // decorative copper and parts
        sv("path", { d: "M80 390 H300 V360 M520 390 H720 V330 M700 80 V140 H640", class: "lab-trace dim" }, svg);
        [[300, 360], [720, 330], [640, 140], [470, 400]].forEach(([vx, vy]) => via(vx, vy));
        smd(680, 380, "c", 0, "C3"); smd(700, 200, "r", 90, "R7"); smd(420, 395, "c", 0, "C1");
        // 18650 battery in a holder
        sv("rect", { x: 56, y: 120, width: 140, height: 220, rx: 10, fill: "#1a1c1a", filter: "url(#f-shadow)" }, svg);
        sv("rect", { x: 70, y: 140, width: 112, height: 180, rx: 14, fill: "url(#g-batt)" }, svg);
        sv("rect", { x: 104, y: 128, width: 44, height: 14, rx: 4, fill: "url(#g-metal)" }, svg);
        sv("rect", { x: 70, y: 200, width: 112, height: 60, fill: "rgba(255,255,255,0.08)" }, svg);
        T(126, 226, "5V", "lab-silk lg", "middle"); T(126, 246, "LI-ION · 2600mAh", "lab-silk xs", "middle");
        T(84, 170, "+", "lab-silk lg"); T(84, 312, "−", "lab-silk lg");
        sv("path", { d: "M196 175 H215 M196 285 H215", class: "lab-trace" }, svg);
        // 220 ohm resistor: red red brown gold
        sv("path", { d: "M330 140 H366 M474 140 H510", class: "lab-lead" }, svg);
        sv("rect", { x: 362, y: 121, width: 116, height: 38, rx: 18, fill: "url(#g-res)", stroke: "#8b7a52", filter: "url(#f-shadow)" }, svg);
        [[384, "#c0392b"], [401, "#c0392b"], [418, "#6b3d14"], [452, "#d4a73a"]].forEach(([bx, c]) => sv("rect", { x: bx, y: 121, width: 9, height: 38, fill: c }, svg));
        T(420, 108, "R1 · 220Ω ±5%", "lab-silk", "middle");
        T(420, 178, "red · red · brown · gold", "lab-silk xs", "middle");
        // 5 mm LED with lens highlight
        const ledG = sv("g", {}, svg);
        sv("circle", { cx: 602, cy: 236, r: 80, fill: "url(#g-glow-red)", class: "lab-led-glow" }, ledG);
        sv("path", { d: "M582 282 V350 M622 282 V330", class: "lab-lead" }, ledG);
        sv("path", { d: "M572 282 V238 a30 30 0 0 1 60 0 V282 Z", class: "lab-led-dome" }, ledG);
        sv("path", { d: "M582 270 V240 a20 20 0 0 1 12 -18", class: "lab-led-shine" }, ledG);
        sv("rect", { x: 566, y: 276, width: 72, height: 10, rx: 2, class: "lab-led-dome" }, ledG);
        const smoke = sv("g", { class: "lab-smoke" }, ledG);
        [0, 1, 2].forEach((i) => sv("circle", { cx: 596 + i * 8, cy: 220, r: 12 }, smoke));
        T(602, 190, "D1 · 5mm RED", "lab-silk", "middle");
        T(640, 300, "flat = K", "lab-silk xs");
        const amps = meter("Ammeter · DC", "mA");
        amps.set("0.0");
        extra.appendChild(amps.node);
        status("Circuit is open. Current needs a full loop from + back to −.");
        let resetting = false;
        wiring([
          { id: "B+", x: 215, y: 175, label: "BAT +", name: "battery plus" },
          { id: "B-", x: 215, y: 285, label: "BAT −", name: "battery minus" },
          { id: "R1a", x: 330, y: 140, label: "", name: "R1 left" },
          { id: "R1b", x: 510, y: 140, label: "", name: "R1 right" },
          { id: "A", x: 582, y: 354, label: "A (+)", lx: -16, ly: 30, anchor: "end", name: "LED anode" },
          { id: "K", x: 622, y: 334, label: "K (−)", lx: 16, ly: 26, name: "LED cathode" },
        ], (w) => {
          if (resetting) return;
          const n = w.net();
          const same = (a, b) => n(a) === n(b);
          ledG.classList.remove("is-lit");
          w.flow(false);
          if (same("B+", "B-")) { amps.set("> 2000", "bad"); return status("Short circuit! + and − are wired straight together. Pull that wire before the battery cooks.", "bad"); }
          const rBetween = (x, y) => (same(x, "R1a") && same("R1b", y)) || (same(x, "R1b") && same("R1a", y));
          if (same("B+", "A") && same("K", "B-")) {
            resetting = true;
            amps.set("162.0", "bad");
            ledG.classList.add("is-burnt");
            status("POP! No resistor means far too much current: D1 burned out. Fresh LED fitted, try again with R1 in the loop.", "bad");
            setTimeout(() => { ledG.classList.remove("is-burnt"); w.reset(); amps.set("0.0"); resetting = false; }, reduceMotion ? 600 : 1800);
            return null;
          }
          const lit = (rBetween("B+", "A") && same("K", "B-")) || (same("B+", "A") && rBetween("K", "B-"));
          const backwards = (rBetween("B+", "K") && same("A", "B-")) || (same("B+", "K") && rBetween("A", "B-"));
          if (lit) { ledG.classList.add("is-lit"); w.flow(true); amps.set("13.6", "ok"); status("It glows! A complete loop, the right way round, with R1 limiting the current to a safe 13.6 mA.", "ok"); solve(); return null; }
          amps.set("0.0");
          if (backwards) return status("The loop is closed but D1 stays dark and the ammeter reads 0: the LED is in backwards. Current enters at A (long leg).", "warn");
          return status("Circuit is open. Current needs a full loop from + back to −.");
        });
        return null;
      },
    },
    {
      title: "Logic lock",
      task: "Flip switches A to D so the lock's input goes HIGH. Glowing wires are HIGH (1), dark wires are LOW (0). The truth table updates live. Careful: A and C on together trips the tamper alarm.",
      hint: "Work backwards from the lock. The last gate is AND, so both inputs must be HIGH, which means D must be OFF (it feeds a NOT). Then make the XOR's two inputs different.",
      learned: "Every digital lock, keypad and microcontroller is built from gates like these. Reading a circuit backwards from the output is exactly how hardware hackers find which inputs open it.",
      setup({ status, solve, extra }) {
        board("LAB_02 // LOGIC LOCK");
        T(330, 58, "74HC08 · 74HC32 · 74HC86 · 74HC04", "lab-silk xs");
        smd(340, 400, "c", 0, "C1"); smd(380, 400, "r", 0, "R1"); via(430, 400); via(560, 210); via(470, 400);
        const st = { A: false, B: false, C: false, D: false };
        const nets = {};
        const net = (key, d) => { nets[key] = nets[key] || []; nets[key].push(sv("path", { d, class: "lab-net" }, svg)); };
        net("A", "M126 104 H190 V125 H232"); net("A", "M150 104 V80 H520 V90 H560");
        net("B", "M126 184 H190 V155 H232");
        net("C", "M126 274 H190 V295 H236"); net("C", "M160 274 V250 H350 V110 H560");
        net("D", "M126 364 H190 V325 H236"); net("D", "M190 364 H400");
        net("and1", "M312 140 H370 V205 H408");
        net("or1", "M312 310 H370 V235 H408");
        net("xor", "M480 220 H520 V265 H560");
        net("not", "M476 364 H520 V295 H560");
        net("out", "M640 280 H684");
        net("alarm", "M640 100 H672");
        const gate = (x, y, h, kind) => {
          const g = sv("g", { class: "lab-gate", filter: "url(#f-shadow)" }, svg);
          const m = y + h / 2;
          if (kind === "AND") sv("path", { d: `M${x} ${y} H${x + 42} A${h / 2} ${h / 2} 0 0 1 ${x + 42} ${y + h} H${x} Z` }, g);
          if (kind === "OR" || kind === "XOR") {
            const o = kind === "XOR" ? 8 : 0;
            sv("path", { d: `M${x + o} ${y} Q${x + o + 22} ${m} ${x + o} ${y + h} Q${x + 56} ${y + h} ${x + 80} ${m} Q${x + 56} ${y} ${x + o} ${y} Z` }, g);
            if (kind === "XOR") sv("path", { d: `M${x - 2} ${y} Q${x + 20} ${m} ${x - 2} ${y + h}`, class: "xor-line" }, g);
          }
          if (kind === "NOT") { sv("path", { d: `M${x} ${y} L${x + 60} ${m} L${x} ${y + h} Z` }, g); sv("circle", { cx: x + 68, cy: m, r: 7 }, g); }
          T(x + (kind === "NOT" ? 22 : 34), m + 5, kind, "lab-gate-txt", "middle", g);
        };
        gate(232, 105, 70, "AND"); gate(232, 275, 70, "OR"); gate(400, 185, 70, "XOR"); gate(400, 339, 50, "NOT"); gate(560, 245, 70, "AND"); gate(560, 70, 60, "AND");
        T(272, 98, "U1A", "lab-silk xs", "middle"); T(272, 268, "U2A", "lab-silk xs", "middle"); T(440, 178, "U3A", "lab-silk xs", "middle"); T(430, 332, "U4A", "lab-silk xs", "middle"); T(600, 238, "U1B", "lab-silk xs", "middle"); T(600, 63, "U1C", "lab-silk xs", "middle");
        const alarm = led(690, 100, "red", 9);
        T(690, 138, "TAMPER", "lab-silk sm", "middle");
        const lock = sv("g", { class: "lab-lock", filter: "url(#f-shadow)" }, svg);
        sv("path", { d: "M700 268 V250 a18 18 0 0 1 36 0 V268", class: "shackle" }, lock);
        sv("rect", { x: 690, y: 266, width: 56, height: 46, rx: 7, class: "body" }, lock);
        sv("circle", { cx: 718, cy: 285, r: 5, fill: "#0a0b0a" }, lock);
        sv("rect", { x: 716, y: 287, width: 4, height: 12, fill: "#0a0b0a" }, lock);
        T(718, 336, "SOLENOID LOCK", "lab-silk xs", "middle");
        const switches = {};
        ["A", "B", "C", "D"].forEach((k, i) => {
          const y = [90, 170, 260, 350][i];
          const g = sv("g", { class: "lab-switch" }, svg);
          sv("text", { x: 50, y: y + 19, "text-anchor": "end" }, g, k);
          sv("rect", { x: 60, y: y - 4, width: 60, height: 36, rx: 6, class: "base" }, g);
          sv("rect", { x: 64, y, width: 52, height: 28, rx: 14, class: "track" }, g);
          sv("rect", { x: 67, y: y + 3, width: 22, height: 22, rx: 11, class: "knob" }, g);
          T(90, y + 46, "OFF   ON", "lab-silk xs", "middle", g);
          pressable(g, `Switch ${k}`, () => { st[k] = !st[k]; update(); });
          switches[k] = g;
        });
        // Live truth table
        const table = el("div", "lab-truth");
        const cells = {};
        ["A", "B", "C", "D", "AND", "OR", "XOR", "NOT", "LOCK", "ALARM"].forEach((k) => {
          const c = el("div", "lab-truth-cell");
          const v = el("b", "", "0");
          c.append(el("span", "", k), v);
          table.appendChild(c);
          cells[k] = { c, v };
        });
        extra.appendChild(table);
        let done = false;
        function update() {
          const v = { ...st };
          v.and1 = v.A && v.B; v.or1 = v.C || v.D; v.xor = v.and1 !== v.or1; v.not = !v.D; v.out = v.xor && v.not; v.alarm = v.A && v.C;
          Object.entries(nets).forEach(([k, paths]) => paths.forEach((p) => p.classList.toggle("hi", !!v[k])));
          Object.entries(switches).forEach(([k, g]) => { g.classList.toggle("on", st[k]); g.setAttribute("aria-pressed", String(st[k])); });
          const vals = { A: v.A, B: v.B, C: v.C, D: v.D, AND: v.and1, OR: v.or1, XOR: v.xor, NOT: v.not, LOCK: v.out && !v.alarm, ALARM: v.alarm };
          Object.entries(vals).forEach(([k, on]) => { cells[k].v.textContent = on ? "1" : "0"; cells[k].c.classList.toggle("hi", !!on); cells[k].c.classList.toggle("bad", k === "ALARM" && on); });
          alarm.classList.toggle("is-lit", v.alarm);
          lock.classList.toggle("open", v.out && !v.alarm);
          if (v.alarm) return status("Tamper alarm! A and C together trip the sensor. The lock stays shut.", "bad");
          if (v.out) { status("Click. The lock's input is HIGH and the solenoid pulls the bolt.", "ok"); if (!done) { done = true; solve(); } return null; }
          return status(`Lock input: LOW (0). A=${+st.A} B=${+st.B} C=${+st.C} D=${+st.D}`);
        }
        update();
        return null;
      },
    },
    {
      title: "Find the UART",
      task: "This router board has an unlabelled 4-pin header J4. One pad is the debug serial TX, one RX, one VCC and one GND. The black probe is clipped to ground; touch each pad with the red probe, reboot the board to watch for activity, then label all four.",
      hint: "Ground reads 0 V and beeps. The pad whose trace runs to U3 (the voltage regulator) is VCC. Reboot and probe again: the pad that jumps around while booting is TX. The last one is RX.",
      learned: "Finding UART pads is step one of most hardware hacks. Boards print boot logs on TX, and many leave a root shell on that serial console. Multimeter + reboot is the classic way to tell the pins apart.",
      setup({ status, solve, extra, controls }) {
        board("LAB_03 // FIND THE UART", { rev: "WR-1200 MAIN rev B" });
        const ROLES = { P1: "TX", P2: "VCC", P3: "RX", P4: "GND" };
        // Ground pour along the bottom
        sv("rect", { x: 60, y: 362, width: 610, height: 40, rx: 6, fill: "url(#p-hatch)", class: "lab-pour" }, svg);
        T(70, 392, "GND POUR", "lab-silk xs");
        // RF shield cans, SoC, RAM, flash, regulator, crystal, jacks
        sv("rect", { x: 56, y: 72, width: 60, height: 60, rx: 4, fill: "url(#g-metal)", filter: "url(#f-shadow)" }, svg);
        T(86, 146, "Wi-Fi 2.4G", "lab-silk xs", "middle");
        sv("circle", { cx: 86, cy: 180, r: 9, fill: "url(#g-metal)" }, svg); sv("circle", { cx: 86, cy: 180, r: 3, fill: "#222" }, svg); T(86, 205, "ANT1", "lab-silk xs", "middle");
        const soc = ic(150, 100, 190, 150, { label: "MT7621A", sub: "U1 · SoC", legs: "lrtb", n: 9 });
        for (let r = 0; r < 3; r++) for (let c = 0; c < 6; c++) sv("circle", { cx: 192 + c * 21, cy: 210 + r * 9, r: 1.6, fill: "#4b524c" }, soc);
        ic(390, 96, 120, 46, { label: "DDR3 256MB", legs: "tb", n: 8 });
        ic(400, 168, 90, 40, { label: "U2 SPI FLASH", legs: "lr", n: 4 });
        ic(560, 110, 110, 70, { label: "AMS1117", sub: "U3 3.3V REG", legs: "b", n: 3, pin1: false });
        sv("rect", { x: 570, y: 96, width: 90, height: 18, rx: 2, fill: "url(#g-metal)" }, svg);
        sv("rect", { x: 96, y: 262, width: 40, height: 18, rx: 9, fill: "url(#g-metal)", filter: "url(#f-shadow)" }, svg); T(116, 296, "Y1 40MHz", "lab-silk xs", "middle");
        [[698, 90], [698, 170], [698, 250]].forEach(([jx, jy], i) => {
          sv("rect", { x: jx, y: jy, width: 70, height: 64, rx: 4, fill: "url(#g-metal)", filter: "url(#f-shadow)" }, svg);
          sv("rect", { x: jx + 10, y: jy + 14, width: 50, height: 36, rx: 3, fill: "#1a1c1a" }, svg);
          T(jx + 35, jy + 76, i ? `LAN${i}` : "WAN", "lab-silk xs", "middle");
        });
        smd(540, 205, "c", 90, "C12"); smd(620, 205, "c", 90, "C13"); smd(380, 200, "r", 90, "R4"); smd(150, 300, "c", 0, "C2"); smd(520, 330, "r", 0, "R21"); smd(600, 330, "r", 0, "R22");
        [[130, 330], [560, 290], [660, 300], [360, 90], [530, 150]].forEach(([vx, vy]) => via(vx, vy));
        // Status LEDs: SYS blinks while booting
        const sys = led(600, 260, "green", 5); T(600, 282, "SYS", "lab-silk xs", "middle");
        const pwr = led(640, 260, "green", 5); pwr.classList.add("is-lit"); T(640, 282, "PWR", "lab-silk xs", "middle");
        // Traces from the header
        sv("path", { d: "M300 300 V250", class: "lab-trace" }, svg);
        sv("path", { d: "M370 300 V230 H560 V180", class: "lab-trace" }, svg);
        sv("path", { d: "M440 300 V270 H330 V250", class: "lab-trace" }, svg);
        sv("path", { d: "M510 300 V362", class: "lab-trace" }, svg);
        sv("rect", { x: 278, y: 278, width: 254, height: 44, rx: 4, class: "lab-silk-box" }, svg);
        T(282, 338, "J4  (unpopulated, no labels)", "lab-silk xs");
        T(290, 292, "1", "lab-silk xs");
        // Probes: black clipped to ground, red follows your clicks
        sv("path", { d: "M760 440 C740 420, 700 410, 650 392", class: "lab-cable black" }, svg);
        sv("rect", { x: 632, y: 380, width: 30, height: 18, rx: 4, fill: "#1a1a1a", transform: "rotate(-20 647 389)" }, svg);
        const redCable = sv("path", { d: "", class: "lab-cable red" }, svg);
        const redTip = sv("path", { d: "", class: "lab-probe-tip" }, svg);
        const dmm = meter("Multimeter · DC V", "");
        dmm.set("--.-- V");
        const notes = el("p", "lab-task", "Click a pad on J4 to probe it.");
        const labels = el("div", "lab-labels");
        const selects = {};
        Object.keys(ROLES).forEach((p) => {
          const l = el("label", "", p);
          const s = el("select");
          ["?", "TX", "RX", "VCC", "GND"].forEach((o) => { const opt = el("option", "", o); opt.value = o; s.appendChild(opt); });
          l.appendChild(s);
          labels.appendChild(l);
          selects[p] = s;
        });
        extra.append(dmm.node, notes, labels);
        let booting = false, bootTimer = null;
        const pinNodes = {};
        const read = (p) => {
          const role = ROLES[p];
          const x = { P1: 300, P2: 370, P3: 440, P4: 510 }[p];
          redCable.setAttribute("d", `M790 20 C700 10, ${x + 80} 200, ${x + 26} 262`);
          redTip.setAttribute("d", `M${x + 26} 262 L${x + 4} 294 L${x} 300 L${x + 2} 290 Z`);
          let value, note, kind = "";
          if (role === "GND") { value = "0.00 V ♪"; note = `${p}: 0.00 V and the meter beeps for continuity with the ground pour.`; }
          else if (role === "VCC") { value = "3.30 V"; note = `${p}: rock-steady 3.30 V. Follow its trace across the board.`; }
          else if (role === "RX") { value = "3.28 V"; note = `${p}: about 3.3 V and quiet, even during boot.`; }
          else if (booting) { value = "1.6~3.3 V"; kind = "warn"; note = `${p}: the reading jumps all over the place while the board boots!`; }
          else { value = "3.30 V"; note = `${p}: 3.30 V right now. Try probing it while the board boots.`; }
          dmm.set(value, kind);
          notes.textContent = note;
        };
        ["P1", "P2", "P3", "P4"].forEach((p, i) => {
          const x = 300 + i * 70;
          const g = sv("g", { class: "lab-pin" }, svg);
          sv("circle", { cx: x, cy: 300, r: 16, class: "ring" }, g);
          if (i === 0) sv("rect", { x: x - 10, y: 290, width: 20, height: 20, rx: 2, class: "pad" }, g);
          else sv("circle", { cx: x, cy: 300, r: 10, class: "pad" }, g);
          sv("circle", { cx: x, cy: 300, r: 3.5, class: "drill" }, g);
          sv("text", { x, y: 274, "text-anchor": "middle" }, g, p);
          pressable(g, `Probe pad ${p}`, () => read(p));
          pinNodes[p] = g;
        });
        controls.append(
          button("⟲ Reboot board", "", () => {
            booting = true;
            pinNodes.P1.classList.add("lab-pad-active");
            sys.classList.add("is-lit", "blink");
            status("Rebooting... U-Boot is printing its boot log for 5 seconds. Probe now!", "warn");
            clearTimeout(bootTimer);
            bootTimer = setTimeout(() => { booting = false; pinNodes.P1.classList.remove("lab-pad-active"); sys.classList.remove("blink"); status("Boot finished. The board is idle again."); }, 5000);
          }),
          button("Check labels", "acc", () => {
            const right = Object.keys(ROLES).filter((p) => selects[p].value === ROLES[p]).length;
            if (right === 4) { status("All four pads identified. That's your UART: TX, RX, VCC, GND.", "ok"); solve(); }
            else status(`${right} of 4 correct. Measure again: voltage, trace and boot activity each tell you something.`, right ? "warn" : "bad");
          }),
        );
        status("Probe the pads. Nothing is labelled, just like a real board.");
        return () => clearTimeout(bootTimer);
      },
    },
    {
      title: "Wire the adapter",
      task: "You found the pads. Now wire the CP2102 USB-UART adapter to header J4 and open the serial console at 115200 baud. Get it right and the board boots straight into a root shell. Watch the adapter's TX/RX lights.",
      hint: "It's a crossover: board TX → adapter RXD, board RX → adapter TXD, and GND to GND so both share a reference. Leave VCC unconnected: the board has its own power.",
      learned: "TX always goes to RX. A shared ground makes the voltages mean the same thing on both sides, and you never back-power a board through VCC. Many routers, cameras and IoT devices hand you a root shell right here.",
      setup({ status, solve, extra, controls }) {
        board("LAB_04 // WIRE THE ADAPTER");
        // Router board section
        sv("rect", { x: 56, y: 92, width: 230, height: 280, rx: 10, fill: "url(#g-pcb-blue)", filter: "url(#f-shadow)" }, svg);
        T(70, 112, "WR-1200 · J4 UART", "lab-silk xs");
        ic(92, 150, 110, 110, { label: "MT7621A", sub: "SoC", legs: "lrtb", n: 7 });
        smd(110, 300, "c", 0); smd(150, 300, "r", 0); smd(190, 300, "c", 0); via(240, 120); via(240, 350);
        sv("rect", { x: 280, y: 128, width: 40, height: 224, rx: 4, class: "lab-silk-box" }, svg);
        sv("path", { d: "M202 175 H280 M202 205 V210 H280", class: "lab-trace" }, svg);
        const boardLed = led(250, 330, "green", 5); boardLed.classList.add("is-lit"); T(250, 352, "PWR", "lab-silk xs", "middle");
        // CP2102 adapter
        sv("rect", { x: 500, y: 110, width: 210, height: 240, rx: 10, fill: "url(#g-pcb-red)", filter: "url(#f-shadow)" }, svg);
        sv("rect", { x: 700, y: 190, width: 70, height: 80, rx: 4, fill: "url(#g-metal)", filter: "url(#f-shadow)" }, svg);
        sv("rect", { x: 712, y: 212, width: 46, height: 36, rx: 2, fill: "#1e1e1e" }, svg);
        [0, 1, 2, 3].forEach((i) => sv("rect", { x: 718 + i * 10, y: 214, width: 5, height: 10, fill: "#d8ad45" }, svg));
        ic(580, 190, 60, 60, { label: "CP2102", legs: "lrtb", n: 5 });
        T(610, 140, "USB ⇄ UART · 3.3V", "lab-silk xs", "middle");
        const ledPwr = led(560, 300, "red", 5); ledPwr.classList.add("is-lit");
        const ledTx = led(600, 300, "green", 5);
        const ledRx = led(640, 300, "green", 5);
        T(560, 322, "PWR", "lab-silk xs", "middle"); T(600, 322, "TXD", "lab-silk xs", "middle"); T(640, 322, "RXD", "lab-silk xs", "middle");
        smd(670, 160, "c", 90); smd(670, 270, "r", 90);
        // Serial console window
        const win = el("div", "lab-term");
        win.appendChild(el("div", "lab-term-bar", "screen /dev/ttyUSB0 115200"));
        const serial = el("div", "lab-serial", "[serial closed]");
        win.appendChild(serial);
        extra.appendChild(win);
        const w = wiring([
          { id: "TX", x: 300, y: 150, label: "TX", lx: -18, anchor: "end", name: "board TX" },
          { id: "RX", x: 300, y: 210, label: "RX", lx: -18, anchor: "end", name: "board RX" },
          { id: "GND", x: 300, y: 270, label: "GND", lx: -18, anchor: "end", name: "board GND" },
          { id: "VCC", x: 300, y: 330, label: "VCC", lx: -18, anchor: "end", name: "board VCC" },
          { id: "a3V3", x: 520, y: 150, label: "3V3", lx: 18, name: "adapter 3V3" },
          { id: "aTX", x: 520, y: 210, label: "TXD", lx: 18, name: "adapter TX" },
          { id: "aRX", x: 520, y: 270, label: "RXD", lx: 18, name: "adapter RX" },
          { id: "aGND", x: 520, y: 330, label: "GND", lx: 18, name: "adapter GND" },
        ], () => { w.flow(false); setStatus("Wires changed. Open the serial console to test."); });
        const boardPins = ["TX", "RX", "GND", "VCC"];
        let solvedHere = false, busy = false;
        const blink = async (ledEl, ms) => { ledEl.classList.add("is-lit"); await wait(ms); ledEl.classList.remove("is-lit"); };
        const open = button("▶ Open serial @115200", "acc", async () => {
          if (busy) return null;
          w.flow(false);
          const sameSide = w.wires.some((x) => boardPins.includes(x.a) === boardPins.includes(x.b));
          if (sameSide) { serial.textContent = "[no device]"; return status("Two pins on the same side are wired together. That's a short, not a connection.", "bad"); }
          if (w.has("VCC", "a3V3")) { serial.textContent = "[usb 1-1: over-current condition]\n[adapter disconnected]"; ledPwr.classList.remove("is-lit"); setTimeout(() => ledPwr.classList.add("is-lit"), 1200); return status("Unplug that VCC wire! The board has its own supply; feeding 3.3 V into it can fry the adapter or the board.", "bad"); }
          if (w.has("TX", "aTX") || w.has("RX", "aRX")) { serial.textContent = "[serial open]\n\n"; return status("Silence. TX talks and RX listens: two talkers wired together hear nothing. Cross them.", "warn"); }
          const data = w.has("TX", "aRX"), back = w.has("RX", "aTX"), gnd = w.has("GND", "aGND");
          if (data && !gnd) { serial.textContent = "[serial open]\n▒╫Ç¥▓§ÿ▒╪ûÑ▒Θ¬▓£\n╫▒Ç¥ÿ§▓╪"; blink(ledRx, 600); return status("Garbage on screen: data is flowing but there's no common ground, so the voltages don't line up.", "warn"); }
          if (!data) return status("Nothing on the screen yet. Which adapter pin listens to the board's TX?", "warn");
          busy = true;
          w.flow(true);
          serial.textContent = "[serial open @ 115200 8N1]\n";
          const lines = ["U-Boot 2018.09 (gamkers) for WR-1200", "DRAM:  256 MiB", "SF: Detected w25q128 with page size 256 Bytes", "Starting kernel ...", "[    0.000000] Linux version 4.14.180 (gcc 8.4.0)", "[    2.113000] serial8250: ttyS0 at MMIO 0x1e000c00", "[    3.402000] init: console on ttyS0, no password", "", "BusyBox v1.33 built-in shell (ash)", back ? "/ # id\nuid=0(root) gid=0(root)\n/ # cat /root/flag" : "(read-only: you can see the log but not type)"];
          for (const line of lines) {
            serial.textContent += `${line}\n`;
            serial.scrollTop = serial.scrollHeight;
            blink(ledRx, 90);
            await wait(170);
          }
          busy = false;
          if (!back) { w.flow(false); return status("You can read the boot log, but your keystrokes go nowhere: wire the board's RX too.", "warn"); }
          blink(ledTx, 300);
          serial.textContent += `${dec(FLAGS[3])}\n/ # _`;
          serial.scrollTop = serial.scrollHeight;
          status("Root shell over UART. Board TX → RXD, RX → TXD, shared GND, no VCC. Textbook.", "ok");
          if (!solvedHere) { solvedHere = true; solve(); }
          return null;
        });
        controls.append(open);
        status("Wire it up, then open the serial console.");
        return null;
      },
    },
    {
      title: "Tune the signal",
      task: "A fixed-code garage remote is transmitting nearby. Tune the SDR receiver until the scope locks onto the signal (the spectrum shows where the energy is), record it, then replay it to open the gate.",
      hint: "Most remotes in India use 433.92 MHz. Watch the spectrum peak, use the fine buttons to land exactly on it, then Record, then Replay.",
      learned: "Fixed-code remotes send the same signal every time, so capture-and-replay opens them. That's why modern systems use rolling codes. Tools like the Flipper Zero, HackRF and our Phantom32 do exactly this on the Sub-GHz band.",
      setup({ status, solve, extra, controls }) {
        defs();
        // Oscilloscope instrument
        sv("rect", { x: 24, y: 40, width: 520, height: 390, rx: 16, fill: "url(#g-case)", filter: "url(#f-shadow)", class: "lab-instrument" }, svg);
        T(44, 66, "GMK-SCOPE 2CH · 100 MHz · 1 GS/s", "lab-silk xs");
        const scope = sv("g", { class: "lab-scope" }, svg);
        sv("rect", { x: 44, y: 78, width: 380, height: 220, rx: 8, class: "screen" }, scope);
        for (let i = 1; i < 10; i++) sv("path", { d: `M${44 + i * 38} 78 V298`, class: "grid" }, scope);
        for (let i = 1; i < 8; i++) sv("path", { d: `M44 ${78 + i * 27.5} H424`, class: "grid" }, scope);
        sv("path", { d: "M44 188 H424 M234 78 V298", class: "grid axis" }, scope);
        const line = sv("polyline", { points: "" }, scope);
        T(54, 96, "CH1 · OOK · 1 ms/div · 1 V/div", "lab-scope-txt", "start", scope);
        const lockTxt = T(414, 96, "NO SIGNAL", "lab-scope-txt", "end", scope);
        // Spectrum strip under the scope
        const spec = sv("g", { class: "lab-spec" }, svg);
        sv("rect", { x: 44, y: 312, width: 380, height: 98, rx: 6, class: "screen" }, spec);
        T(54, 328, "SPECTRUM 430–440 MHz", "lab-scope-txt", "start", spec);
        const specLine = sv("polyline", { points: "" }, spec);
        const cursor = sv("path", { d: "", class: "lab-cursor" }, spec);
        T(54, 404, "430", "lab-scope-txt", "start", spec); T(414, 404, "440", "lab-scope-txt", "end", spec);
        // Knobs and buttons on the right of the scope
        [[470, 120, "TIME/DIV"], [470, 200, "VOLTS/DIV"], [470, 280, "TRIGGER"]].forEach(([kx, ky, kl]) => {
          sv("circle", { cx: kx, cy: ky, r: 22, fill: "url(#g-metal)", filter: "url(#f-shadow)" }, svg);
          sv("path", { d: `M${kx} ${ky} L${kx + 12} ${ky - 14}`, stroke: "#222", "stroke-width": 3 }, svg);
          T(kx, ky + 38, kl, "lab-silk xs", "middle");
        });
        [0, 1, 2].forEach((i) => sv("rect", { x: 448 + i * 18, y: 350, width: 14, height: 10, rx: 2, fill: i === 0 ? "#22c55e" : "#5a5e5a" }, svg));
        T(476, 380, "RUN · STOP", "lab-silk xs", "middle");
        // SDR dongle with antenna, remote, gate
        sv("rect", { x: 590, y: 70, width: 120, height: 34, rx: 8, fill: "url(#g-case)", filter: "url(#f-shadow)" }, svg);
        sv("rect", { x: 570, y: 78, width: 22, height: 18, rx: 2, fill: "url(#g-metal)" }, svg);
        sv("path", { d: "M710 87 H730 L752 30", stroke: "#9aa09a", "stroke-width": 4, "stroke-linecap": "round" }, svg);
        sv("circle", { cx: 752, cy: 30, r: 4, fill: "#9aa09a" }, svg);
        T(650, 92, "RTL-SDR", "lab-silk xs", "middle");
        const fob = sv("g", { filter: "url(#f-shadow)" }, svg);
        sv("rect", { x: 630, y: 150, width: 70, height: 100, rx: 22, fill: "#1f211f", stroke: "#3a3d3a" }, fob);
        sv("circle", { cx: 665, cy: 195, r: 13, fill: "#3a3d3a" }, fob);
        sv("circle", { cx: 665, cy: 228, r: 9, fill: "#3a3d3a" }, fob);
        const fobLed = led(665, 166, "red", 3, fob);
        T(665, 268, "REMOTE · 433?", "lab-silk xs", "middle");
        const waves = sv("path", { d: "M705 170 a12 12 0 0 1 0 22 M715 162 a22 22 0 0 1 0 38", fill: "none", stroke: "#7dffa6", "stroke-width": 2, class: "lab-waves" }, svg);
        sv("rect", { x: 586, y: 300, width: 16, height: 110, rx: 3, fill: "url(#g-metal)" }, svg);
        sv("rect", { x: 742, y: 300, width: 16, height: 110, rx: 3, fill: "url(#g-metal)" }, svg);
        const bar = sv("g", { class: "lab-gatebar" }, svg);
        sv("rect", { x: 600, y: 330, width: 144, height: 16, rx: 4, fill: "#e9ece9" }, bar);
        for (let i = 0; i < 6; i++) sv("rect", { x: 610 + i * 22, y: 330, width: 11, height: 16, fill: "#e5484d" }, bar);
        T(672, 428, "GARAGE GATE", "lab-silk sm", "middle");
        const freqOut = el("div", "lab-freq", "431.50 MHz");
        const range = el("input", "lab-range");
        Object.assign(range, { type: "range", min: "430", max: "440", step: "0.01", value: "431.5" });
        range.setAttribute("aria-label", "Receiver frequency in MHz");
        const sig = meter("Signal strength", "dBm");
        extra.append(freqOut, range, sig.node);
        let freq = 431.5, recorded = false, raf = null, last = 0, phase = 0, done = false;
        const BITS = [1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 0, 1, 0, 1];
        // The receiver has a little bandwidth: within ±0.01 MHz of the remote counts as locked.
        const locked = () => Math.abs(freq - 433.92) <= 0.0101;
        const amp = () => Math.exp(-(((freq - 433.92) / 0.12) ** 2));
        const fx = (f) => 44 + ((f - 430) / 10) * 380;
        const drawSpectrum = () => {
          const pts = [];
          for (let i = 0; i <= 160; i++) {
            const f = 430 + (i / 160) * 10;
            const peak = Math.exp(-(((f - 433.92) / 0.08) ** 2)) * 62;
            pts.push(`${fx(f).toFixed(1)},${(398 - 8 - Math.random() * 7 - peak).toFixed(1)}`);
          }
          specLine.setAttribute("points", pts.join(" "));
          cursor.setAttribute("d", `M${fx(freq).toFixed(1)} 316 V398`);
        };
        const setFreq = (f) => {
          freq = Math.round(Math.min(440, Math.max(430, f)) * 100) / 100;
          range.value = String(freq);
          freqOut.textContent = `${freq.toFixed(2)} MHz`;
          const a = amp();
          scope.classList.toggle("locked", locked());
          lockTxt.textContent = locked() ? "LOCKED · TRIG'D" : a > 0.05 ? "WEAK SIGNAL" : "NO SIGNAL";
          sig.set((-95 + a * 55).toFixed(0), locked() ? "ok" : "");
          rec.disabled = !locked() || done;
          const off = freq - 433.92;
          const near = `Close! You're ${Math.abs(off).toFixed(2)} MHz ${off > 0 ? "above" : "below"} the peak: tune ${off > 0 ? "down" : "up"}.`;
          if (!done) status(locked() ? "Locked on: a clean on/off keyed (OOK) burst. Hit ● Record." : a > 0.05 ? near : "Just noise. Watch the spectrum for a peak.", locked() ? "ok" : a > 0.05 ? "warn" : "");
          if (reduceMotion) { draw(); drawSpectrum(); }
        };
        const draw = () => {
          const a = amp();
          const pts = [];
          for (let i = 0; i <= 140; i++) {
            const x = 44 + (i / 140) * 380;
            const bit = BITS[Math.floor(((i + phase) / 140) * BITS.length * 2) % BITS.length];
            const noise = (Math.random() - 0.5) * 60 * (1 - a);
            pts.push(`${x.toFixed(1)},${(250 - bit * 110 * a + noise).toFixed(1)}`);
          }
          line.setAttribute("points", pts.join(" "));
          if (!reduceMotion) phase = (phase + 1.5) % 280;
          fobLed.classList.toggle("is-lit", Math.floor(phase / 20) % 2 === 0);
          waves.classList.toggle("on", Math.floor(phase / 20) % 2 === 0);
        };
        const loop = (t) => { if (t - last > 50) { last = t; draw(); drawSpectrum(); } raf = requestAnimationFrame(loop); };
        range.addEventListener("input", () => setFreq(parseFloat(range.value)));
        const rec = button("● Record", "", () => { recorded = true; replay.disabled = false; status("Captured 1.2 s of the remote's OOK signal to memory. Now replay it.", "ok"); });
        const replay = button("▶ Replay", "acc", () => {
          if (!recorded) return;
          bar.classList.add("open");
          status("Replaying the capture through the SDR... the gate opens. Fixed codes never stood a chance.", "ok");
          if (!done) { done = true; rec.disabled = true; setTimeout(solve, reduceMotion ? 0 : 1100); }
        });
        replay.disabled = true;
        controls.append(button("−0.1", "", () => setFreq(freq - 0.1)), button("−0.01", "", () => setFreq(freq - 0.01)), button("+0.01", "", () => setFreq(freq + 0.01)), button("+0.1", "", () => setFreq(freq + 0.1)), rec, replay);
        setFreq(431.5);
        draw(); drawSpectrum();
        if (!reduceMotion) raf = requestAnimationFrame(loop);
        return () => cancelAnimationFrame(raf);
      },
    },
    {
      title: "Build the GhostChip",
      task: "Assemble a GhostChip on a blank PCB. Pick a part from the tray, then click the footprint it belongs on to solder it. Read the silkscreen: designators and pad shapes tell you what goes where. One part in the tray doesn't belong on this board at all.",
      hint: "Match by shape: the big castellated footprint with the antenna keep-out is the ESP32-S3 module (U1), the 8-pad one is the flash chip (U2), the slot on the edge is USB-C (J1) and the tiny 2-pad one is the LED (D1).",
      learned: "Reading footprints and designators (U = chip, J = connector, D = diode/LED) is how you understand any PCB, whether you're building one or hacking one. GhostChip is our own board, built exactly like this.",
      setup({ status, solve, extra, controls }) {
        defs();
        // Workbench extras: a reel of solder and tweezers
        sv("circle", { cx: 70, cy: 400, r: 34, fill: "url(#g-metal)", filter: "url(#f-shadow)" }, svg); sv("circle", { cx: 70, cy: 400, r: 12, fill: "#1d4670" }, svg); T(70, 450, "SOLDER 0.6mm", "lab-silk xs", "middle");
        sv("path", { d: "M40 70 L190 50 M40 80 L190 54", stroke: "url(#g-metal)", "stroke-width": 5, "stroke-linecap": "round" }, svg);
        // USB-stick shaped PCB
        sv("path", { d: "M150 100 H640 Q672 100 672 132 V348 Q672 380 640 380 H150 Q118 380 118 348 V132 Q118 100 150 100 Z", fill: "url(#g-pcb)", filter: "url(#f-shadow)", class: "lab-board" }, svg);
        sv("path", { d: "M158 110 H632 Q662 110 662 140 V340 Q662 370 632 370 H158 Q128 370 128 340 V140 Q128 110 158 110 Z", class: "lab-board-edge" }, svg);
        T(146, 132, "GHOSTCHIP v2 · ESP32-S3 · AI BadUSB", "lab-silk sm");
        T(146, 364, "👻 GAMKERS HW · FCC-free prototype", "lab-silk xs");
        [[150, 352], [640, 128]].forEach(([fx2, fy2]) => sv("circle", { cx: fx2, cy: fy2, r: 4, fill: "#e8d9a6" }, svg));
        smd(560, 120, "c", 0, "C4"); smd(600, 120, "c", 0, "C5"); smd(580, 352, "r", 0, "R2"); smd(420, 352, "r", 0, "R3");
        sv("rect", { x: 560, y: 300, width: 26, height: 26, rx: 4, fill: "url(#g-metal)" }, svg); sv("circle", { cx: 573, cy: 313, r: 7, fill: "#222" }, svg); T(573, 340, "BOOT", "lab-silk xs", "middle");
        sv("rect", { x: 600, y: 300, width: 26, height: 26, rx: 4, fill: "url(#g-metal)" }, svg); sv("circle", { cx: 613, cy: 313, r: 7, fill: "#222" }, svg); T(613, 340, "RST", "lab-silk xs", "middle");
        [[410, 250], [430, 270], [550, 240], [600, 200], [380, 130]].forEach(([vx, vy]) => via(vx, vy));
        sv("path", { d: "M390 230 H440 V190 M540 185 H600 V230 M500 290 V250 H550", class: "lab-trace" }, svg);
        const FOOT = {
          U1: { x: 160, y: 150, w: 220, h: 170, part: "esp", why: "U1 is a big castellated module footprint with an antenna keep-out" },
          U2: { x: 450, y: 150, w: 90, h: 70, part: "flash", why: "U2 is an 8-pad SOIC footprint" },
          J1: { x: 640, y: 196, w: 60, h: 90, part: "usb", why: "J1 is a USB-C slot on the board edge" },
          D1: { x: 470, y: 280, w: 50, h: 28, part: "led", why: "D1 is a tiny 2-pad 0805 footprint" },
        };
        const PARTS = [
          { id: "esp", name: "ESP32-S3-WROOM-1", pkg: "castellated module · Wi-Fi + BLE" },
          { id: "flash", name: "W25Q128 flash", pkg: "SOIC-8 · 16 MB" },
          { id: "usb", name: "USB-C receptacle", pkg: "16-pin · board edge" },
          { id: "led", name: "Status LED (green)", pkg: "0805 · 2 pads" },
          { id: "cc1101", name: "CC1101 Sub-GHz radio", pkg: "castellated module · 433 MHz" },
        ];
        let pick = null;
        const placed = {};
        const tray = el("div", "lab-tray");
        const trayBtns = {};
        PARTS.forEach((p) => {
          const b = el("button", "lab-part");
          b.type = "button";
          b.append(el("span", "", p.name), el("small", "", p.pkg));
          b.addEventListener("click", () => {
            pick = pick === p.id ? null : p.id;
            Object.entries(trayBtns).forEach(([id, x]) => x.classList.toggle("is-sel", id === pick));
            if (pick) status(`Holding: ${p.name} in the tweezers. Click a footprint.`);
          });
          tray.appendChild(b);
          trayBtns[p.id] = b;
        });
        extra.appendChild(tray);
        let statusLed = null;
        const power = button("⚡ Power on (USB)", "acc", async () => {
          power.disabled = true;
          status("USB connected... ESP32-S3 boots, loads the AI payload engine...", "warn");
          await wait(700);
          statusLed.classList.add("is-lit", "blink");
          await wait(900);
          status("GhostChip is alive! It enumerates as a USB keyboard and blinks its status LED.", "ok");
          solve();
        });
        power.disabled = true;
        controls.appendChild(power);
        const solderFlash = (cx, cy) => {
          const f = sv("circle", { cx, cy, r: 6, class: "lab-solder" }, svg);
          setTimeout(() => f.remove(), reduceMotion ? 0 : 700);
        };
        Object.entries(FOOT).forEach(([ref, f]) => {
          const g = sv("g", { class: "lab-fp" }, svg);
          sv("rect", { x: f.x, y: f.y, width: f.w, height: f.h, rx: 4, class: "outline" }, g);
          if (ref === "U1") {
            sv("rect", { x: f.x + 6, y: f.y + 6, width: f.w - 12, height: 44, fill: "url(#p-hatch)" }, g);
            T(f.x + f.w / 2, f.y + 34, "ANTENNA KEEP-OUT", "lab-silk xs", "middle", g);
            for (let i = 0; i < 10; i++) sv("rect", { x: f.x + 12 + i * 20, y: f.y + f.h - 10, width: 10, height: 12, class: "fpad" }, g);
            for (let i = 0; i < 5; i++) { sv("rect", { x: f.x - 2, y: f.y + 62 + i * 20, width: 12, height: 10, class: "fpad" }, g); sv("rect", { x: f.x + f.w - 10, y: f.y + 62 + i * 20, width: 12, height: 10, class: "fpad" }, g); }
          }
          if (ref === "U2") { for (let i = 0; i < 4; i++) { sv("rect", { x: f.x + 4, y: f.y + 10 + i * 14, width: 16, height: 7, class: "fpad" }, g); sv("rect", { x: f.x + f.w - 20, y: f.y + 10 + i * 14, width: 16, height: 7, class: "fpad" }, g); } sv("circle", { cx: f.x - 6, cy: f.y + 12, r: 3, fill: "#e9f2ec" }, g); }
          if (ref === "J1") for (let i = 0; i < 8; i++) sv("rect", { x: f.x + 4, y: f.y + 8 + i * 10, width: 14, height: 5, class: "fpad" }, g);
          if (ref === "D1") { sv("rect", { x: f.x + 4, y: f.y + 6, width: 14, height: 16, class: "fpad" }, g); sv("rect", { x: f.x + f.w - 18, y: f.y + 6, width: 14, height: 16, class: "fpad" }, g); sv("path", { d: `M${f.x + f.w + 6} ${f.y + 4} V${f.y + f.h - 4}`, stroke: "#e9f2ec", "stroke-width": 2 }, g); }
          T(f.x, f.y - 8, ref, "lab-silk sm", "start", g);
          pressable(g, `Footprint ${ref}`, () => {
            if (placed[ref]) return status(`${ref} is already populated.`);
            if (!pick) return status("Pick a part from the tray first.", "warn");
            if (pick === "cc1101") return status("That radio belongs in the Phantom32, not the GhostChip. Leave it in the tray.", "warn");
            if (f.part !== pick) return status(`Doesn't fit: ${f.why}.`, "bad");
            placed[ref] = true;
            g.classList.add("placed");
            const name = PARTS.find((p) => p.id === pick).name;
            const cx = f.x + f.w / 2, cy = f.y + f.h / 2;
            if (ref === "U1") {
              const m = sv("g", { filter: "url(#f-shadow)" }, svg);
              sv("rect", { x: f.x + 2, y: f.y + 2, width: f.w - 4, height: f.h - 4, rx: 4, fill: "#103a24", stroke: "#0a2a19" }, m);
              sv("path", { d: `M${f.x + 16} ${f.y + 30} h20 v-14 h20 v14 h20 v-14 h20 v14 h20 v-14 h20 v14 h20`, fill: "none", stroke: "#d8ad45", "stroke-width": 3 }, m);
              sv("rect", { x: f.x + 14, y: f.y + 56, width: f.w - 28, height: f.h - 72, rx: 4, fill: "url(#g-metal)" }, m);
              T(cx, f.y + 100, "ESP32-S3-WROOM-1", "lab-chip-txt dark", "middle", m);
              T(cx, f.y + 118, "N16R8 · FCC ID 2AC7Z", "lab-chip-txt dark sm", "middle", m);
            } else if (ref === "U2") {
              ic(f.x + 18, f.y + 6, f.w - 36, f.h - 12, { label: "W25Q128", legs: "lr", n: 4 });
            } else if (ref === "J1") {
              const u = sv("g", { filter: "url(#f-shadow)" }, svg);
              sv("rect", { x: f.x + 4, y: f.y + 8, width: f.w + 10, height: f.h - 16, rx: 12, fill: "url(#g-metal)" }, u);
              sv("rect", { x: f.x + 30, y: f.y + 24, width: 26, height: f.h - 48, rx: 6, fill: "#1a1a1a" }, u);
            } else {
              statusLed = sv("g", { class: "lab-sled green" }, svg);
              sv("circle", { cx, cy, r: 30, fill: "url(#g-glow-green)", class: "halo" }, statusLed);
              sv("rect", { x: f.x + 8, y: f.y + 4, width: f.w - 16, height: f.h - 8, rx: 3, class: "lens" }, statusLed);
            }
            solderFlash(cx, cy);
            trayBtns[pick].disabled = true;
            trayBtns[pick].classList.remove("is-sel");
            pick = null;
            const left = Object.keys(FOOT).filter((r) => !placed[r]).length;
            status(left ? `${name} soldered onto ${ref}. ${left} to go.` : "Every footprint is populated and inspected. Plug it in.", left ? "" : "ok");
            power.disabled = left > 0;
            return null;
          });
        });
        status("Pick a part from the tray.");
        return null;
      },
    },
  ];

  // ── Flow ────────────────────────────────────────────────────
  const unlocked = (i) => i === 0 || solved(i) || solved(i - 1);
  const allDone = () => LEVELS.every((_, i) => solved(i));

  const renderTabs = () => {
    tabsEl.textContent = "";
    LEVELS.forEach((lvl, i) => {
      const b = el("button", "lab-tab", `${i + 1} ${lvl.title}`);
      b.type = "button";
      b.disabled = !unlocked(i);
      b.classList.toggle("is-current", i === current);
      b.classList.toggle("is-done", solved(i));
      if (!unlocked(i)) b.title = "Solve the previous board first";
      b.addEventListener("click", () => show(i));
      tabsEl.appendChild(b);
    });
    const fin = el("button", "lab-tab", "🏁 Finish");
    fin.type = "button";
    fin.disabled = !allDone();
    fin.classList.toggle("is-current", current === "finish");
    fin.addEventListener("click", () => show("finish"));
    tabsEl.appendChild(fin);
    hintsEl.textContent = `Hints left: ${progress.hints}/${HINTS_TOTAL}`;
  };

  const showLearned = (i) => {
    afterEl.textContent = "";
    const box = el("div", "lab-learned");
    box.append(el("b", "", "What you just learned. "), document.createTextNode(LEVELS[i].learned), el("span", "lab-flag", dec(FLAGS[i])));
    afterEl.appendChild(box);
    if (i === 5) {
      const a = el("a", "", "See the real GhostChip →");
      a.href = productUrl("ghostchip");
      a.className = "lab-btn";
      afterEl.appendChild(a);
    }
    const next = i < LEVELS.length - 1 ? i + 1 : "finish";
    afterEl.appendChild(button(next === "finish" ? "Claim your reward →" : `Next board: ${LEVELS[next].title} →`, "acc", () => show(next)));
  };

  const solveLevel = (i) => {
    if (!solved(i)) {
      progress.solved.push(i);
      save();
      track("flag", "lab", i);
      if (allDone()) track("complete", "lab");
    }
    renderTabs();
    showLearned(i);
  };

  const finish = () => {
    kickerEl.textContent = "All 6 boards cleared";
    titleEl.textContent = "Certified hardware hacker";
    taskEl.textContent = "You lit, decoded, probed, wired, captured and built your way through the GAMKERS Hardware Lab.";
    if (!progress.claim) {
      const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
      const rnd = new Uint32Array(6);
      window.crypto.getRandomValues(rnd);
      progress.claim = { code: `GMK-LAB-${Array.from(rnd, (n) => chars[n % chars.length]).join("")}`, at: new Date().toISOString() };
      save();
    }
    const box = el("div", "lab-finish");
    box.append(el("h3", "", "Claim your Hardware Lab role"));
    const code = el("p", "", "Your claim code: ");
    code.appendChild(el("code", "", progress.claim.code));
    const steps = el("p");
    const link = el("a", "", site.reward || "our Discord");
    link.href = site.reward || "#join";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    steps.append(document.createTextNode("1. Join the server: "), link, document.createTextNode(". 2. Post a screenshot of this screen with your claim code. 3. A moderator gives you the Hardware Lab role."));
    box.append(code, steps);
    if (arenaDone()) {
      box.appendChild(el("div", "lab-bonus", "★ FULL-STACK HACKER ★ You also rooted the Arena terminal. Post both claim codes together for the Full-stack hacker shout-out."));
    } else {
      box.appendChild(el("p", "", "Bonus: finish the Arena terminal too (the CTF hexagon) to become a Full-stack hacker."));
    }
    extraEl.appendChild(box);
    const reset = el("p", "lab-foot");
    const r = el("button", "", "Reset lab progress");
    r.type = "button";
    r.addEventListener("click", () => { if (window.confirm("Wipe your Hardware Lab progress on this device?")) { progress = fresh(); save(); show(0); } });
    reset.append(r);
    afterEl.appendChild(reset);
    setStatus("All flags collected.", "ok");
  };

  function show(i) {
    if (cleanup) { cleanup(); cleanup = null; }
    current = i;
    svg.textContent = "";
    [extraEl, controlsEl, afterEl].forEach((n) => { n.textContent = ""; });
    setStatus("");
    if (i === "finish") { renderTabs(); svg.setAttribute("viewBox", "0 0 800 460"); board("LAB // ALL BOARDS CLEARED"); sv("text", { x: 400, y: 250, class: "lab-silk lg", "text-anchor": "middle" }, svg, "★ 6 / 6 ★"); finish(); return; }
    const lvl = LEVELS[i];
    kickerEl.textContent = `Board ${i + 1} of ${LEVELS.length}`;
    titleEl.textContent = lvl.title;
    taskEl.textContent = lvl.task;
    const ctx = { status: setStatus, solve: () => solveLevel(i), extra: extraEl, controls: controlsEl };
    cleanup = lvl.setup(ctx) || null;
    // The flag only appears after solving the board in this visit, never on reopen.
    if (solved(i)) afterEl.appendChild(el("p", "lab-foot", "✓ Solved before. Solve it again to see the flag, or use the tabs to move on."));
    renderTabs();
  }

  const hint = () => {
    if (current === "finish") return;
    if (progress.hinted.includes(current)) return setStatus(`Hint: ${LEVELS[current].hint}`, "warn");
    if (progress.hints <= 0) return setStatus("No hints left. Experiment: nothing on this bench can really break.", "bad");
    progress.hints -= 1;
    progress.hinted.push(current);
    track("hint", "lab");
    save();
    renderTabs();
    setStatus(`Hint: ${LEVELS[current].hint}`, "warn");
    return null;
  };

  // ── Build ───────────────────────────────────────────────────
  const build = () => {
    root = el("div", "lab");
    root.hidden = true;
    root.setAttribute("role", "dialog");
    root.setAttribute("aria-modal", "true");
    root.setAttribute("aria-label", "GAMKERS Hardware Lab");
    const head = el("div", "lab-head");
    const title = el("div", "lab-title");
    title.append(el("b", "", "GAMKERS"), document.createTextNode(" HARDWARE LAB"));
    tabsEl = el("div", "lab-tabs");
    const right = el("div", "lab-head-right");
    hintsEl = el("span", "lab-hints");
    const exit = button("Exit ", "", close);
    exit.appendChild(el("kbd", "", "esc"));
    right.append(hintsEl, button("Hint", "", hint), exit);
    head.append(title, tabsEl, right);
    const body = el("div", "lab-body");
    const bench = el("div", "lab-bench");
    svg = sv("svg", { class: "lab-svg", viewBox: "0 0 800 460", role: "group", "aria-label": "Workbench" });
    bench.appendChild(svg);
    const side = el("aside", "lab-side");
    kickerEl = el("span", "lab-kicker");
    titleEl = el("h2");
    taskEl = el("p", "lab-task");
    extraEl = el("div");
    controlsEl = el("div", "lab-controls");
    statusEl = el("div", "lab-status");
    statusEl.setAttribute("aria-live", "polite");
    afterEl = el("div", "lab-after");
    side.append(kickerEl, titleEl, taskEl, extraEl, controlsEl, statusEl, afterEl, el("p", "lab-foot", "Progress is saved on this device · 2 hints for the whole lab"));
    body.append(bench, side);
    root.append(head, body);
    document.body.appendChild(root);
    root.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.preventDefault(); close(); } });
  };

  const open = () => {
    if (!root) build();
    lastFocus = document.activeElement;
    root.hidden = false;
    document.documentElement.classList.add("lab-lock");
    const first = LEVELS.findIndex((_, i) => !solved(i));
    show(first === -1 ? "finish" : first);
    const tab = tabsEl.querySelector(".is-current");
    if (tab) tab.focus({ preventScroll: true });
  };

  function close() {
    if (!root || root.hidden) return;
    if (cleanup) { cleanup(); cleanup = null; }
    root.hidden = true;
    document.documentElement.classList.remove("lab-lock");
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
    if (window.location.hash === "#lab") window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }

  window.GamkersLab = { open, close };
})();
