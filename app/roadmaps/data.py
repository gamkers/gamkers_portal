"""Detailed role-specific cybersecurity roadmaps for freshers (/roadmaps).

Each role is a plain dict the templates render without a database. A role has a
phased path, each phase with a rough time, concrete items, a free resource tip
and a milestone. Certifications carry a short note on why/when. Time estimates
are approximate ("~"); resources and tools are named, not linked, so nothing
goes stale.
"""

# Shared first/last phases, so every path starts and ends the same detailed way.
FOUNDATIONS = {
    "title": "Build the base",
    "time": "~4–6 weeks",
    "items": [
        "Networking: IP & subnets, TCP vs UDP, the 3-way handshake, DNS, DHCP, NAT, ports, HTTP/HTTPS, the OSI & TCP/IP models",
        "How data moves: packets, TLS basics, proxies and VPNs — read a capture in Wireshark",
        "Linux as a daily driver: install Kali or Ubuntu; master the shell (ls, grep, find, chmod, ps, systemctl), permissions and users",
        "Bash scripting: variables, loops, pipes and redirection; write a small automation script",
        "Python: syntax, the requests library, file handling and parsing — enough to build little security tools",
        "Security fundamentals: CIA triad, authentication vs authorization, hashing vs encryption, common attack classes",
        "How the web works: client/server, cookies, sessions, headers, status codes, same-origin policy",
    ],
    "tip": "Free: Professor Messer (Network+ & Security+), OverTheWire 'Bandit' for Linux, and Python on freeCodeCamp.",
    "goal": "Comfortable in a Linux terminal, can read a packet capture, and can write a 20-line Python script.",
}
GET_HIRED = {
    "title": "Build a portfolio & get hired",
    "time": "ongoing",
    "items": [
        "Document everything: a blog or GitHub with a clear writeup for every lab, CTF and project you finish",
        "Build a portfolio repo: tools you wrote, labs you solved, and your notes",
        "A sharp one-page resume mapped to each job description; quantify what you did",
        "A focused LinkedIn: a clear headline, your projects pinned, and posts on what you're learning",
        "Network: join communities (the GAMKERS Discord), attend meetups, follow practitioners",
        "Apply widely: internships, trainee/junior roles, VAPT firms, MSSPs and SOCs",
        "Interview prep: know your own writeups cold, explain attacks in plain language, do mock interviews",
    ],
    "tip": "Your GAMKERS CTF, Hardware Lab and DIY builds are portfolio gold — link them and write up how you solved each.",
    "goal": "5+ public writeups, a resume tailored to one role, and you can explain any project on it in two minutes.",
}


def role(slug, title, icon, tagline, level, time, overview, middle, certs, tie_in):
    return {
        "slug": slug, "title": title, "icon": icon, "tagline": tagline,
        "level": level, "time": time, "overview": overview,
        "phases": [FOUNDATIONS] + middle + [GET_HIRED],
        "certs": certs, "tie_in": tie_in,
    }


def cert(name, note):
    return {"name": name, "note": note}


ROLES = [
    role(
        "soc-analyst", "SOC Analyst", "activity",
        "Watch, detect and respond to attacks as they happen — the most common first job in cyber.",
        "Beginner-friendly", "~6–9 months",
        "A SOC (Security Operations Center) analyst monitors alerts, investigates suspicious activity "
        "and raises incidents. It is the classic entry point into blue-team security and a fast way "
        "into a real cyber job.",
        [
            {"title": "Core blue-team skills", "time": "~6–8 weeks", "items": [
                "Windows logging: the Event IDs that matter (4624/4625 logons, 4688 process creation, 4648), plus Sysmon",
                "Linux logging: auth.log, syslog, journald, and where attackers leave traces",
                "The SIEM: ingest logs, write queries and build dashboards & correlation rules (Splunk SPL or Elastic/KQL)",
                "MITRE ATT&CK: map every alert to a tactic/technique and use the ATT&CK Navigator",
                "Detection engineering basics: turn an attack behaviour into a detection rule",
                "Threat intelligence: IOCs, feeds and enrichment (VirusTotal, AbuseIPDB, OTX)",
                "Phishing triage: safely analyse email headers, attachments and URLs",
            ], "tip": "Build a free home SOC with Wazuh or the Elastic stack, attack it, and detect your own attacks.",
             "goal": "Take a raw alert, investigate it across logs, and write a clear verdict with next steps."},
            {"title": "Tools & tech to know", "time": "~4 weeks", "items": [
                "SIEM: Splunk, Elastic or Wazuh — pick one and learn its query language well",
                "EDR concepts: how CrowdStrike, Microsoft Defender and SentinelOne detect and respond",
                "Packet & network: Wireshark, tcpdump, Zeek",
                "Malware triage sandboxes: Any.Run, Joe Sandbox, Cuckoo",
                "SOAR & ticketing: how playbooks and case management work in a real SOC",
                "Automation: Python to parse logs and enrich IOCs",
            ], "goal": "Know, hands-on, one SIEM and one sandbox well enough to demo an investigation."},
            {"title": "Get hands-on", "time": "~6–8 weeks", "items": [
                "LetsDefend and Blue Team Labs Online 'SOC Analyst' paths — investigate real-style alerts",
                "TryHackMe 'SOC Level 1' and 'Cyber Defense' paths",
                "Run attacks (Atomic Red Team) against your home SOC and detect them",
                "Analyse a phishing email end to end and write the report",
                "Learn the day-1 metrics: MTTD, MTTR, alert volume, true vs false positive",
            ], "tip": "Knowing offense makes you a better defender — play the GAMKERS CTF to see attacks from the other side.",
             "goal": "A portfolio of 3–5 investigation writeups, each with evidence and a recommendation."},
        ],
        [
            cert("Google Cybersecurity Certificate", "beginner-friendly, covers SOC basics"),
            cert("CompTIA Security+", "the baseline many job ads ask for"),
            cert("Blue Team Level 1 (BTL1)", "hands-on and very respected for SOC roles"),
            cert("Microsoft SC-200", "SOC on Microsoft Sentinel — a good next step"),
        ],
        {"text": "See attacks from the other side in the", "link_text": "GAMKERS CTF terminal", "link": "#arena"},
    ),
    role(
        "penetration-tester", "Penetration Tester", "target",
        "Break into systems with permission, then show how to fix them — the core red-team role.",
        "Hands-on", "~9–14 months",
        "A penetration tester simulates real attacks on web apps, networks and systems to find "
        "weaknesses before criminals do, then writes a report with clear fixes. It rewards curiosity "
        "and a lot of hands-on practice.",
        [
            {"title": "Attack the web", "time": "~6–8 weeks", "items": [
                "OWASP Top 10 by hand: SQLi, XSS (stored/reflected/DOM), CSRF, SSRF, IDOR, broken auth & access control",
                "Burp Suite mastery: proxy, Repeater, Intruder, Decoder — intercept and tamper requests",
                "Enumeration: directories & vhosts (ffuf/gobuster), parameters, hidden endpoints, APIs",
                "Auth attacks: brute force, JWT flaws, session handling, password reset abuse",
                "Server-side bugs: file upload, LFI/RFI, command injection, SSTI, XXE",
                "Reporting: CVSS risk rating, reproduction steps, impact and remediation",
            ], "tip": "Free and world-class: PortSwigger Web Security Academy — do every lab in the Top 10 modules.",
             "goal": "Find and exploit the OWASP Top 10 unaided and write each up clearly."},
            {"title": "Attack networks, systems & AD", "time": "~6–8 weeks", "items": [
                "Scanning & enumeration: Nmap (service/version/NSE), SMB, SNMP, FTP, SSH",
                "Exploitation: searchsploit, Metasploit, and tweaking a public exploit by hand",
                "Linux privilege escalation: SUID, cron, PATH, capabilities, GTFOBins (linpeas)",
                "Windows privilege escalation: tokens, services, unquoted paths, AlwaysInstallElevated (winpeas)",
                "Active Directory: enumeration with BloodHound, Kerberoasting, lateral movement basics",
                "Pivoting & tunnelling fundamentals",
            ], "tip": "TryHackMe 'Jr Penetration Tester', then grind Hack The Box machines.",
             "goal": "Root a medium HTB/THM box without a walkthrough and document the full path."},
            {"title": "Tooling, scripting & practice", "time": "~4–6 weeks", "items": [
                "Kali toolset fluency; build your own cheat-sheet",
                "Python for quick tools and exploit tweaking",
                "Password attacks: Hashcat and John, with wordlists and rules",
                "A repeatable note-taking system for engagements (CherryTree / Obsidian)",
                "Do CTFs and write a clean report for every box you finish",
            ], "goal": "A GitHub of 10+ box/lab writeups and one full sample pentest report."},
        ],
        [
            cert("eJPT", "the best hands-on first pentest cert"),
            cert("CompTIA PenTest+ / Security+", "baseline and HR filters"),
            cert("CEH", "asked for in many Indian listings (theory-heavy)"),
            cert("OSCP", "the industry benchmark — aim for it after ~a year"),
        ],
        {"text": "Warm up the mindset in the", "link_text": "GAMKERS CTF terminal", "link": "#arena"},
    ),
    role(
        "vapt-analyst", "VAPT Analyst", "search",
        "Assess web and network targets for vulnerabilities and report them clearly — big demand in India.",
        "Hands-on", "~8–12 months",
        "Vulnerability Assessment & Penetration Testing (VAPT) analysts scan, verify and report security "
        "weaknesses for clients. It overlaps with pentesting but leans harder on structured assessment "
        "and professional reporting — a very common first security job in India.",
        [
            {"title": "Vulnerability assessment", "time": "~5–7 weeks", "items": [
                "VA vs PT: scope, methodology, rules of engagement and authorization",
                "Automated scanning: Nessus, OpenVAS or Qualys — configure, run and schedule scans",
                "Triage: eliminate false positives and confirm real issues manually (this is the core skill)",
                "CVSS v3.1 scoring for consistent, defensible risk ratings",
                "Asset discovery and making sure your scan coverage is complete",
            ], "tip": "Practise on DVWA, OWASP Juice Shop and bWAPP — safe, intentionally-vulnerable targets.",
             "goal": "Run a full scan, strip the false positives, and rank the real findings by risk."},
            {"title": "Web & API testing", "time": "~6–8 weeks", "items": [
                "OWASP Top 10 tested manually with Burp Suite, not just a scanner",
                "API testing: broken object-level auth (BOLA/IDOR), auth, rate limiting, Postman",
                "Common misconfigurations: security headers, TLS, CORS, default creds",
                "Network service testing: SMB, RDP, databases, exposed admin panels",
            ], "goal": "Manually confirm and exploit a web finding a scanner only hinted at."},
            {"title": "Reporting & client skills", "time": "~3–4 weeks", "items": [
                "Writing a report: executive summary for leadership, technical detail for engineers",
                "Evidence: screenshots, reproduction steps, remediation and a retest plan",
                "Communicating risk to non-technical stakeholders",
                "Compliance context: PCI-DSS, ISO 27001, India's DPDP Act where relevant",
            ], "tip": "Produce one complete sample VAPT report for your portfolio — it's what gets you hired.",
             "goal": "A polished sample VAPT report with findings, risk ratings and fixes."},
        ],
        [
            cert("eJPT", "hands-on and practical"),
            cert("CompTIA PenTest+ / Security+", "baseline"),
            cert("CEH", "very common in Indian VAPT job listings"),
            cert("Burp Suite Certified Practitioner", "proves real web-testing skill"),
        ],
        {"text": "See the role in action — meet our", "link_text": "team's VAPT lead", "link": "#team"},
    ),
    role(
        "bug-bounty-hunter", "Bug Bounty Hunter", "trophy",
        "Find bugs on real companies' sites for cash rewards — learn by hunting, on your own schedule.",
        "Self-driven", "~9–15 months to first bounties",
        "Bug bounty hunters test live programs on platforms like HackerOne and Bugcrowd and get paid per "
        "valid bug. It rewards persistence and deep web knowledge, and pairs well with a day job or another "
        "role while you build skill.",
        [
            {"title": "Deep web hacking", "time": "~8–10 weeks", "items": [
                "Master the OWASP Top 10, then go beyond: SSRF, IDOR/BOLA, access control, business logic, race conditions, SSTI, XXE",
                "Read 50+ disclosed HackerOne/Bugcrowd reports and learn the recurring patterns",
                "JavaScript analysis: find hidden endpoints, parameters and leaked secrets",
                "Chaining: combine low-severity bugs into real impact",
                "Always stay in scope and follow each program's rules",
            ], "tip": "Free: PortSwigger Academy plus reading public HackerOne 'hacktivity' every single day.",
             "goal": "Explain, with impact, ten real bug classes and how you'd test for each."},
            {"title": "Recon that finds bugs", "time": "~4–6 weeks", "items": [
                "Subdomain enumeration: subfinder, amass, permutations, resolving with httpx",
                "Content & parameter discovery: ffuf, feroxbuster, arjun",
                "Templated scanning: nuclei with community and custom templates",
                "Automation & monitoring: a repeatable recon workflow and alerts for new assets",
                "Clear, reproducible reports with proof-of-concept and impact",
            ], "goal": "A recon workflow you can point at any in-scope target and get results."},
            {"title": "Hunt & report", "time": "ongoing", "items": [
                "Pick ONE wide-scope program and go deep, not wide",
                "Start with VDPs (no pay, less competition) to practise reporting",
                "Log every bug and lesson; duplicates and 'informative' are normal at first",
                "Build a reputation — your stats and writeups become your CV",
            ], "tip": "Sharpen fundamentals in the GAMKERS CTF before spending hours on live targets.",
             "goal": "Your first accepted report (even a VDP) with a clean, reproducible PoC."},
        ],
        [
            cert("No cert required", "reputation and disclosed reports are your proof"),
            cert("Burp Suite Certified Practitioner", "the one cert worth it for web hunters"),
            cert("eJPT", "optional, for structured fundamentals"),
        ],
        {"text": "Build the skills first in the", "link_text": "GAMKERS CTF terminal", "link": "#arena"},
    ),
    role(
        "dfir-analyst", "DFIR Analyst", "eye",
        "Investigate breaches: find what happened, contain it and recover — detective work for cyber.",
        "Intermediate", "~9–12 months",
        "Digital Forensics & Incident Response (DFIR) analysts respond to breaches, collect and analyse "
        "evidence from disks, memory, logs and networks, and reconstruct the attacker's every step. It is "
        "methodical, high-trust work.",
        [
            {"title": "Incident response", "time": "~5–7 weeks", "items": [
                "The IR lifecycle (PICERL): prepare, identify, contain, eradicate, recover, lessons learned",
                "First-responder actions and what NOT to do (preserving volatile evidence)",
                "Evidence handling and chain of custody",
                "Fast triage collection with KAPE",
                "Containment strategies and clear war-room communication",
            ], "tip": "Free: the DFIR community publishes excellent CTF-style challenges and writeups.",
             "goal": "Walk through how you'd respond to a ransomware alert, step by step."},
            {"title": "Disk & memory forensics", "time": "~6–8 weeks", "items": [
                "File systems: NTFS and the MFT; what gets left behind",
                "Windows artifacts: registry, Prefetch, ShimCache/AmCache, event logs, LNK & jump lists",
                "Memory forensics: capturing RAM and analysing it with Volatility",
                "Browser, USB and account-activity artifacts",
                "Super-timelines with plaso/log2timeline",
                "Eric Zimmerman's tools and Autopsy/FTK Imager",
            ], "goal": "Build a timeline from a disk + memory image showing what the attacker did and when."},
            {"title": "Network, logs & practice", "time": "~5–7 weeks", "items": [
                "PCAP analysis with Wireshark and Zeek; spotting C2 and exfiltration",
                "Correlating logs across endpoints, firewalls and the SIEM",
                "Extracting IOCs and writing detections from them",
                "TryHackMe 'DFIR' path and Blue Team Labs Online forensics challenges",
                "Write a complete incident report: scope, timeline, impact, recommendations",
            ], "goal": "A full incident writeup from a public dataset in your portfolio."},
        ],
        [
            cert("CompTIA Security+ / CySA+", "solid baseline for blue team"),
            cert("Blue Team Level 1 (BTL1)", "hands-on, covers DFIR basics"),
            cert("GIAC GCFA / GCIH", "the gold standard — advanced, later"),
        ],
        {"text": "Understand the attacks you'll investigate via the", "link_text": "GAMKERS CTF", "link": "#arena"},
    ),
    role(
        "hardware-iot-security", "Hardware / IoT Security", "cpu",
        "Hack the physical world: devices, radio and firmware. GAMKERS' home turf.",
        "Intermediate", "~9–12 months",
        "Hardware and IoT security researchers attack the devices around us — routers, cameras, smart "
        "gadgets — through their firmware, radios and physical interfaces. It's a niche with little "
        "competition, deep learning and a lot of fun.",
        [
            {"title": "Electronics & embedded", "time": "~6–8 weeks", "items": [
                "Electronics basics: voltage, current, resistance; reading a schematic and a datasheet",
                "Instruments: using a multimeter and a logic analyzer",
                "Microcontrollers: ESP32/ESP8266 and Arduino; compiling and flashing firmware",
                "Serial & debug interfaces: finding and using UART, SPI, I2C and JTAG",
                "Soldering basics (optional but handy) and safe handling",
            ], "tip": "Start on real hardware: the GAMKERS DIY projects walk you through it with no soldering.",
             "goal": "Flash a board yourself and talk to it over UART."},
            {"title": "Firmware & analysis", "time": "~6–8 weeks", "items": [
                "Extracting firmware: over UART/SPI flash, chip-off, or from vendor updates",
                "Unpacking and analysing: binwalk, filesystem extraction, finding hardcoded creds & keys",
                "Emulating firmware (QEMU / firmadyne) to test without the device",
                "Basic binary analysis with Ghidra",
                "Attacking the device's web interface and APIs",
            ], "goal": "Dump a cheap device's firmware and find something interesting inside it."},
            {"title": "Radio & wireless", "time": "~6–8 weeks", "items": [
                "RF & SDR: capture and replay with RTL-SDR / HackRF",
                "Sub-GHz (433/315 MHz) remotes, Wi-Fi attacks, BLE, NFC/RFID — ethically, on your own gear",
                "Tools: Flipper Zero and the GAMKERS GhostChip & Phantom32",
                "Build the GAMKERS WiFi pentest device and BW16 Specter",
                "Clear the GAMKERS Hardware Lab challenge",
            ], "tip": "This is exactly what GAMKERS teaches — use the Hardware Lab and the DIY projects.",
             "goal": "Capture and replay a Sub-GHz signal, and write up a device teardown."},
        ],
        [
            cert("CompTIA Security+", "a useful general base"),
            cert("Hands-on experience", "projects and teardowns matter more than certs here"),
            cert("OSCP / offensive certs", "to broaden into network/web, later"),
        ],
        {"text": "Start building now with the", "link_text": "GAMKERS DIY projects", "link": "/projects"},
    ),
    role(
        "cloud-security", "Cloud Security", "cloud",
        "Secure AWS, Azure and GCP — where almost every company now runs. Fast-growing demand.",
        "Intermediate", "~9–12 months",
        "Cloud security engineers protect systems running on AWS, Azure or GCP: identity, storage, "
        "networking and misconfigurations. Strong fundamentals plus deep knowledge of one cloud go a "
        "long way, and demand is rising fast.",
        [
            {"title": "Master one cloud (start with AWS)", "time": "~6–8 weeks", "items": [
                "IAM in depth: users, roles, policies, trust — the heart of cloud security",
                "Core services: S3, EC2, VPC and networking, Lambda",
                "Logging & monitoring: CloudTrail, CloudWatch, Config",
                "Encryption & secrets: KMS, Secrets Manager, the shared responsibility model",
                "Build and break things in a free-tier account",
            ], "tip": "AWS free tier + the official AWS skill-builder courses cost nothing to start.",
             "goal": "Explain how IAM works and spot an over-permissive policy."},
            {"title": "Cloud security skills", "time": "~6–8 weeks", "items": [
                "Common misconfigurations (the #1 cause of cloud breaches) and how to find them",
                "IAM privilege-escalation paths",
                "Threat detection: GuardDuty, Security Hub, Azure Defender",
                "Infrastructure as Code security: Terraform, with tfsec/checkov",
                "Container & Kubernetes security fundamentals",
            ], "goal": "Audit a cloud account and produce a prioritised list of fixes."},
            {"title": "Cloud pentest & practice", "time": "~5–7 weeks", "items": [
                "Deliberately-vulnerable labs: flaws.cloud and CloudGoat",
                "Automated auditing: ScoutSuite and Prowler",
                "Attacking misconfigured IAM, S3 and metadata endpoints (SSRF to creds)",
                "TryHackMe cloud paths",
                "Document a secure vs. insecure build you made yourself",
            ], "goal": "Complete CloudGoat scenarios and write up the attack + the fix."},
        ],
        [
            cert("AWS Certified Cloud Practitioner", "start here — foundational"),
            cert("CompTIA Security+", "general security baseline"),
            cert("AWS Security Specialty / Azure AZ-500", "the role-defining certs, next"),
            cert("Certified Kubernetes Security (CKS)", "advanced, for container-heavy roles"),
        ],
        {"text": "Ask the community what to learn next on", "link_text": "Discord", "link": "https://discord.gg/9MWjDM3cTy"},
    ),
    role(
        "malware-analyst", "Malware Analyst / RE", "binary",
        "Take malware apart to understand what it does — deep, technical and highly respected.",
        "Advanced-leaning", "~12+ months",
        "Malware analysts and reverse engineers dissect malicious software to understand its behaviour "
        "and build defences. It is one of the most technical paths in cyber — heavy on assembly, Windows "
        "internals and patience — and very rewarding.",
        [
            {"title": "Reverse-engineering base", "time": "~8–10 weeks", "items": [
                "x86/x64 assembly: registers, the stack, calling conventions, control flow",
                "C fundamentals — you must read code to reverse it",
                "How programs load and run in memory",
                "Windows internals: the PE file format, processes, threads, DLLs, the registry, Win32 APIs",
                "Static vs dynamic analysis — the two ways to study a sample",
            ], "tip": "Free: the book 'Practical Malware Analysis', and OpenSecurityTraining2 courses.",
             "goal": "Read a small disassembled function and explain what it does."},
            {"title": "Malware analysis workflow", "time": "~6–8 weeks", "items": [
                "Build a safe, isolated lab: FLARE-VM + REMnux, snapshots, no internet",
                "Static triage: PEStudio, strings, imports, hashes, packing detection",
                "Dynamic/behavioural analysis: Procmon, Regshot, FakeNet-NG, a network sniffer",
                "Unpacking basics and dumping from memory",
                "Safe sample handling — never on your main machine",
            ], "goal": "Analyse a safe sample in your lab and list its behaviour and IOCs."},
            {"title": "Deeper RE & detection", "time": "~8+ weeks", "items": [
                "Disassemblers/debuggers: Ghidra (free), IDA Free, x64dbg — in depth",
                "Deobfuscation and anti-analysis tricks",
                "Writing YARA rules to detect families",
                "Extracting malware config and IOCs",
                "crackmes.one and TryHackMe 'Malware Analysis' challenges",
            ], "tip": "Train the instinct for reading binaries — the GAMKERS CTF has a reversing flavour.",
             "goal": "Write a short report + a working YARA rule for a sample."},
        ],
        [
            cert("CompTIA Security+", "a useful base"),
            cert("GIAC GREM", "the gold standard for malware RE — later"),
            cert("OpenSecurityTraining2", "free, deep, and recognised"),
        ],
        {"text": "Train your reversing instinct in the", "link_text": "GAMKERS CTF", "link": "#arena"},
    ),
    role(
        "grc-analyst", "GRC / Security Analyst", "book",
        "Governance, risk & compliance — the people-and-policy side of security. Less code, lots of impact.",
        "Beginner-friendly", "~6–9 months",
        "GRC analysts make sure an organisation follows security standards and manages risk: policies, "
        "audits, frameworks and awareness. A great fit if you like structure, writing and communication "
        "more than code — and it's a real, in-demand cyber career.",
        [
            {"title": "Frameworks & standards", "time": "~4–6 weeks", "items": [
                "ISO 27001 & 27002: the ISMS and the control set",
                "NIST Cybersecurity Framework and NIST 800-53",
                "CIS Controls and SOC 2",
                "How a framework maps to real, testable controls",
                "Security awareness: why the human layer matters",
            ], "tip": "Free: read the NIST CSF and the ISO 27001 overview — they're the backbone of GRC.",
             "goal": "Map a small 'company' against ISO 27001 or the CIS Controls."},
            {"title": "Risk & compliance", "time": "~5–7 weeks", "items": [
                "Risk management: identify, assess, treat and monitor; keep a risk register",
                "Third-party / vendor risk assessment",
                "Laws & regulations: GDPR, India's DPDP Act, PCI-DSS, HIPAA where relevant",
                "Business continuity and disaster recovery basics",
                "Metrics: how to measure and report a risk programme",
            ], "goal": "Run a basic risk assessment and build a risk register."},
            {"title": "Audit, policy & communication", "time": "~4–6 weeks", "items": [
                "Control testing and gathering audit evidence",
                "Gap assessments and remediation tracking",
                "Writing clear policies, standards and procedures",
                "Communicating risk to leadership (the real skill here)",
                "Light technical literacy: know what the SOC, pentest and IT teams actually do",
            ], "tip": "Write a sample policy set + risk register for a made-up company — instant portfolio.",
             "goal": "A sample policy set and a gap assessment you can show an interviewer."},
        ],
        [
            cert("Google Cybersecurity Certificate", "friendly on-ramp"),
            cert("CompTIA Security+", "shows you understand the tech you govern"),
            cert("ISO 27001 Lead Implementer / Auditor", "core GRC credential"),
            cert("ISACA CISA / CRISC", "senior audit & risk — later"),
        ],
        {"text": "Understand the tech you'll govern via the", "link_text": "GAMKERS CTF", "link": "#arena"},
    ),
]

ROLES_BY_SLUG = {r["slug"]: r for r in ROLES}
