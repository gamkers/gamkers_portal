// GAMKERS DIY projects: scroll reveals, action-card spotlight and the three
// popups (What you need, Wire it up, Flash firmware).
(() => {
  "use strict";
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Scroll reveals
  const rv = [...document.querySelectorAll(".pj-rv")];
  if (rv.length && "IntersectionObserver" in window && !reduce) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -8% 0px" });
    rv.forEach((el) => io.observe(el));
  } else {
    rv.forEach((el) => el.classList.add("in"));
  }

  // Action-card spotlight
  document.querySelectorAll(".pj-action").forEach((card) => {
    card.addEventListener("mousemove", (e) => {
      const r = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${e.clientX - r.left}px`);
      card.style.setProperty("--my", `${e.clientY - r.top}px`);
    }, { passive: true });
  });

  // Modals
  let lastFocus = null;
  const open = (id) => {
    const modal = document.getElementById(id);
    if (!modal) return;
    lastFocus = document.activeElement;
    modal.classList.add("is-open");
    document.documentElement.style.setProperty("overflow", "hidden");
    const focusable = modal.querySelector(".pj-close, button, [href], select, input");
    if (focusable) focusable.focus({ preventScroll: true });
    if (history.replaceState) history.replaceState(null, "", "#" + id.replace(/^m-/, ""));
  };
  const close = (modal) => {
    if (!modal) return;
    modal.classList.remove("is-open");
    if (!document.querySelector(".pj-modal.is-open")) document.documentElement.style.removeProperty("overflow");
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
    if (history.replaceState) history.replaceState(null, "", window.location.pathname);
  };

  document.addEventListener("click", (e) => {
    const opener = e.target.closest("[data-modal-open]");
    if (opener) { e.preventDefault(); open(opener.getAttribute("data-modal-open")); return; }
    const closer = e.target.closest("[data-modal-close]");
    if (closer) { e.preventDefault(); close(closer.closest(".pj-modal")); return; }
    if (e.target.classList && e.target.classList.contains("pj-modal")) close(e.target);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { const m = document.querySelector(".pj-modal.is-open"); if (m) close(m); }
  });

  // Deep link: /projects/...#flash opens that popup
  const hashMap = { parts: "m-parts", wiring: "m-wiring", flash: "m-flash" };
  const target = hashMap[(window.location.hash || "").slice(1)];
  if (target) setTimeout(() => open(target), 60);
})();
