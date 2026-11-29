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
