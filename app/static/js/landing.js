// Recon hunt: a message for people who open the developer console.
console.log(
  "%c GAMKERS %c Developer console? You think like a hacker.\n\nRecon flag: GMK{c0ns0l3_wh1sp3rs}\nSubmit it in the terminal (the CTF hexagon), then type `recon` for more clues.",
  "background:#22c55e;color:#03140a;font-weight:700;padding:4px 8px;border-radius:2px",
  "color:#7dffa6;font-family:monospace;font-size:12px",
);

// Anonymous play analytics for the games: a random per-browser player ID and
// the event, nothing else. Admins see the live numbers on the Analytics page.
window.gmkTrack = (kind, game = "", item = "") => {
  try {
    let v = localStorage.getItem("gmk-vid");
    if (!v) {
      v = Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(36).padStart(2, "0")).join("").slice(0, 16);
      localStorage.setItem("gmk-vid", v);
    }
    const body = JSON.stringify({ v, k: kind, g: game, i: item === "" ? "" : String(item) });
    if (navigator.sendBeacon) navigator.sendBeacon("/ctf/event", new Blob([body], { type: "text/plain" }));
    else fetch("/ctf/event", { method: "POST", body, keepalive: true, credentials: "omit" }).catch(() => {});
  } catch (e) { /* analytics must never break the page */ }
};
const gmkTrack = (...args) => window.gmkTrack(...args);

// GAMKERS landing: menu, active nav link, countdown, learning steps, quotes,
// scroll reveals, parallax, cursor spotlight and count-up numbers.
document.addEventListener("DOMContentLoaded", () => {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const canObserve = "IntersectionObserver" in window;
  const fold = window.innerHeight;
  const belowFold = (el) => el.getBoundingClientRect().top > fold;

  // Mobile menu
  const burger = document.querySelector(".x-burger");
  const menu = document.getElementById("x-mnav");
  if (burger && menu) {
    const setOpen = (open) => {
      burger.setAttribute("aria-expanded", String(open));
      menu.classList.toggle("is-open", open);
    };
    burger.addEventListener("click", () => setOpen(burger.getAttribute("aria-expanded") !== "true"));
    menu.querySelectorAll("a").forEach((link) => link.addEventListener("click", () => setOpen(false)));
  }

  // Highlight the nav link for the section in view
  const links = [...document.querySelectorAll(".x-links a[data-section]")];
  if (links.length && canObserve) {
    const byId = new Map(links.map((link) => [link.dataset.section, link]));
    const spy = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        links.forEach((link) => link.classList.toggle("is-active", link === byId.get(entry.target.id)));
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    byId.forEach((_link, id) => { const section = document.getElementById(id); if (section) spy.observe(section); });
  }

  // Next-event countdown
  const stub = document.querySelector("[data-countdown]");
  if (stub) {
    const target = Date.parse(stub.dataset.countdown);
    const cells = Object.fromEntries(["d", "h", "m", "s"].map((key) => [key, stub.querySelector(`[data-cd="${key}"]`)]));
    const pad = (n) => String(n).padStart(2, "0");
    const tick = () => {
      let left = Math.max(0, Math.floor((target - Date.now()) / 1000));
      const days = Math.floor(left / 86400); left -= days * 86400;
      const hours = Math.floor(left / 3600); left -= hours * 3600;
      const minutes = Math.floor(left / 60);
      if (cells.d) cells.d.textContent = pad(days);
      if (cells.h) cells.h.textContent = pad(hours);
      if (cells.m) cells.m.textContent = pad(minutes);
      if (cells.s) cells.s.textContent = pad(left - minutes * 60);
    };
    if (!Number.isNaN(target)) { tick(); setInterval(tick, 1000); }
  }

  // Learning path: one active step; rotates until the visitor picks one
  const stepList = document.querySelector("[data-steps]");
  if (stepList) {
    const steps = [...stepList.querySelectorAll(".x-step")];
    let current = 0;
    let timer = null;
    const activate = (index) => {
      current = index;
      steps.forEach((step, i) => {
        step.classList.toggle("is-active", i === index);
        step.querySelector("button").setAttribute("aria-expanded", String(i === index));
      });
    };
    const stop = () => { if (timer) { clearInterval(timer); timer = null; } };
    steps.forEach((step, i) => step.querySelector("button").addEventListener("click", () => { stop(); activate(i); }));
    if (!reduceMotion && canObserve) {
      new IntersectionObserver(([entry]) => {
        if (entry.isIntersecting && !timer && stepList.dataset.touched !== "1") {
          timer = setInterval(() => activate((current + 1) % steps.length), 3600);
        } else if (!entry.isIntersecting) {
          stop();
        }
      }, { threshold: 0.4 }).observe(stepList);
      stepList.addEventListener("pointerdown", () => { stepList.dataset.touched = "1"; stop(); });
    }
  }

  // Testimonials
  const quotes = document.querySelector("[data-quotes]");
  if (quotes) {
    const slides = [...quotes.querySelectorAll(".x-quote-slide")];
    let index = 0;
    const show = (next) => {
      index = (next + slides.length) % slides.length;
      slides.forEach((slide, i) => slide.classList.toggle("is-active", i === index));
    };
    const prev = quotes.querySelector("[data-quote-prev]");
    const next = quotes.querySelector("[data-quote-next]");
    if (prev) prev.addEventListener("click", () => show(index - 1));
    if (next) next.addEventListener("click", () => show(index + 1));
  }

  // Pause looping animations (tickers, hero loops, terminals) while their
  // block is off screen, so only what's visible costs anything.
  if (canObserve) {
    const pauser = new IntersectionObserver((entries) => {
      entries.forEach((entry) => entry.target.classList.toggle("x-paused", !entry.isIntersecting));
    }, { rootMargin: "100px 0px" });
    document.querySelectorAll(".x-hero, .x-sec, .x-ticker").forEach((block) => pauser.observe(block));
  }

  if (reduceMotion) return; // everything below is decorative motion

  // Count-up numbers
  const countUp = (el) => {
    const raw = el.dataset.count;
    const target = parseFloat(raw);
    const decimals = (raw.split(".")[1] || "").length;
    const start = performance.now();
    const duration = 1600;
    const step = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const value = target * (1 - Math.pow(1 - t, 3));
      el.textContent = decimals ? value.toFixed(decimals) : Math.round(value).toLocaleString("en-US");
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };

  if (canObserve) {
    const counters = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        countUp(entry.target);
        counters.unobserve(entry.target);
      });
    }, { threshold: 0.6 });
    document.querySelectorAll("[data-count]").forEach((el) => counters.observe(el));

    // Reveal blocks, staggered grids and section divider lines. Only things
    // that start below the fold are hidden first, so nothing on screen blinks.
    const reveal = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        const el = entry.target;
        reveal.unobserve(el);
        if (el.classList.contains("x-sec")) { el.classList.remove("x-wait"); return; }
        if (el.hasAttribute("data-stagger")) {
          const kids = [...el.children];
          kids.forEach((kid) => kid.classList.add("x-kid-in"));
          // Drop the per-child delays afterwards so hovers react instantly.
          setTimeout(() => kids.forEach((kid) => {
            kid.classList.remove("x-kid", "x-kid-in");
            kid.style.transitionDelay = "";
          }), 1400 + kids.length * 70);
          return;
        }
        el.classList.add("x-in");
        el.classList.remove("x-pre");
      });
    }, { rootMargin: "0px 0px -8% 0px" });

    document.querySelectorAll(".x-sec").forEach((sec) => {
      if (belowFold(sec)) { sec.classList.add("x-wait"); reveal.observe(sec); }
    });
    document.querySelectorAll(".x-rv").forEach((el) => {
      if (belowFold(el)) { el.classList.add("x-pre"); reveal.observe(el); }
    });
    document.querySelectorAll("[data-stagger]").forEach((group) => {
      if (!belowFold(group)) return;
      [...group.children].forEach((kid, i) => {
        kid.classList.add("x-kid");
        kid.style.transitionDelay = `${Math.min(i, 10) * 70}ms`;
      });
      reveal.observe(group);
    });
  }

  // Scroll-linked: progress bar, hero hexagon parallax, photo parallax
  const bar = document.querySelector(".x-progress span");
  const hero = document.querySelector(".x-hero");
  const hexes = [...document.querySelectorAll(".x-hexw")];
  const hexRates = [0.16, 0.07, 0.22];
  const photos = [...document.querySelectorAll("[data-parallax]")];
  let ticking = false;
  const onScroll = () => {
    ticking = false;
    const y = window.scrollY;
    const max = document.documentElement.scrollHeight - window.innerHeight;
    if (bar) bar.style.setProperty("--progress", max > 0 ? (y / max).toFixed(4) : "0");
    if (hero && y < hero.offsetHeight) {
      hexes.forEach((hex, i) => hex.style.setProperty("--py", `${(-y * hexRates[i % hexRates.length]).toFixed(1)}px`));
    }
    const vh = window.innerHeight;
    photos.forEach((photo) => {
      const rect = photo.getBoundingClientRect();
      if (rect.bottom < 0 || rect.top > vh) return;
      const offset = (rect.top + rect.height / 2 - vh / 2) * -0.08;
      photo.style.setProperty("--pp", `${Math.max(-40, Math.min(40, offset)).toFixed(1)}px`);
    });
  };
  window.addEventListener("scroll", () => {
    if (!ticking) { ticking = true; requestAnimationFrame(onScroll); }
  }, { passive: true });
  onScroll();

  // Cursor spotlight on cards
  if (window.matchMedia("(hover: hover)").matches) {
    document.addEventListener("pointermove", (event) => {
      const card = event.target.closest && event.target.closest(".x-tile, .x-ev, .x-prod, .x-lead-card, .x-pillar");
      if (!card) return;
      const rect = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${event.clientX - rect.left}px`);
      card.style.setProperty("--my", `${event.clientY - rect.top}px`);
    }, { passive: true });
  }
});

// GAMKERS games: the Arena terminal (CTF hexagon) and the Hardware Lab (LAB
// hexagon). Their scripts and styles load only when someone opens them, so the
// landing page stays light.
(() => {
  const data = document.getElementById("arena-data");
  if (!data) return;
  const games = {
    arena: { js: data.dataset.js, css: data.dataset.css, api: "GamkersArena", hash: "#arena", attr: "data-arena-open" },
    lab: { js: data.dataset.labJs, css: data.dataset.labCss, api: "GamkersLab", hash: "#lab", attr: "data-lab-open" },
  };
  const loading = {};
  const load = (name) => {
    const game = games[name];
    if (window[game.api]) return Promise.resolve();
    if (loading[name]) return loading[name];
    loading[name] = new Promise((resolve, reject) => {
      const css = document.createElement("link");
      css.rel = "stylesheet";
      css.href = game.css;
      document.head.appendChild(css);
      const js = document.createElement("script");
      js.src = game.js;
      js.onload = () => resolve();
      js.onerror = () => { loading[name] = null; reject(new Error(`${name} failed to load`)); };
      document.body.appendChild(js);
    });
    return loading[name];
  };
  // First unlock: a one-time message on top of the game.
  const discord = (document.querySelector("[data-join-gate]") || {}).href;
  const unlockToast = () => {
    const t = document.createElement("div");
    t.className = "x-unlock";
    t.setAttribute("role", "status");
    const line = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; n.textContent = text; return n; };
    const body = document.createElement("div");
    body.append(
      line("span", "x-unlock-tag", "[+] FLAG 01 · COMMUNITY UNLOCKED"),
      line("b", "", "You found the way in. You can join the GAMKERS community now."),
      line("p", "", "Complete all the challenges to earn a special role on Discord."),
    );
    const actions = document.createElement("div");
    actions.className = "x-unlock-actions";
    if (discord) {
      const go = line("a", "x-unlock-go", "Join the community →");
      go.href = discord; go.target = "_blank"; go.rel = "noopener noreferrer";
      go.addEventListener("click", () => { gmkTrack("gate", "", "join"); try { localStorage.setItem("gmk-gate-welcomed", "1"); } catch (e) { /* ignore */ } });
      actions.append(go);
    }
    const later = line("button", "x-unlock-close", "Keep hacking");
    later.type = "button";
    later.addEventListener("click", () => t.remove());
    actions.append(later);
    body.append(actions);
    t.append(body);
    document.body.append(t);
    setTimeout(() => t.classList.add("is-in"), 30);
    setTimeout(() => t.remove(), 14000);
  };
  // Opening either game counts as the first flag for the hero's Join gate.
  const open = (name) => {
    let first = false;
    try { first = localStorage.getItem("gmk-gate") !== "1"; localStorage.setItem("gmk-gate", "1"); } catch (e) { /* storage blocked */ }
    gmkTrack("open", name);
    if (first) gmkTrack("gate", "", "unlocked");
    return load(name).then(() => { window[games[name].api].open(); if (first) unlockToast(); }).catch(() => {});
  };
  document.addEventListener("click", (event) => {
    for (const [name, game] of Object.entries(games)) {
      if (event.target.closest(`[${game.attr}]`)) { event.preventDefault(); open(name); return; }
    }
  });
  const fromHash = () => {
    for (const [name, game] of Object.entries(games)) if (window.location.hash === game.hash) open(name);
  };
  fromHash();
  window.addEventListener("hashchange", fromHash);
})();

// Hero "Join the community" is for hackers: capture at least one flag first.
// Opening a hexagon game counts, as does any flag from the Arena, Lab or recon.
// If the browser blocks storage the link simply works, so nobody is locked out.
(() => {
  const join = document.querySelector("[data-join-gate]");
  if (!join) return;
  const read = (key) => { try { return localStorage.getItem(key); } catch (e) { return "blocked"; } };
  const count = (key, field) => { try { return (JSON.parse(localStorage.getItem(key) || "{}")[field] || []).length; } catch (e) { return 0; } };
  const unlocked = () => {
    const gate = read("gmk-gate");
    if (gate === "blocked" || gate === "1") return true;
    return count("gmk-arena-v1", "solved") + count("gmk-arena-v1", "recon") + count("gmk-lab-v1", "solved") > 0;
  };
  let box = null;
  const close = () => { if (box) { box.remove(); box = null; join.focus(); } };
  const show = (granted) => {
    close();
    box = document.createElement("div");
    box.className = `x-gate${granted ? " is-granted" : ""}`;
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-labelledby", "x-gate-title");
    const panel = document.createElement("div");
    panel.className = "x-gate-panel";
    const line = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; n.textContent = text; return n; };
    panel.append(line("span", "x-gate-tag", granted ? "> access_granted" : "> access_denied"));
    const title = line("h2", "", granted ? "Welcome, hacker." : "Hackers only.");
    title.id = "x-gate-title";
    panel.append(title);
    if (granted) {
      panel.append(line("p", "", "You captured your first flag. The community is waiting for you on Discord."));
      const go = line("a", "x-btn x-btn-acc", "Join the Discord →");
      go.href = join.href; go.target = "_blank"; go.rel = "noopener noreferrer";
      go.addEventListener("click", () => { gmkTrack("gate", "", "join"); try { localStorage.setItem("gmk-gate-welcomed", "1"); } catch (e) { /* ignore */ } close(); });
      panel.append(go);
    } else {
      panel.append(line("p", "", "Capture at least one flag to get your invite. No flag, no entry."));
      panel.append(line("p", "x-gate-hint", "Hint: the hexagons are a way in. ⬡"));
      const ok = line("button", "x-btn", "Let me hunt");
      ok.type = "button";
      ok.addEventListener("click", () => {
        close();
        document.querySelectorAll(".x-hexw-1, .x-hexw-3").forEach((h) => { h.classList.remove("x-hunt"); void h.offsetWidth; h.classList.add("x-hunt"); });
        const hexes = document.querySelector(".x-hexes");
        if (hexes) hexes.scrollIntoView({ behavior: "smooth", block: "center" });
      });
      panel.append(ok);
    }
    box.append(panel);
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    box.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
    document.body.append(box);
    (panel.querySelector("a, button") || panel).focus();
  };
  join.addEventListener("click", (event) => {
    if (!unlocked()) { event.preventDefault(); gmkTrack("gate", "", "denied"); show(false); return; }
    if (read("gmk-gate-welcomed") !== "1") { event.preventDefault(); gmkTrack("gate", "", "granted"); show(true); return; }
    gmkTrack("gate", "", "join");
  });
})();
