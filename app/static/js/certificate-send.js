/* Certificate batch page: keep sending queued emails until none are left.
   Each request sends for a few seconds. Closing the page pauses sending;
   opening it again carries on. Without JavaScript the button does one step. */
(function () {
  const form = document.querySelector("[data-send-queued]");
  if (!form) return;
  const status = form.querySelector("[data-send-status]");
  const button = form.querySelector("button");
  let running = false;

  async function run() {
    if (running) return;
    running = true;
    button.hidden = true;
    status.textContent = "Sending emails. Keep this page open…";
    try {
      let remaining = 1;
      while (remaining > 0) {
        const response = await fetch(form.action, {
          method: "POST",
          body: new FormData(form),
          headers: { Accept: "application/json" },
          credentials: "same-origin",
        });
        const type = response.headers.get("Content-Type") || "";
        if (!response.ok || !type.includes("application/json")) throw new Error("send failed");
        remaining = (await response.json()).remaining;
        if (remaining > 0) {
          status.textContent = "Sending emails. " + remaining + " left. Keep this page open…";
        }
      }
      window.location.reload();
    } catch (error) {
      running = false;
      button.hidden = false;
      status.textContent = "Sending stopped. The remaining emails are still queued.";
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    run();
  });
  run();
})();
