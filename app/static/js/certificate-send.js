/* Certificate batch page: send queued emails one at a time, pausing between
   them, until none are left. Closing the page pauses sending; opening it again
   carries on. Several failures in a row stop it, so a mail server that is
   refusing messages is not hammered. Without JavaScript the button sends one. */
(function () {
  const list = setUpList();

  /* The table: Sent / Failed / Waiting views, and choosing people to resend to. */
  function setUpList() {
    const table = document.querySelector("[data-certificates]");
    if (!table) return { update() {} };
    const rows = Array.from(table.querySelectorAll("[data-certificate]"));
    const filters = Array.from(document.querySelectorAll("[data-filter]"));
    const selectAll = table.querySelector("[data-select-all]");
    const resend = document.querySelector("[data-resend-selected]");
    const retry = document.querySelector("[data-retry-failed]");
    const box = (row) => row.querySelector("[name=certificate_ids]");
    const shown = () => rows.filter((row) => !row.hidden && box(row));
    let current = "all";

    function group(row) {
      const value = row.dataset.emailStatus;
      return value === "not_configured" ? "failed" : value;
    }

    function refresh() {
      const counts = { all: rows.length, sent: 0, failed: 0, queued: 0 };
      rows.forEach((row) => {
        if (group(row) in counts) counts[group(row)] += 1;
        row.hidden = current !== "all" && group(row) !== current;
        // Never resend to someone who is ticked but out of sight.
        if (row.hidden && box(row)) box(row).checked = false;
      });
      document.querySelectorAll("[data-count]").forEach((node) => {
        node.textContent = counts[node.dataset.count];
      });
      retry.hidden = counts.failed === 0;
      filters.forEach((button) => {
        const active = button.dataset.filter === current;
        button.setAttribute("aria-pressed", String(active));
        button.classList.toggle("button-primary", active);
        button.classList.toggle("button-outline", !active);
      });
      const boxes = shown().map(box);
      const ticked = boxes.filter((input) => input.checked).length;
      selectAll.checked = ticked > 0 && ticked === boxes.length;
      selectAll.indeterminate = ticked > 0 && ticked < boxes.length;
      resend.disabled = ticked === 0;
      resend.textContent = ticked ? "Resend to selected (" + ticked + ")" : "Resend to selected";
    }

    filters.forEach((button) => {
      button.addEventListener("click", () => {
        current = button.dataset.filter;
        refresh();
      });
    });
    selectAll.addEventListener("change", () => {
      const checked = selectAll.checked;
      shown().forEach((row) => { box(row).checked = checked; });
      refresh();
    });
    table.addEventListener("change", (event) => {
      if (event.target.name === "certificate_ids") refresh();
    });
    refresh();

    return {
      update(id, value) {
        const row = rows.find((item) => item.dataset.certificate === String(id));
        if (!row) return;
        row.dataset.emailStatus = value;
        const badge = row.querySelector("[data-email-badge]");
        const text = value.replace("_", " ");
        badge.textContent = text.charAt(0).toUpperCase() + text.slice(1);
        badge.classList.toggle("badge-live", value === "sent");
        badge.classList.toggle("badge-draft", value !== "sent");
        refresh();
      },
    };
  }

  const form = document.querySelector("[data-send-queued]");
  if (!form) return;
  const status = form.querySelector("[data-send-status]");
  const button = form.querySelector("button");
  const token = form.querySelector("[name=csrf_token]");
  const delay = Number(form.dataset.delay) * 1000;
  const MAX_FAILURES_IN_A_ROW = 3;
  let running = false;

  const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  function stop(message) {
    running = false;
    button.hidden = false;
    status.textContent = message;
  }

  async function sendOne() {
    const response = await fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: { Accept: "application/json" },
      credentials: "same-origin",
    });
    const type = response.headers.get("Content-Type") || "";
    if (!response.ok || !type.includes("application/json")) throw new Error("send failed");
    const result = await response.json();
    token.value = result.csrf_token;
    return result;
  }

  async function run() {
    if (running) return;
    running = true;
    button.hidden = true;
    status.textContent = "Sending emails. Keep this page open…";
    let sent = 0;
    let failed = 0;
    let lastError = "";
    let inARow = 0;
    try {
      for (;;) {
        const result = await sendOne();
        if (result.certificate_id) list.update(result.certificate_id, result.status);
        if (result.status === "sent") sent += 1;
        if (result.status === "not_configured") {
          stop("Sending stopped: email is not set up. " + result.remaining + " still waiting.");
          button.hidden = result.remaining === 0;
          return;
        }
        if (result.status === "failed") {
          failed += 1;
          lastError = result.error;
          inARow += 1;
        } else {
          inARow = 0;
        }
        if (inARow >= MAX_FAILURES_IN_A_ROW) {
          stop("Sending stopped after " + inARow + " failures in a row. " + result.remaining +
            " still waiting. The mail server said: " + result.error);
          button.hidden = result.remaining === 0;
          return;
        }
        if (result.remaining === 0) break;
        status.textContent = "Sending emails. " + result.remaining + " left, " +
          sent + " sent, " + failed + " failed. Keep this page open…";
        await pause(delay);
      }
      stop("Finished: " + sent + " sent, " + failed + " failed." +
        (lastError ? " The mail server said: " + lastError : ""));
      button.hidden = true;
    } catch (error) {
      stop("Sending stopped. The remaining emails are still queued.");
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    run();
  });
  run();
})();
