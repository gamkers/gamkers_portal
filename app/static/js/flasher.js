// GAMKERS DIY: a REAL firmware flasher for the WiFi pentesting device.
// Uses the Web Serial API + esptool-js (vendored locally) to actually write the
// firmware to an ESP8266 over USB, with a live terminal log. Needs Chrome or
// Edge on a desktop over HTTPS (or localhost). Falls back to download links
// where Web Serial is unavailable. Runs as a module, loads esptool on demand.
(() => {
  "use strict";
  const root = document.getElementById("fl");
  const dataEl = document.getElementById("pj-flasher-data");
  if (!root || !dataEl) return;

  let cfg = {};
  try { cfg = JSON.parse(dataEl.textContent); } catch (e) { cfg = {}; }
  const firmwares = cfg.firmwares || [];

  const $ = (id) => document.getElementById(id);
  const termEl = $("fl-term");
  const connectBtn = $("fl-connect");
  const disconnectBtn = $("fl-disconnect");
  const flashBtn = $("fl-flash");
  const baudSel = $("fl-baud");
  const fwWrap = $("fl-fw");
  const barWrap = $("fl-progress");
  const barFill = $("fl-bar-fill");
  const barPct = $("fl-bar-pct");

  const supported = typeof navigator !== "undefined" && "serial" in navigator;

  // ── Terminal log ────────────────────────────────────────────
  const el = (cls, text) => { const n = document.createElement("div"); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const scroll = () => { termEl.scrollTop = termEl.scrollHeight; };
  let lastLine = null;
  const line = (text = "", cls = "") => { lastLine = el(`fl-line ${cls}`.trim(), text); termEl.appendChild(lastLine); scroll(); return lastLine; };
  const inline = (text) => { if (!lastLine) lastLine = line(""); lastLine.textContent += text; scroll(); };

  // esptool-js writes through this terminal interface.
  const espTerminal = {
    clean() { /* keep our banner; esptool only clears its own area */ },
    writeLine(data) { line(String(data)); },
    write(data) {
      const parts = String(data).split("\n");
      inline(parts[0]);
      for (let i = 1; i < parts.length; i++) line(parts[i]);
    },
  };

  // ── State ───────────────────────────────────────────────────
  let esptoolMod = null, transport = null, esploader = null, chipName = "", connected = false, flashing = false;
  let chosen = firmwares[0] || null;

  const setBusy = (b) => {
    flashing = b;
    connectBtn.disabled = b;
    disconnectBtn.disabled = b;
    baudSel.disabled = b || connected;
    flashBtn.disabled = b || !connected || !chosen;
    fwWrap.querySelectorAll("button").forEach((x) => { x.disabled = b; });
  };

  const buildFirmwareCards = () => {
    fwWrap.textContent = "";
    firmwares.forEach((f) => {
      const card = document.createElement("button");
      card.type = "button";
      card.className = `fl-fwcard is-${f.key}${f === chosen ? " is-on" : ""}`;
      card.setAttribute("aria-pressed", String(f === chosen));
      const span = (cls, text) => { const n = document.createElement("span"); n.className = cls; n.textContent = text; return n; };
      const name = document.createElement("b");
      name.textContent = f.name;
      card.append(span("fl-fw-team", f.team), name, span("fl-fw-desc", f.desc), span("fl-fw-size", f.size));
      card.addEventListener("click", () => {
        chosen = f;
        fwWrap.querySelectorAll(".fl-fwcard").forEach((c) => { c.classList.remove("is-on"); c.setAttribute("aria-pressed", "false"); });
        card.classList.add("is-on");
        card.setAttribute("aria-pressed", "true");
        flashBtn.disabled = !connected || flashing;
        if (connected) line(`Selected ${f.team} firmware: ${f.name}`, "hi");
      });
      fwWrap.appendChild(card);
    });
  };

  // ── Connect ─────────────────────────────────────────────────
  const connect = async () => {
    if (!supported) return;
    let port;
    try {
      port = await navigator.serial.requestPort();
    } catch (e) {
      line("No port selected. Plug in the board and click Connect again.", "warn");
      return;
    }
    setBusy(true);
    line("");
    line("Loading flasher engine...", "dim");
    try {
      if (!esptoolMod) esptoolMod = await import("./vendor/esptool.js");
      const { ESPLoader, Transport } = esptoolMod;
      transport = new Transport(port, true);
      const baudrate = parseInt(baudSel.value, 10) || 230400;
      esploader = new ESPLoader({ transport, baudrate, terminal: espTerminal });
      line("Connecting to the board... (hold BOOT/FLASH if it stalls)", "dim");
      chipName = await esploader.main();
      connected = true;
      line(`Connected: ${chipName}`, "ok");
      line(chosen ? `Ready to flash the ${chosen.team} firmware. Click the Flash button.` : "Pick a firmware, then click Flash.", "hi");
      connectBtn.hidden = true;
      disconnectBtn.hidden = false;
      setBusy(false);
    } catch (e) {
      line("Could not talk to the board: " + (e && e.message ? e.message : e), "err");
      line("Tips: use a USB data cable, install the CH340 driver, close Arduino IDE / other serial monitors, and try a lower baud.", "warn");
      await safeDisconnect();
      setBusy(false);
    }
  };

  const safeDisconnect = async () => {
    try { if (transport) await transport.disconnect(); } catch (e) { /* ignore */ }
    transport = null; esploader = null; connected = false;
    connectBtn.hidden = false; disconnectBtn.hidden = true;
    baudSel.disabled = false;
    flashBtn.disabled = true;
  };

  const disconnect = async () => { await safeDisconnect(); line("Disconnected. You can unplug the board.", "dim"); };

  // ── Flash ───────────────────────────────────────────────────
  const toBinaryString = (buf) => {
    const u8 = new Uint8Array(buf);
    let s = "";
    const chunk = 0x8000;
    for (let i = 0; i < u8.length; i += chunk) {
      s += String.fromCharCode.apply(null, u8.subarray(i, i + chunk));
    }
    return s;
  };

  const showProgress = (pct) => {
    barWrap.hidden = false;
    const p = Math.max(0, Math.min(100, Math.round(pct)));
    barFill.style.setProperty("width", p + "%");
    barPct.textContent = p + "%";
  };

  const flash = async () => {
    if (!connected || !esploader || !chosen) return;
    setBusy(true);
    try {
      line("");
      line(`Fetching ${chosen.name}...`, "dim");
      const res = await fetch(chosen.url, { cache: "no-store" });
      if (!res.ok) throw new Error("firmware download failed (" + res.status + ")");
      const data = toBinaryString(await res.arrayBuffer());
      line(`Firmware loaded: ${(data.length / 1024).toFixed(0)} KB. Writing at ${chosen.offsetLabel}...`, "warn");
      showProgress(0);
      await esploader.writeFlash({
        fileArray: [{ data, address: chosen.offset }],
        flashSize: "keep",
        eraseAll: false,
        compress: true,
        reportProgress: (idx, written, total) => showProgress((written / total) * 100),
      });
      showProgress(100);
      line("Write complete. Verifying and rebooting...", "hi");
      await hardReset();
      line("");
      line(`[+] ${chosen.team} firmware flashed. The board is rebooting now.`, chosen.key === "red" ? "red" : "blue");
      line("Watch the OLED: the GAMKERS splash, then the UI. Unplug and power it anywhere.", "hi");
      root.classList.add("is-done");
    } catch (e) {
      line("Flashing failed: " + (e && e.message ? e.message : e), "err");
      line("Try again: lower the baud to 115200, use a different USB cable/port, and make sure nothing else has the port open.", "warn");
    } finally {
      setBusy(false);
      disconnectBtn.disabled = false;
    }
  };

  const hardReset = async () => {
    try {
      if (!transport) return;
      await transport.setRTS(true);
      await new Promise((r) => setTimeout(r, 120));
      await transport.setRTS(false);
    } catch (e) { /* some boards auto-reset; ignore */ }
  };

  // ── Boot ────────────────────────────────────────────────────
  firmwares.forEach((f) => { f.offset = 0; f.offsetLabel = cfg.offset || "0x0"; });
  buildFirmwareCards();

  if (!supported) {
    root.classList.add("is-unsupported");
    connectBtn.disabled = true;
    flashBtn.disabled = true;
    baudSel.disabled = true;
    line("GAMKERS ESP8266 Flasher", "hi");
    line("");
    line("Your browser can't flash over USB (no Web Serial API).", "err");
    line("Open this page in Chrome or Edge on a computer, then reload.", "warn");
    line("On a phone, or to use another tool, download the firmware below.", "dim");
  } else {
    line("GAMKERS ESP8266 Flasher · real USB flashing", "hi");
    line("");
    line("1. Plug the board in with a USB data cable.", "dim");
    line("2. Pick a baud and a firmware (red or blue).", "dim");
    line("3. Click Connect, choose the board's serial port, then Flash.", "dim");
    line("");
    line("Ready when you are.", "ok");
  }

  connectBtn.addEventListener("click", connect);
  disconnectBtn.addEventListener("click", disconnect);
  flashBtn.addEventListener("click", flash);
})();
