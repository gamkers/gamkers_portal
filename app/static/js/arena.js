// GAMKERS Arena: a Linux-style CTF terminal inside a retro computer.
// Client-side only. Opened from the CTF hexagon on the landing page (landing.js
// loads this file on first use). Progress lives in localStorage.
// Spoiler-light by design: flags are stored encoded, not in plain text. Anyone
// determined can still read this file; it is a puzzle, not a vault.
(() => {
  "use strict";
  if (window.GamkersArena) return;

  const STORE_KEY = "gmk-arena-v1";
  const track = (...args) => { if (window.gmkTrack) window.gmkTrack(...args); };
  const HOST = "gamkers-arena";
  const HOME = "/home/guest";
  const HINTS_TOTAL = 2;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const dec = (s) => atob(s.split("").reverse().join(""));
  const enc = (s) => { try { return btoa(s).split("").reverse().join(""); } catch (e) { return ""; } };
  const FLAGS = [
    "==Qfh52MyRzXzgGdfBDdfVWbwMGbzc3eL10R",
    "=0HdodWMz9lbxQDbw9lbx8lbzQGZxg2eL10R",
    "==QfzMXMw42XzgGdfB3Myd2eL10R",
    "=0HZzQGMjNDZfNHb042ZxM3eL10R",
    "=0HZuNTMyZ2XyVHM591cx8FbfBDZ1N3eL10R",
    "9R2MudHcfdGMs9FdwAjYfRnc0U3eL10R",
    "=0Xe0Fjb11WbwM2XzgGdfZGMfRHMwI3eL10R",
  ];
  const UART_PASS = "==QbwQnb0gGc";
  const ROOT_PASS = "=UmZpx2X081cyV2atF2Z";
  // Site-wide recon hunt: flags hidden on the real website, handed in here too.
  const RECON = [
    { flag: "9NnczA3cxg2dfNDbwMnbwM2eL10R", name: "Developer whispers", clue: "Some messages are meant only for developers.", nudge: "Open your browser's developer tools (F12) on the home page and read the Console tab." },
    { flag: "9NHdzI3YzM3X3Bjbr91c0BjYwI3eL10R", name: "Robot rules", clue: "Every website tells robots what not to read.", nudge: "Search engines check one plain-text file at the site root before crawling: /robots.txt" },
    { flag: "=03czwGN09FbsNDdfNnczQGNzg2eL10R", name: "Headers tell tales", clue: "A response says more than the page shows.", nudge: "Look at the home page's HTTP response headers: dev tools Network tab, or run curl -I against the site." },
    { flag: "=0nczIWbz02My91csNDexA3eL10R", name: "Pixels remember", clue: "Photos remember more than what they show.", nudge: "Save the lab photo from the 'Our story' section and read its metadata (exiftool, or any online EXIF viewer)." },
    { flag: "=03c5RzdsRzXzMmc1Bzcfd3MxY3eL10R", name: "Read the source", clue: "Developers leave notes where browsers don't show them.", nudge: "View the home page's source code (Ctrl+U) and read it from the top." },
    { flag: "==Qfk5WdwY2X0VnYfR3cww2eL10R", name: "Lost and found", clue: "Sometimes getting lost pays off.", nudge: "Visit a page that doesn't exist on the site, for example /admin-secret." },
    { flag: "9lHdxIXdjNzcf52dw42afxGbzc3eL10R", name: "Well known", clue: "Security teams publish their contact in a well-known place.", nudge: "There's an internet standard for security contacts at /.well-known/security.txt" },
  ];
  const LEVELS = [
    { name: "Welcome aboard", hint: "Start with `ls`, then `cat` whatever you find in your home folder." },
    { name: "Hidden in plain sight", hint: "Not every file wants to be seen. `ls` has a flag for showing the hidden ones: ls -a" },
    { name: "Needle in the logs", hint: "Logs are noisy. Let grep do the reading: grep GMK /var/log/auth.log" },
    { name: "Signals decoded", hint: "~/hardware/rf_capture.sub carries an encoded payload. Pipe it in: echo <payload> | base64 -d" },
    { name: "Ask nicely", hint: "Find out what you may run as root: sudo -l. Then use exactly that on ~/vault/vault.txt" },
    { name: "Talking to the chip", hint: "Run `strings` on ~/products/ghostchip/firmware.bin. It tells you the serial port, the speed and a password: screen <port> <baud>" },
    { name: "Root of the community", hint: "Admins leave notes: read ~/team/note_from_admin.txt, then /etc/backup.conf. ROT13 is not encryption: rot13 <text>, then su root" },
  ];

  // ── Progress ────────────────────────────────────────────────
  const load = () => {
    try { return Object.assign({ solved: [], hints: HINTS_TOTAL, hinted: [], claim: null, recon: [] }, JSON.parse(localStorage.getItem(STORE_KEY) || "{}")); }
    catch (e) { return { solved: [], hints: HINTS_TOTAL, hinted: [], claim: null, recon: [] }; }
  };
  let progress = load();
  const save = () => { try { localStorage.setItem(STORE_KEY, JSON.stringify(progress)); } catch (e) { /* private mode */ } };
  const solved = (i) => progress.solved.includes(i);
  const nextLevel = () => LEVELS.findIndex((_, i) => !solved(i));

  // ── Site data (rendered by the server as JSON) ──────────────
  const dataEl = document.getElementById("arena-data");
  let site = {};
  try { site = JSON.parse(dataEl ? dataEl.textContent : "{}"); } catch (e) { site = {}; }
  const slug = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "item";

  // Places `open` can take you: on-page sections, pages and outside links.
  const targets = {
    home: { section: "home" }, story: { section: "about" }, about: { section: "about" },
    "what-we-do": { section: "what-we-do" }, hardware: { section: "hardware" }, events: { section: "events" },
    challenges: { section: "events" }, learn: { section: "learn" }, courses: { section: "programs" },
    products: { section: "products" }, team: { section: "team" }, partners: { section: "sponsors" },
    sponsors: { section: "sponsors" }, faq: { section: "faq" }, join: { section: "join" },
  };
  (site.products || []).forEach((p) => { targets[p.slug] = { url: p.url }; });
  if (site.course) targets.bootcamp = { url: site.course, external: true };
  if (site.college) targets.college = { url: site.college, external: true };
  if (site.reward) targets.discord = { url: site.reward, external: true };
  (site.socials || []).forEach((s) => { targets[slug(s.name)] = { url: s.url, external: true }; });

  // ── File system ─────────────────────────────────────────────
  const dir = (children, opts = {}) => Object.assign({ type: "d", children }, opts);
  const file = (content, opts = {}) => Object.assign({ type: "f", content }, opts);

  const authLog = () => {
    const users = ["root", "admin", "pi", "ubuntu", "oracle", "test", "guest", "support"];
    const ips = ["203.0.113.", "198.51.100.", "192.0.2.", "45.33.32.", "185.220.101."];
    const out = [];
    let seed = 1337;
    const rnd = (n) => { seed = (seed * 9301 + 49297) % 233280; return Math.floor((seed / 233280) * n); };
    for (let i = 0; i < 240; i++) {
      const h = String(2 + Math.floor(i / 20)).padStart(2, "0"), m = String((i * 7) % 60).padStart(2, "0"), s = String((i * 13) % 60).padStart(2, "0");
      const ip = ips[rnd(ips.length)] + (rnd(250) + 2);
      const line = rnd(9) === 0
        ? `Dec  1 ${h}:${m}:${s} ${HOST} sshd[${4000 + i}]: Accepted publickey for guest from ${ip} port ${40000 + rnd(20000)} ssh2`
        : `Dec  1 ${h}:${m}:${s} ${HOST} sshd[${4000 + i}]: Failed password for invalid user ${users[rnd(users.length)]} from ${ip} port ${40000 + rnd(20000)} ssh2`;
      out.push(line);
      if (i === 173) out.push(`Dec  1 ${h}:${m}:${s} ${HOST} sshd[${4000 + i}]: debug: banner sent: ${dec(FLAGS[2])}`);
    }
    return out.join("\n");
  };

  const firmware = () => {
    const junk = "\u0000\u0001\u0003\u00a7\u00ff\u0010\u001b\u00e4\u0002\u0000\u00c8\u0011";
    const parts = ["\u007fELF", junk, "GhostChip fw v2.3.1 (esp32-s3)", junk, "wifi_init", "ble_hid_start", junk, junk,
      "uart: debug console on /dev/ttyUSB0", junk, "uart: baud=115200 8N1", junk, `dbg_pass=${dec(UART_PASS)}`, junk,
      "duckyscript_engine", junk, "ai_payload_gen", junk, "build: gamkers-hw-lab", junk];
    return parts.join("");
  };

  const eventsDir = () => {
    const children = {};
    (site.events || []).forEach((ev) => {
      const name = slug(ev.title);
      targets[name] = { url: ev.url };
      children[`${name}.txt`] = file([
        ev.title, "".padEnd(Math.min(ev.title.length, 48), "="),
        ev.when ? `When : ${ev.when}` : null, ev.venue ? `Where: ${ev.venue}` : null,
        "", `Register: open ${name}`,
      ].filter((l) => l !== null).join("\n"));
    });
    (site.challenges || []).forEach((ch) => {
      const name = slug(ch.title);
      targets[name] = { url: ch.url };
      children[`${name}.challenge`] = file(`${ch.title}\nStatus: ${ch.status}\n\nRegister or watch the leaderboard: open ${name}`);
    });
    children["README"] = file(Object.keys(children).length
      ? "Upcoming events and challenges. `cat` one, then `open <name>` to register."
      : "No upcoming events right now. Join the Discord (open discord) to hear first.");
    return dir(children);
  };

  const buildFs = () => dir({
    home: dir({
      guest: dir({
        "README.txt": file(() => [
          "Welcome to the GAMKERS Arena.",
          "",
          "This box mirrors gamkers.in. Every folder is a part of the site:",
          "browse with ls / cd / cat, jump to a page with `open <name>`.",
          "",
          "7 flags are hidden on this machine. They look like GMK{...}.",
          "Submit each one with:  submit GMK{...}",
          "Capture all 7 and you earn a special role on our Discord.",
          "",
          "You get 2 hints for the whole game (`hint`). Spend them wisely.",
          "",
          "Psst. This box isn't the only target. 7 more RECON flags are hidden",
          "on the real gamkers.in website. Type `recon` for clues.",
          "",
          `Here is one to get you started: ${dec(FLAGS[0])}`,
        ].join("\n")),
        ".secret": file(() => `You found the dotfile. Old trick, still works.\n${dec(FLAGS[1])}`),
        ".bash_history": file("ls\ncat README.txt\nsudo make me a sandwich\nexit"),
        about: dir({
          "story.txt": file("GAMKERS: India's fastest growing cybersecurity community.\n\nWe started with one idea: the best way to understand a system is\nto take it apart. So we put real tools and real hardware in\npeople's hands and let them try, break and fix things together.\n\n10,000+ students later, that is still how we learn.\n\nopen story  ->  read it on the site"),
          "mission.txt": file("Mission : make security practical for everyone.\nVision  : a generation that learned by doing."),
        }),
        events: eventsDir(),
        hardware: dir({
          "devices.txt": file("Devices we hack on:\n  Flipper Zero, HackRF One, Pwnagotchi, LilyGO T-Deck, M5Stack, ESP32, ESP8266\n\nopen hardware  ->  see the lab on the site"),
          "what_we_build.txt": file("We build our own PCBs.\nWe write our own firmware.\nWe build hardware that pentests for you.\nWe ship AI-integrated pentesting tools."),
          "rf_capture.sub": file(() => [
            "Filetype: Flipper SubGhz RAW File",
            "Version: 1",
            "Frequency: 433920000",
            "Preset: FuriHalSubGhzPresetOok650Async",
            "Protocol: RAW",
            "RAW_Data: 412 -1280 398 -1302 1260 -420 1244 -436 402 -1290 1252",
            "RAW_Data: -428 410 -1284 1248 -440 396 -1306 1240 -444 400 -1288",
            `# payload (base64): ${btoa(dec(FLAGS[3]))}`,
          ].join("\n")),
        }),
        products: dir({
          ghostchip: dir({
            "info.txt": file("GhostChip: the world's first AI-powered BadUSB.\nESP32-S3, AI DuckyScript generation, Wi-Fi + BLE, MicroSD.\n\nopen ghostchip  ->  product page"),
            "firmware.bin": file(firmware, { binary: true }),
          }),
          phantom32: dir({ "info.txt": file("Phantom32: handheld field tool.\nSub-GHz (CC1101), Wi-Fi, BLE, IR, HID, OLED, LiPo.\n\nopen phantom32  ->  product page") }),
        }),
        courses: dir({ "bootcamp.txt": file("Python programming + Ethical hacking. Two courses, one bootcamp.\n\nopen bootcamp  ->  enroll") }),
        team: dir({
          "leaders.txt": file(() => ((site.leaders || []).map((l) => `${l.name.padEnd(22)} ${l.role}`).join("\n") || "The team lives on the site.") + "\n\nopen team  ->  meet everyone"),
          "note_from_admin.txt": file("Note to self: stop forgetting the root password.\nI put it in /etc/backup.conf. Scrambled it with ROT13, so it is safe.\n...it is safe, right?"),
        }),
        join: dir({
          "socials.txt": file(() => ((site.socials || []).map((s) => `${s.name.padEnd(10)} ${s.handle.padEnd(18)} open ${slug(s.name)}`).join("\n")) + "\n\nInvite us to your college: open college"),
        }),
        vault: dir({ "vault.txt": file(() => `VAULT // eyes only\n${dec(FLAGS[4])}`, { root: true }) }),
      }),
    }),
    etc: dir({
      motd: file("Authorized hackers only. Everyone else: also welcome. Be kind, hack ethically."),
      passwd: file("root:x:0:0:root:/root:/bin/bash\nguest:x:1000:1000:Arena Guest:/home/guest:/bin/bash\nghost:x:1001:1001:GhostChip service:/nonexistent:/usr/sbin/nologin"),
      shadow: file("root:$6$gmk$you.really.thought.this.would.work:19700:0:99999:7:::", { root: true }),
      "backup.conf": file(() => `# nightly backup\ntarget=/mnt/nas\nretention=7\nroot_pass=${rot13(dec(ROOT_PASS))}`),
      sudoers: file("guest ALL=(root) NOPASSWD: /usr/bin/vault-reader", { root: true }),
    }),
    var: dir({ log: dir({ "auth.log": file(authLog) }) }),
    dev: dir({ ttyUSB0: file("", { device: true }), null: file("") }),
    root: dir({
      "flag.txt": file(() => dec(FLAGS[6])),
      "README": file("If you are reading this, you are root. Respect."),
    }, { root: true }),
    usr: dir({ bin: dir({ "vault-reader": file("", { binary: true }) }) }),
  });

  let fs = buildFs();

  // ── Shell state ─────────────────────────────────────────────
  let cwd = HOME;
  let isRoot = false;
  let mode = null; // null | { kind: "su" } | { kind: "uart" }
  const history = [];
  let histPos = 0;

  const rot13 = (s) => s.replace(/[a-z]/gi, (c) => {
    const base = c <= "Z" ? 65 : 97;
    return String.fromCharCode(((c.charCodeAt(0) - base + 13) % 26) + base);
  });

  const norm = (path) => {
    if (!path || path === "~") return isRoot && path === "~" ? "/root" : HOME;
    let p = path.startsWith("~") ? (isRoot ? "/root" : HOME) + path.slice(1) : path;
    if (!p.startsWith("/")) p = `${cwd}/${p}`;
    const parts = [];
    p.split("/").forEach((seg) => {
      if (!seg || seg === ".") return;
      if (seg === "..") parts.pop(); else parts.push(seg);
    });
    return `/${parts.join("/")}`;
  };
  const node = (abs) => {
    let cur = fs;
    for (const seg of abs.split("/").filter(Boolean)) {
      if (cur.type !== "d" || !cur.children[seg]) return null;
      cur = cur.children[seg];
    }
    return cur;
  };
  const pretty = (abs) => {
    const home = isRoot ? "/root" : HOME;
    return abs === home ? "~" : abs.startsWith(`${home}/`) ? `~${abs.slice(home.length)}` : abs;
  };
  const read = (n) => (typeof n.content === "function" ? n.content() : n.content);
  const denied = (n) => n.root && !isRoot;

  // ── Screen ──────────────────────────────────────────────────
  let root, term, out, inputEl, ps1El, led, lastFocus, booted = false, busy = false;
  const keyEls = new Map();

  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const scroll = () => { term.scrollTop = term.scrollHeight; };
  const print = (text = "", cls = "") => {
    String(text).split("\n").forEach((line) => out.appendChild(el("div", `arena-line ${cls}`.trim(), line)));
    scroll();
  };
  const printNodes = (...nodes) => {
    const line = el("div", "arena-line");
    nodes.forEach((n) => line.appendChild(typeof n === "string" ? document.createTextNode(n) : n));
    out.appendChild(line);
    scroll();
  };
  const link = (text, href) => {
    const a = el("a", "", text);
    a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer";
    return a;
  };
  const wait = (ms) => new Promise((r) => setTimeout(r, reduceMotion ? 0 : ms));
  const slowPrint = async (lines, ms = 60, cls = "") => { for (const l of lines) { print(l, cls); await wait(ms); } };

  const setPrompt = () => {
    ps1El.textContent = "";
    if (mode) { ps1El.textContent = "Password:"; return; }
    const user = el("span", isRoot ? "root" : "", isRoot ? "root" : "guest");
    ps1El.append(user, document.createTextNode(`@${HOST}:${pretty(cwd)}${isRoot ? "#" : "$"}`));
  };
  const setBusy = (b) => {
    busy = b;
    inputEl.disabled = b;
    led.classList.toggle("on", b);
    if (!b) { inputEl.focus({ preventScroll: true }); scroll(); }
  };

  // ── Commands ────────────────────────────────────────────────
  const HELP = [
    ["Explore", "ls [-a] [-l] [dir]   cd <dir>   pwd   cat <file>   file <file>   tree"],
    ["Navigate", "open <name>          jump to a page or section (try: open events)"],
    ["Tools", "grep [-i] <text> [file]   base64 [-d]   rot13   strings <file>   head [-n N]   echo"],
    ["System", "whoami   id   uname -a   sudo   su   screen   neofetch   history   clear   exit"],
    ["CTF", "submit GMK{...}   score   hint   claim   reset"],
    ["Recon", "recon   recon <n>   (7 flags hidden on the real website)"],
    ["Games", "snake   (arrows or WASD, q quits)"],
  ];
  const MAN = {
    ls: "ls [-a] [-l] [dir]: list files. -a shows hidden ones.",
    cd: "cd <dir>: change folder. `cd ..` goes up, `cd ~` goes home.",
    cat: "cat <file>: print a file. Works with pipes: cat file | grep x",
    grep: "grep [-i] <pattern> [file]: print matching lines. Reads stdin when piped.",
    base64: "base64 [-d] [file]: encode, or decode with -d. Reads stdin when piped.",
    rot13: "rot13 <text>: rotate letters by 13. Reads stdin when piped.",
    strings: "strings <file>: print the readable text inside a binary.",
    sudo: "sudo -l: list what you may run as root. sudo <cmd>: run it.",
    su: "su [user]: switch user. Asks for the password.",
    screen: "screen <device> <baud>: open a serial console. Wrong speed = garbage.",
    open: "open <name>: close the terminal and go there. Names: sections, products, events, socials.",
    submit: "submit GMK{...}: hand in a flag.",
    hint: `hint: spend one of your ${HINTS_TOTAL} hints on the current level.`,
  };

  const lsCmd = (args) => {
    const flags = args.filter((a) => a.startsWith("-")).join("");
    const all = flags.includes("a"), long = flags.includes("l");
    const target = norm(args.find((a) => !a.startsWith("-")) || ".");
    const n = node(target);
    if (!n) return print(`ls: cannot access '${args.find((a) => !a.startsWith("-"))}': No such file or directory`, "err");
    if (denied(n)) return print(`ls: cannot open directory '${pretty(target)}': Permission denied`, "err");
    if (n.type === "f") return print(target.split("/").pop());
    let names = Object.keys(n.children).sort();
    if (!all) names = names.filter((x) => !x.startsWith("."));
    else names = [".", "..", ...names];
    if (!names.length) return;
    if (long) {
      names.forEach((name) => {
        const c = name === "." || name === ".." ? n : n.children[name];
        const isDir = c.type === "d";
        const perms = isDir ? (c.root ? "drwx------" : "drwxr-xr-x") : c.root ? "-r--------" : c.binary ? "-rwxr-xr-x" : "-rw-r--r--";
        const owner = c.root ? "root " : "guest";
        const size = isDir ? 4096 : String(read(c) || "").length;
        const line = el("div", "arena-line");
        line.append(document.createTextNode(`${perms} 1 ${owner} ${owner} ${String(size).padStart(5)} Dec  1 13:37 `), el("span", isDir ? "arena-dirname" : "", name));
        out.appendChild(line);
      });
      return scroll();
    }
    const line = el("div", "arena-line");
    names.forEach((name, i) => {
      const c = name === "." || name === ".." ? n : n.children[name];
      line.append(el("span", c.type === "d" ? "arena-dirname" : "", name), document.createTextNode(i < names.length - 1 ? "   " : ""));
    });
    out.appendChild(line);
    scroll();
  };

  const tree = (n, prefix, lines) => {
    const names = Object.keys(n.children).filter((x) => !x.startsWith(".")).sort();
    names.forEach((name, i) => {
      const c = n.children[name], last = i === names.length - 1;
      lines.push(`${prefix}${last ? "└── " : "├── "}${name}${c.type === "d" ? "/" : ""}`);
      if (c.type === "d" && !denied(c)) tree(c, prefix + (last ? "    " : "│   "), lines);
    });
    return lines;
  };

  const readFile = (arg, cmd) => {
    const abs = norm(arg);
    const n = node(abs);
    if (!n) { print(`${cmd}: ${arg}: No such file or directory`, "err"); return null; }
    if (n.type === "d") { print(`${cmd}: ${arg}: Is a directory`, "err"); return null; }
    if (denied(n)) { print(`${cmd}: ${arg}: Permission denied`, "err"); return null; }
    if (n.device) { print(`${cmd}: ${arg}: device busy. Talk to it with: screen ${abs} <baud>`, "warn"); return null; }
    return read(n);
  };

  const capture = (flag) => {
    const code = enc(flag.trim());
    const r = RECON.findIndex((x) => x.flag === code);
    if (r !== -1) return captureRecon(r);
    const i = FLAGS.indexOf(code);
    if (i === -1) {
      print(/^GMK\{.+\}$/.test(flag.trim()) ? "[-] Nope. That flag is not on this box." : "[-] Flags look like GMK{...}", "err");
      return;
    }
    if (solved(i)) return print(`[=] Already captured: level ${i} · ${LEVELS[i].name}`, "warn");
    progress.solved.push(i);
    save();
    track("flag", "arena", i);
    if (progress.solved.length === FLAGS.length) track("complete", "arena");
    print(`[+] Flag captured! Level ${i} · ${LEVELS[i].name}  (${progress.solved.length}/${FLAGS.length})`, "hi");
    if (progress.solved.length === FLAGS.length) reward();
    else print(`    Next up: level ${nextLevel()} · ${LEVELS[nextLevel()].name}`, "dim");
  };

  const captureRecon = (r) => {
    const found = progress.recon || (progress.recon = []);
    if (found.includes(r)) return print(`[=] Already captured: recon ${r + 1} · ${RECON[r].name}`, "warn");
    found.push(r);
    save();
    track("flag", "recon", r);
    if (found.length === RECON.length) track("complete", "recon");
    print(`[+] RECON flag captured! ${RECON[r].name}  (${found.length}/${RECON.length} recon)`, "hi");
    if (found.length === RECON.length) {
      print("");
      print("  ★ RECON SPECIALIST ★ You found every flag hidden on the real website:", "warn");
      print("  console, robots.txt, headers, image metadata, source, 404 and security.txt.", "warn");
      print("  That's how real recon works. Mention it with your claim code on Discord.", "warn");
      print("");
    } else print("    Type `recon` to see what's left.", "dim");
    return null;
  };

  const reconList = (arg) => {
    const found = progress.recon || [];
    if (arg) {
      const n = parseInt(arg, 10);
      if (!(n >= 1 && n <= RECON.length)) return print(`usage: recon <1-${RECON.length}>`, "warn");
      const t = RECON[n - 1];
      print(`recon ${n} · ${t.name}${found.includes(n - 1) ? "  (captured)" : ""}`, "hi");
      print(`  ${t.nudge}`, "warn");
      return null;
    }
    print(`RECON // the real gamkers.in website · ${found.length}/${RECON.length} found`, "hi");
    print("These flags are NOT on this box. Go look at the actual site, then `submit` them here.", "dim");
    print("");
    RECON.forEach((t, i) => print(`  [${found.includes(i) ? "x" : " "}] ${i + 1}. ${t.clue}`, found.includes(i) ? "" : "dim"));
    print("");
    print("Stuck? `recon <n>` gives a stronger nudge for target n. Recon nudges are free.", "dim");
    print("Rules: all 7 are in public, read-only places. No scanning, no brute force,", "warn");
    print("no attacking the login or forms. Those are out of scope and rate-limited.", "warn");
    return null;
  };

  const reward = async () => {
    if (!progress.claim) {
      const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
      let code = "";
      const rnd = new Uint32Array(6);
      (window.crypto || window.msCrypto).getRandomValues(rnd);
      rnd.forEach((n) => { code += chars[n % chars.length]; });
      progress.claim = { code: `GMK-ROOT-${code}`, at: new Date().toISOString() };
      save();
    }
    setBusy(true);
    await wait(300);
    await slowPrint([
      "",
      "        ___________",
      "       '._==_==_=_.'",
      "       .-\\:      /-.",
      "      | (|:.     |) |",
      "       '-|:.     |-'",
      "         \\::.    /",
      "          '::. .'",
      "            ) (",
      "          _.' '._",
      "         `\"\"\"\"\"\"\"`",
      "",
      "  ROOT OF THE COMMUNITY",
      "  All 7 flags captured. You hacked the GAMKERS Arena.",
      "",
    ], 45, "hi");
    claim();
    setBusy(false);
  };

  const claim = () => {
    if (progress.solved.length < FLAGS.length) {
      print(`claim: capture all ${FLAGS.length} flags first (${progress.solved.length}/${FLAGS.length}).`, "warn");
      return;
    }
    print(`  Your claim code : ${progress.claim.code}`, "hi");
    print(`  Solved on       : ${new Date(progress.claim.at).toLocaleString()}`, "dim");
    print("");
    print("  How to get your special Discord role:");
    printNodes("  1. Join the server: ", link(site.reward || "discord", site.reward || "#"));
    print("  2. Post a screenshot of this screen with your claim code.");
    print("  3. A moderator gives you the Arena role. Welcome to the crew.");
    print("");
    let labDone = false;
    try { labDone = (JSON.parse(localStorage.getItem("gmk-lab-v1") || "{}").solved || []).length >= 6; } catch (e) { labDone = false; }
    if (labDone) print("  ★ FULL-STACK HACKER ★ You also cleared the Hardware Lab. Post both claim codes for the shout-out.", "warn");
    else print("  Bonus: clear the Hardware Lab too (the LAB hexagon) to become a Full-stack hacker.", "dim");
    const reconFound = (progress.recon || []).length;
    if (reconFound === RECON.length) print("  ★ RECON SPECIALIST ★ All 7 website flags found too.", "warn");
    else print(`  Recon: ${reconFound}/${RECON.length} website flags found. Type \`recon\` to hunt the rest.`, "dim");
    print("");
  };

  const hint = () => {
    const lvl = nextLevel();
    if (lvl === -1) return print("You solved everything. No hints needed, legend.", "hi");
    if (progress.hinted.includes(lvl)) return print(`hint (level ${lvl}, already unlocked): ${LEVELS[lvl].hint}`, "warn");
    if (progress.hints <= 0) return print("No hints left. Real hackers read the manual: try `help` and `man <command>`.", "err");
    progress.hints -= 1;
    progress.hinted.push(lvl);
    track("hint", "arena");
    save();
    print(`hint (level ${lvl} · ${LEVELS[lvl].name}): ${LEVELS[lvl].hint}`, "warn");
    print(`${progress.hints} hint${progress.hints === 1 ? "" : "s"} left.`, "dim");
  };

  const score = () => {
    print(`Flags ${progress.solved.length}/${FLAGS.length} · hints left ${progress.hints}/${HINTS_TOTAL}`, "hi");
    LEVELS.forEach((l, i) => print(`  [${solved(i) ? "x" : " "}] level ${i}  ${l.name}`, solved(i) ? "" : "dim"));
    print(`Recon ${(progress.recon || []).length}/${RECON.length} · flags hidden on the real website (type \`recon\`)`, "hi");
  };

  const neofetch = () => {
    const art = [
      "      .-==-.  .-.",
      "    .'  .-. './ /",
      "   /  .'   '.  /",
      "  |  |  GMK  | |",
      "   \\  '.   .' \\",
      "    '.  '-'  .'\\",
      "      '-.__.-'  '",
    ];
    const info = [
      `guest@${HOST}`, "-----------------",
      "OS: GamkersOS 13.37 (hands-on)", "Host: GAMKERS PC-1337",
      "Kernel: 6.6.6-hardware-lab", "Shell: bash (arena edition)",
      "Community: India's fastest growing",
      "Students: 10,000+", "Instagram: 200K+  YouTube: 10K+",
      `Flags: ${progress.solved.length}/${FLAGS.length}`,
    ];
    for (let i = 0; i < Math.max(art.length, info.length); i++) print(`${(art[i] || "").padEnd(22)}${info[i] || ""}`, i < 2 ? "hi" : "");
  };

  const goTo = (name) => {
    const key = slug(name || "");
    const t = targets[key] || targets[(name || "").toLowerCase()];
    if (!name) return print("usage: open <name>. Try: open events, open ghostchip, open discord", "warn");
    if (!t) return print(`open: no such place '${name}'. Try: ${Object.keys(targets).slice(0, 10).join(", ")} ...`, "err");
    if (t.external) { window.open(t.url, "_blank", "noopener"); return print(`Opened ${t.url} in a new tab.`, "dim"); }
    print(`Connecting to ${t.section ? `#${t.section}` : t.url} ...`, "dim");
    setTimeout(() => {
      close();
      if (t.section) {
        const target = document.getElementById(t.section);
        if (target) target.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth" });
      } else window.location.href = t.url;
    }, reduceMotion ? 0 : 450);
  };

  const meltdown = async () => {
    setBusy(true);
    const victims = ["/bin", "/boot", "/etc", "/home/guest/vault", "/usr/lib", "/var/www/gamkers.in", "/dev/flipper0", "/home/guest/.secret"];
    for (const v of victims) { print(`rm: removing '${v}' ...`, "err"); await wait(120); }
    await wait(300);
    print("Kernel panic - not syncing: VFS: Unable to mount root fs", "err");
    await wait(700);
    print("");
    print("...just kidding. This box is read-only and so is your karma.", "hi");
    print("Ethical hackers don't nuke things. Try `help`.", "dim");
    setBusy(false);
  };

  const matrix = async () => {
    if (reduceMotion) return print("Wake up, Neo... (animations are off on this device)", "hi");
    setBusy(true);
    const glyphs = "01アカサタナハマヤラワGMK#$%&";
    for (let r = 0; r < 18; r++) {
      let s = "";
      for (let c = 0; c < 64; c++) s += Math.random() < 0.55 ? glyphs[Math.floor(Math.random() * glyphs.length)] : " ";
      print(s, r % 3 ? "dim" : "");
      await wait(55);
    }
    print("Wake up, Neo... the flags are in the filesystem.", "hi");
    setBusy(false);
  };

  const uartSession = async (baud) => {
    if (baud !== "115200") {
      setBusy(true);
      for (let i = 0; i < 4; i++) {
        let s = "";
        for (let c = 0; c < 48; c++) s += String.fromCharCode(33 + Math.floor(Math.random() * 90));
        print(s, "dim"); await wait(80);
      }
      print(`[screen is terminating] garbage at ${baud || "?"} baud. Wrong speed?`, "err");
      return setBusy(false);
    }
    setBusy(true);
    await slowPrint([
      "[screen] /dev/ttyUSB0 @ 115200 8N1",
      "ESP-ROM:esp32s3-20210327",
      "rst:0x1 (POWERON),boot:0x8 (SPI_FAST_FLASH_BOOT)",
      "load:0x3fce3810,len:0x178c",
      "entry 0x403c9908",
      "I (312) ghostchip: firmware v2.3.1",
      "I (318) ghostchip: AI payload engine ready",
      "W (322) ghostchip: DEBUG CONSOLE ENABLED (remove before shipping!)",
      "",
      "ghostchip login: guest",
    ], 90, "dim");
    mode = { kind: "uart" };
    setPrompt();
    inputEl.classList.add("is-secret");
    setBusy(false);
  };

  const run = (cmd, args, stdin) => {
    switch (cmd) {
      case "": return null;
      case "help": HELP.forEach(([k, v]) => print(`${k.padEnd(9)} ${v}`, k === "CTF" ? "hi" : "")); print("Esc or `exit` closes the terminal.", "dim"); return null;
      case "man": print(MAN[args[0]] || (args[0] ? `No manual entry for ${args[0]}` : "What manual page do you want?"), MAN[args[0]] ? "" : "err"); return null;
      case "ls": case "dir": lsCmd(args); return null;
      case "tree": print(pretty(norm(args[0] || "."))); { const n = node(norm(args[0] || ".")); if (n && n.type === "d" && !denied(n)) print(tree(n, "", []).join("\n")); } return null;
      case "cd": {
        const abs = norm(args[0] || "~");
        const n = node(abs);
        if (!n) return print(`cd: ${args[0]}: No such file or directory`, "err");
        if (n.type !== "d") return print(`cd: ${args[0]}: Not a directory`, "err");
        if (denied(n)) return print(`cd: ${args[0]}: Permission denied`, "err");
        cwd = abs; setPrompt(); return null;
      }
      case "pwd": print(cwd); return null;
      case "cat": {
        if (!args.length) return stdin;
        const parts = args.map((a) => readFile(a, "cat")).filter((x) => x !== null);
        const text = parts.join("\n");
        if (parts.length && args.some((a) => (node(norm(a)) || {}).binary)) return text.replace(/[^\x20-\x7e\n]/g, "\u2591");
        return parts.length ? text : null;
      }
      case "head": {
        let n = 10, files = args;
        if (args[0] === "-n") { n = parseInt(args[1], 10) || 10; files = args.slice(2); }
        const text = files.length ? readFile(files[0], "head") : stdin;
        return text === null || text === undefined ? null : text.split("\n").slice(0, n).join("\n");
      }
      case "echo": return args.join(" ");
      case "grep": {
        const ci = args[0] === "-i";
        const rest = ci ? args.slice(1) : args;
        if (!rest.length) return print("usage: grep [-i] <pattern> [file]", "warn");
        const text = rest[1] ? readFile(rest[1], "grep") : stdin;
        if (text === null || text === undefined) return rest[1] ? null : print("grep: nothing to search. Give a file or pipe something in.", "warn");
        const pat = ci ? rest[0].toLowerCase() : rest[0];
        const hits = text.split("\n").filter((l) => (ci ? l.toLowerCase() : l).includes(pat));
        return hits.length ? hits.join("\n") : null;
      }
      case "base64": {
        const decode = args.includes("-d") || args.includes("--decode");
        const f = args.find((a) => !a.startsWith("-"));
        const text = f ? readFile(f, "base64") : stdin;
        if (text === null || text === undefined) return f ? null : print("base64: nothing to read. Try: echo <text> | base64 -d", "warn");
        try { return decode ? atob(text.trim().replace(/^.*:\s*/, "")) : btoa(text); }
        catch (e) { print("base64: invalid input", "err"); return null; }
      }
      case "rot13": { const text = args.length ? args.join(" ") : stdin; return text ? rot13(text) : print("usage: rot13 <text>  or  ... | rot13", "warn"); }
      case "strings": {
        if (!args[0] && !stdin) return print("usage: strings <file>", "warn");
        const text = args[0] ? readFile(args[0], "strings") : stdin;
        return text === null || text === undefined ? null : (text.match(/[\x20-\x7e]{4,}/g) || []).join("\n");
      }
      case "file": {
        if (!args[0]) return print("usage: file <file>", "warn");
        const n = node(norm(args[0]));
        if (!n) return print(`${args[0]}: cannot open`, "err");
        print(`${args[0]}: ${n.type === "d" ? "directory" : n.device ? "character special (USB serial, CP2102)" : n.binary ? "ELF 32-bit LSB executable, Xtensa, stripped" : "ASCII text"}`);
        return null;
      }
      case "whoami": print(isRoot ? "root" : "guest"); return null;
      case "id": print(isRoot ? "uid=0(root) gid=0(root) groups=0(root)" : "uid=1000(guest) gid=1000(guest) groups=1000(guest),20(dialout),1337(hackers)"); return null;
      case "hostname": print(HOST); return null;
      case "uname": print(args.includes("-a") ? `Linux ${HOST} 6.6.6-hardware-lab #1337 SMP PREEMPT gamkers x86_64 GNU/Linux` : "Linux"); return null;
      case "date": print(new Date().toString()); return null;
      case "neofetch": neofetch(); return null;
      case "snake": case "games": case "game": snakeStart(); return null;
      case "history": history.forEach((h, i) => print(`${String(i + 1).padStart(4)}  ${h}`)); return null;
      case "clear": out.textContent = ""; return null;
      case "open": case "xdg-open": goTo(args.join(" ")); return null;
      case "submit": capture(args.join(" ")); return null;
      case "hint": hint(); return null;
      case "score": case "progress": score(); return null;
      case "recon": reconList(args[0]); return null;
      case "claim": claim(); return null;
      case "reset":
        if (args[0] !== "--yes") return print("This wipes your flags and hints on this device. Run `reset --yes` to confirm.", "warn");
        progress = { solved: [], hints: HINTS_TOTAL, hinted: [], claim: null, recon: [] }; save(); isRoot = false; cwd = HOME; fs = buildFs(); setPrompt();
        print("Progress reset. Fresh box, fresh start.", "hi"); return null;
      case "vault-reader":
        print("vault-reader: must be run as root (permission denied)", "err"); return null;
      case "sudo": {
        if (args[0] === "-l") {
          print(`Matching Defaults entries for guest on ${HOST}:\n    env_reset, insults\n\nUser guest may run the following commands on ${HOST}:\n    (root) NOPASSWD: /usr/bin/vault-reader`);
          return null;
        }
        if (args[0] === "rm" && args.includes("-rf") && args.includes("/")) { meltdown(); return null; }
        if (args[0] === "vault-reader") {
          if (!args[1]) return print("usage: vault-reader <file>", "warn");
          const abs = norm(args[1]);
          const n = node(abs);
          if (!n || n.type !== "f") return print(`vault-reader: ${args[1]}: No such file`, "err");
          if (!abs.startsWith(`${HOME}/vault/`)) return print("vault-reader: only reads files inside ~/vault", "err");
          print(read(n));
          return null;
        }
        if (!args.length) return print("usage: sudo -l | sudo <command>", "warn");
        if (isRoot) return run(args[0], args.slice(1), stdin);
        print("guest is not allowed to run that as root. This incident will be reported. (try sudo -l)", "err");
        return null;
      }
      case "su": {
        if (isRoot) return print("Already root.", "dim");
        if (args[0] && args[0] !== "root" && args[0] !== "-") return print(`su: user ${args[0]} does not exist or has no shell`, "err");
        mode = { kind: "su" }; return null;
      }
      case "screen": case "minicom": case "picocom": {
        if (!args[0]) return print("usage: screen <device> <baud>", "warn");
        if (norm(args[0]) !== "/dev/ttyUSB0") return print(`screen: cannot open ${args[0]}: no such device`, "err");
        uartSession(args[1]);
        return null;
      }
      case "rm": print(args.includes("-rf") && args.includes("/") ? "rm: try sudo for maximum drama" : "rm: this box is read-only. Nothing to delete here.", "err"); return null;
      case "chmod": case "chown": print(`${cmd}: Operation not permitted (nice try)`, "err"); return null;
      case "nmap": print(`Starting Nmap 7.94 ( https://nmap.org )\nNmap scan report for ${args[0] || "gamkers.in"}\nPORT     STATE SERVICE\n22/tcp   open  ssh\n80/tcp   open  http\n443/tcp  open  https\n1337/tcp open  arena   <- you are here\n\nScan only what you own or are allowed to test.`); return null;
      case "hack": print(`Hacking ${args.join(" ") || "the mainframe"} ...`, "dim"); print("Access denied. Real hacking starts with `ls`. Go find the flags.", "warn"); return null;
      case "cowsay": { const msg = args.join(" ") || "Moo. Hack ethically."; print(` ${"_".repeat(msg.length + 2)}\n< ${msg} >\n ${"-".repeat(msg.length + 2)}\n        \\   ^__^\n         \\  (oo)\\_______\n            (__)\\       )\\/\\\n                ||----w |\n                ||     ||`); return null; }
      case "matrix": case "cmatrix": matrix(); return null;
      case "sl": print("      ====        ________\n  _D _|  |_______/        \\__I_I_____\n   |(_)---  |   H\\________/ |   |\n   /     |  |   H  |  |     |   |\n  |      |  |   H  |__-----------|\n  | ________|___H__/__|_____/[][]~\\\n  |/ |   |-----------I_____I [][] []\n__/ =| o |=-~~\\  /~~\\  /~~\\  /~~\\ ____Y\n   |/-=|___|=    ||    ||    ||    |_____/~\\__\n    \\_/      \\O=====O=====O=====O_/      \\_/\nYou meant `ls`."); return null;
      case "exit": case "logout":
        if (isRoot) { isRoot = false; cwd = HOME; setPrompt(); print("logout", "dim"); return null; }
        close(); return null;
      case "vim": case "vi": case "nano": case "emacs": print(`${cmd}: read-only box. (and yes, we know how to exit vim)`, "dim"); return null;
      case "ping": print(`PING ${args[0] || "gamkers.in"}: 64 bytes, time=13.37 ms\n--- community is up ---`); return null;
      case "ssh": print("ssh: you are already in. Look around.", "dim"); return null;
      default:
        print(`bash: ${cmd}: command not found. Try \`help\`.`, "err");
        return null;
    }
  };

  // Split "a 'b c' | d" into pipeline stages of argv arrays.
  const parse = (line) => {
    const stages = [[]];
    let cur = "", quote = null, has = false;
    const push = () => { if (has) stages[stages.length - 1].push(cur); cur = ""; has = false; };
    for (const ch of line) {
      if (quote) { if (ch === quote) quote = null; else cur += ch; continue; }
      if (ch === "'" || ch === '"') { quote = ch; has = true; continue; }
      if (ch === "|") { push(); stages.push([]); continue; }
      if (/\s/.test(ch)) { push(); continue; }
      cur += ch; has = true;
    }
    push();
    return stages.filter((s) => s.length);
  };

  const execute = (line) => {
    blinkHdd();
    const stages = parse(line);
    let data;
    for (let i = 0; i < stages.length; i++) {
      const [cmd, ...args] = stages[i];
      data = run(cmd, args, data);
      if (data === undefined) data = null;
    }
    if (typeof data === "string" && data.length) print(data);
  };

  const submitSecret = (value) => {
    const kind = mode.kind;
    mode = null;
    print("Password:", "dim");
    if (kind === "su") {
      if (enc(value) === ROOT_PASS) {
        isRoot = true; cwd = "/root";
        print("Welcome, root. There is a flag in your home folder.", "hi");
      } else print("su: Authentication failure", "err");
    } else if (enc(value) === UART_PASS) {
      print(`ghostchip# cat /flash/owned.txt\n${dec(FLAGS[5])}\n[screen is terminating]`, "hi");
    } else print("Login incorrect\n[screen is terminating]", "err");
    setPrompt();
  };

  const onEnter = () => {
    const value = inputEl.value;
    inputEl.value = "";
    if (mode) { inputEl.classList.remove("is-secret"); submitSecret(value); return; }
    const echo = el("div", "arena-line");
    echo.append(ps1El.cloneNode(true), document.createTextNode(" "), el("span", "cmd", value));
    out.appendChild(echo);
    if (value.trim()) { history.push(value); }
    histPos = history.length;
    execute(value);
    setPrompt();
    inputEl.classList.toggle("is-secret", !!mode);
    scroll();
  };

  const complete = () => {
    const value = inputEl.value;
    const words = value.split(/\s+/);
    const last = words[words.length - 1];
    let options;
    if (words.length === 1) {
      options = ["help", "ls", "cd", "pwd", "cat", "open", "grep", "base64", "rot13", "strings", "sudo", "su", "screen", "submit", "hint", "score", "claim", "neofetch", "clear", "exit", "history", "file", "tree", "whoami", "head", "echo", "snake", "recon"].filter((c) => c.startsWith(last));
    } else if (words[0] === "open") {
      options = Object.keys(targets).filter((t) => t.startsWith(last));
    } else {
      const slash = last.lastIndexOf("/");
      const base = slash >= 0 ? last.slice(0, slash + 1) : "";
      const n = node(norm(base || "."));
      if (!n || n.type !== "d") return;
      const frag = last.slice(slash + 1);
      options = Object.keys(n.children).filter((k) => k.startsWith(frag) && (frag.startsWith(".") || !k.startsWith(".")))
        .map((k) => base + k + (n.children[k].type === "d" ? "/" : ""));
    }
    if (options.length === 1) {
      words[words.length - 1] = options[0];
      inputEl.value = words.join(" ") + (options[0].endsWith("/") ? "" : " ");
    } else if (options.length > 1) {
      print(options.join("   "), "dim");
    }
  };

  // ── Snake: a small game inside the terminal ─────────────────
  let game = null;
  const DIRS = { arrowup: [0, -1], w: [0, -1], arrowdown: [0, 1], s: [0, 1], arrowleft: [-1, 0], a: [-1, 0], arrowright: [1, 0], d: [1, 0] };

  const snakeStart = () => {
    const W = root.classList.contains("is-narrow") ? 26 : 40, H = 14;
    const board = el("div", "arena-game");
    board.setAttribute("aria-hidden", "true");
    print("SNAKE // eat the * flags · arrows or WASD to steer · q to quit", "hi");
    out.appendChild(board);
    const status = el("div", "arena-line dim");
    out.appendChild(status);
    const mid = Math.floor(H / 2);
    game = { W, H, board, status, body: [[6, mid], [5, mid], [4, mid]], dir: [1, 0], next: [1, 0], score: 0, food: null, timer: null };
    const placeFood = () => {
      let spot;
      do { spot = [1 + Math.floor(Math.random() * (W - 2)), 1 + Math.floor(Math.random() * (H - 2))]; }
      while (game.body.some(([x, y]) => x === spot[0] && y === spot[1]));
      game.food = spot;
    };
    placeFood();
    const draw = () => {
      board.textContent = "";
      for (let y = 0; y < H; y++) {
        const row = el("div");
        let run = "";
        const flush = () => { if (run) { row.appendChild(document.createTextNode(run)); run = ""; } };
        for (let x = 0; x < W; x++) {
          if (y === 0 || y === H - 1 || x === 0 || x === W - 1) { run += "#"; continue; }
          if (game.food[0] === x && game.food[1] === y) { flush(); row.appendChild(el("span", "food", "*")); continue; }
          const i = game.body.findIndex(([bx, by]) => bx === x && by === y);
          if (i === 0) { flush(); row.appendChild(el("span", "head", "@")); continue; }
          run += i > 0 ? "o" : " ";
        }
        flush();
        board.appendChild(row);
      }
      status.textContent = `score ${game.score}   best ${progress.snakeBest || 0}`;
      scroll();
    };
    const tick = () => {
      game.dir = game.next;
      const head = [game.body[0][0] + game.dir[0], game.body[0][1] + game.dir[1]];
      const hitWall = head[0] <= 0 || head[1] <= 0 || head[0] >= W - 1 || head[1] >= H - 1;
      const hitSelf = game.body.some(([x, y]) => x === head[0] && y === head[1]);
      if (hitWall || hitSelf) return snakeEnd(hitWall ? "You hit the firewall." : "You bit your own tail.");
      game.body.unshift(head);
      if (head[0] === game.food[0] && head[1] === game.food[1]) {
        game.score += 1;
        blinkHdd();
        placeFood();
        clearInterval(game.timer);
        game.timer = setInterval(tick, Math.max(60, 140 - game.score * 5));
      } else game.body.pop();
      draw();
    };
    draw();
    inputEl.disabled = true;
    setChips(["←", "↑", "↓", "→", "quit"]);
    game.timer = setInterval(tick, 140);
  };

  function snakeEnd(reason) {
    if (!game) return;
    clearInterval(game.timer);
    const { score } = game;
    game = null;
    const best = Math.max(score, progress.snakeBest || 0);
    const record = score > (progress.snakeBest || 0) && score > 0;
    progress.snakeBest = best;
    save();
    print(`GAME OVER. ${reason || ""} Score ${score}${record ? "  ** new high score **" : ""}  (best ${best})`, record ? "hi" : "warn");
    if (score >= 15) print("Fast hands. Now point them at the flags: `hint` or `cat README.txt`.", "dim");
    setChips(DEFAULT_CHIPS);
    inputEl.disabled = false;
    inputEl.focus({ preventScroll: true });
    scroll();
  }

  const steer = (key) => {
    const d = DIRS[key];
    if (!d || !game) return false;
    if (d[0] === -game.dir[0] && d[1] === -game.dir[1]) return true; // no U-turns
    game.next = d;
    return true;
  };

  // ── Keyboard mirror ─────────────────────────────────────────
  // Whatever is typed (real keyboard, phone keyboard or the tap buttons)
  // presses the same key on the retro keyboard.
  const SHIFTED = { "{": "[", "}": "]", "|": "\\", "_": "-", "+": "=", ":": ";", '"': "'", "<": ",", ">": ".", "?": "/", "~": "`", "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0" };
  const ARROWS = { "←": "arrowleft", "↑": "arrowup", "↓": "arrowdown", "→": "arrowright" };
  const keyFor = (ch) => {
    if (ch.length > 1) return { id: ch.toLowerCase(), shift: false };
    if (SHIFTED[ch]) return { id: SHIFTED[ch], shift: true };
    if (/[A-Z]/.test(ch)) return { id: ch.toLowerCase(), shift: true };
    return { id: ch.toLowerCase(), shift: false };
  };
  const setDown = (id, down) => { (keyEls.get(id) || []).forEach((k) => k.classList.toggle("is-down", down)); };
  const flash = (id, ms = 110) => { setDown(id, true); setTimeout(() => setDown(id, false), ms); };
  const pressChar = (ch) => { const { id, shift } = keyFor(ch); if (shift) flash("shift", 140); flash(id); };
  let lastKeydown = 0;
  let hddTimer = null;
  const blinkHdd = () => {
    if (!hdd) return;
    hdd.classList.add("on");
    clearTimeout(hddTimer);
    hddTimer = setTimeout(() => { if (!busy) hdd.classList.remove("on"); }, 160);
  };

  let typing = false;
  const typeOut = async (text) => {
    if (busy || typing) return;
    typing = true;
    inputEl.value = "";
    for (const ch of text) {
      inputEl.value += ch;
      pressChar(ch);
      await wait(55);
    }
    flash("enter", 140);
    await wait(90);
    typing = false;
    onEnter();
    inputEl.focus({ preventScroll: true });
  };

  // ── Build the retro computer ────────────────────────────────
  const DEFAULT_CHIPS = ["help", "cat README.txt", "ls -a", "cd ..", "score", "hint", "snake"];
  const CHIP_LABELS = { "cat README.txt": "readme" };
  let chipsEl, fitEl, pcEl, hdd;

  function setChips(list) {
    chipsEl.textContent = "";
    list.forEach((c) => {
      const b = el("button", "", CHIP_LABELS[c] || c);
      b.type = "button";
      b.title = c;
      b.addEventListener("click", () => {
        if (game) {
          if (c === "quit") snakeEnd("Quit.");
          else { steer(ARROWS[c]); flash(ARROWS[c]); }
          return;
        }
        typeOut(c);
      });
      chipsEl.appendChild(b);
    });
  }

  // Scale the whole computer to the space available, so it always fits.
  // The computer is fluid (see arena.css); this only switches the phone layout.
  const fit = () => {
    if (!root || root.hidden) return;
    root.classList.toggle("is-narrow", window.innerWidth < 700);
  };


  const build = () => {
    root = el("div", "arena");
    root.hidden = true;
    root.setAttribute("role", "dialog");
    root.setAttribute("aria-modal", "true");
    root.setAttribute("aria-label", "GAMKERS Arena: CTF terminal");

    const closeBtn = el("button", "arena-close");
    closeBtn.type = "button";
    closeBtn.append(document.createTextNode("Exit "), el("kbd", "", "esc"));
    closeBtn.addEventListener("click", close);

    fitEl = el("div", "arena-fit");
    pcEl = el("div", "arena-pc");
    const monitor = el("div", "arena-monitor");
    const bezel = el("div", "arena-bezel");
    const screen = el("div", "arena-screen");
    term = el("div", "arena-term");
    term.setAttribute("aria-live", "polite");
    out = el("div", "arena-out");
    const prompt = el("div", "arena-prompt");
    ps1El = el("span", "arena-ps1");
    inputEl = el("input", "arena-input");
    Object.assign(inputEl, { type: "text", autocomplete: "off", spellcheck: false, autocapitalize: "off" });
    inputEl.setAttribute("aria-label", "Terminal command");
    inputEl.setAttribute("autocorrect", "off");
    prompt.append(ps1El, inputEl);
    term.append(out, prompt);
    screen.append(term, el("div", "arena-roll"));
    screen.addEventListener("click", () => { if (!window.getSelection().toString() && !inputEl.disabled) inputEl.focus({ preventScroll: true }); });
    bezel.appendChild(screen);

    const chin = el("div", "arena-chin");
    const badge = el("span", "arena-badge");
    badge.append(el("b", "", "GAMKERS"), document.createTextNode(" PC-1337"));
    const knobs = el("span", "arena-knobs");
    knobs.append(el("i"), el("i"));
    chin.append(badge, el("span", "arena-vents"), knobs);
    monitor.append(bezel, chin);

    // System unit under the monitor: floppy drive, lights, power switch.
    const cpu = el("div", "arena-cpu");
    const brand = el("span", "arena-cpu-brand", "GAMKERS");
    brand.appendChild(el("small", "", "PC-1337 · 640K"));
    const floppy = el("span", "arena-floppy");
    floppy.append(el("i"), el("span"));
    const lights = el("span", "arena-lights");
    const pwr = el("span"); pwr.append(el("i", "arena-led"), document.createTextNode("power"));
    const disk = el("span"); hdd = el("i", "arena-led hdd"); disk.append(hdd, document.createTextNode("hdd"));
    lights.append(pwr, disk);
    led = hdd;
    chipsEl = el("span", "arena-cpu-keys");
    setChips(DEFAULT_CHIPS);
    const powerSwitch = el("span", "arena-switch");
    [brand, floppy, lights, powerSwitch].forEach((part) => part.setAttribute("aria-hidden", "true"));
    chipsEl.setAttribute("role", "group");
    chipsEl.setAttribute("aria-label", "Quick commands");
    cpu.append(brand, floppy, chipsEl, lights, powerSwitch);

    pcEl.append(monitor, cpu);
    fitEl.appendChild(pcEl);
    root.append(closeBtn, fitEl);
    document.body.appendChild(root);
    window.addEventListener("resize", fit);

    inputEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); if (!busy && !typing) onEnter(); }
      else if (e.key === "Tab") { e.preventDefault(); if (!mode) complete(); }
      else if (e.key === "ArrowUp" && !mode) { e.preventDefault(); if (histPos > 0) { histPos -= 1; inputEl.value = history[histPos]; } }
      else if (e.key === "ArrowDown" && !mode) { e.preventDefault(); histPos = Math.min(history.length, histPos + 1); inputEl.value = history[histPos] || ""; }
      else if (e.key === "l" && e.ctrlKey) { e.preventDefault(); out.textContent = ""; }
      else if (e.key === "c" && e.ctrlKey && !window.getSelection().toString()) {
        e.preventDefault(); print(`${inputEl.value}^C`, "dim"); inputEl.value = "";
        if (mode) { mode = null; inputEl.classList.remove("is-secret"); setPrompt(); }
      }
    });
    // Phone keyboards often skip keydown details: mirror from the typed text instead.
    inputEl.addEventListener("input", (e) => {
      if (Date.now() - lastKeydown < 80) return;
      if (e.inputType && e.inputType.startsWith("delete")) flash("backspace");
      else if (e.data) pressChar(e.data.slice(-1));
    });
    root.addEventListener("keydown", (e) => {
      lastKeydown = Date.now();
      const key = e.key.toLowerCase();
      if (game) {
        if (key === "q" || key === "escape") { e.preventDefault(); snakeEnd("Quit."); return; }
        if (steer(key)) e.preventDefault();
        setDown(keyFor(e.key).id, true);
        return;
      }
      if (e.key === "Escape") { e.preventDefault(); close(); return; }
      if (e.key === "Tab" && document.activeElement !== inputEl) { e.preventDefault(); inputEl.focus(); }
      if (e.key === "Enter") blinkHdd();
      setDown(keyFor(e.key).id, true);
    });
    root.addEventListener("keyup", (e) => {
      const { id } = keyFor(e.key);
      setDown(id, false);
      if (e.key === "Shift") setDown("shift", false);
    });
  };

  const boot = async () => {
    setBusy(true);
    setPrompt();
    await wait(650);
    await slowPrint([
      "GAMKERS BIOS v13.37  (c) GAMKERS hardware lab",
      "Memory test: 640K OK (ought to be enough for anybody)",
      "",
      "[ OK ] Mounting /dev/gamkers",
      "[ OK ] Loading hardware lab modules: rf sdr uart badusb",
      "[ OK ] Syncing events from gamkers.in",
      `[ OK ] Arena ready. ${FLAGS.length} flags hidden on this box.`,
      "",
    ], 110, "dim");
    if (progress.solved.length) print(`Welcome back. Flags ${progress.solved.length}/${FLAGS.length}, hints left ${progress.hints}.`, "hi");
    else print("Type `help` to see what you can do, or `cat README.txt` to begin. Bored? Type `snake`.", "hi");
    print("");
    booted = true;
    setBusy(false);
  };

  const open = () => {
    if (!root) build();
    lastFocus = document.activeElement;
    root.hidden = false;
    document.documentElement.classList.add("arena-lock");
    fit();
    if (!booted) boot(); else { setPrompt(); inputEl.focus({ preventScroll: true }); }
  };

  function close() {
    if (!root || root.hidden) return;
    if (game) snakeEnd("Quit.");
    root.hidden = true;
    document.documentElement.classList.remove("arena-lock");
    keyEls.forEach((list) => list.forEach((k) => k.classList.remove("is-down")));
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
    if (window.location.hash === "#arena") window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }

  window.GamkersArena = { open, close };
})();
