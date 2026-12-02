"""The site-wide recon hunt: seven flags hidden in public, read-only places.

Players hand the flags in at the Arena terminal (`submit GMK{...}`), which also
lists clues (`recon`). Everything here is static text that every visitor already
receives: there is no input to attack, and the rules of engagement below are
published in robots.txt and security.txt.
"""

from flask import Blueprint, Response, render_template, url_for

recon = Blueprint("recon", __name__)

FLAG_HEADER = "GMK{h34d3rs_t3ll_t4l3s}"
FLAG_ROBOTS = "GMK{r0b0ts_kn0w_s3cr3ts}"
FLAG_SECURITY = "GMK{w3ll_kn0wn_s3cur1ty}"
FLAG_404 = "GMK{l0st_but_f0und}"

RULES = (
    "Rules of engagement for the GAMKERS recon hunt:\n"
    "  - All 7 recon flags sit in public, read-only places on this site.\n"
    "  - Out of scope: scanning, brute force, the login page, forms, denial of service.\n"
    "  - Found a real vulnerability? Email us instead of exploiting it."
)


def _text(body):
    response = Response(body, mimetype="text/plain")
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


@recon.get("/robots.txt")
def robots_txt():
    lines = [
        "User-agent: *",
        "Disallow: /settings/",
        "Disallow: /dashboard",
        "Disallow: /lab-notes/        # nothing to see here. Really.",
        "",
        f"# Hello, curious human. Robots read this file; hackers read it first.",
        f"# Recon flag: {FLAG_ROBOTS}",
        "# Submit it in the terminal: open the CTF hexagon on the home page.",
        "#",
        *[f"# {line}" for line in RULES.splitlines()],
    ]
    return _text("\n".join(lines) + "\n")


@recon.get("/.well-known/security.txt")
def security_txt():
    lines = [
        "Contact: mailto:gamkersofficial@gmail.com",
        "Expires: 2027-12-31T23:59:59.000Z",
        "Preferred-Languages: en",
        f"Canonical: {url_for('recon.security_txt', _external=True)}",
        "",
        *[f"# {line}" for line in RULES.splitlines()],
        "#",
        f"# You found the security policy. That's real recon. Flag: {FLAG_SECURITY}",
    ]
    return _text("\n".join(lines) + "\n")


def not_found_page(_error=None):
    """A funny 404 for any unknown URL. Plain template: no database access."""
    response = Response(render_template("errors/not_found.html", flag=FLAG_404), status=404)
    response.headers["Cache-Control"] = "no-store"
    return response
