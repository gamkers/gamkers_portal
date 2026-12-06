"""Public DIY projects pages."""

from flask import Blueprint, abort, render_template

from app.projects.data import PROJECTS, PROJECTS_BY_SLUG

projects = Blueprint("projects", __name__)


@projects.get("/projects")
def index():
    return render_template("projects/index.html", projects=PROJECTS)


def _flasher_payload(project):
    """What the browser flasher needs: firmware served locally for real flashing,
    plus the GitHub download URL as a fallback."""
    return {
        "offset": project["flash_offset"],
        "web_flasher": project["web_flasher"],
        "firmwares": [
            {
                "key": f["key"], "team": f["team"], "name": f["name"],
                "desc": f["desc"], "size": f["size"], "url": f["url"],
            }
            for f in project["firmwares"]
        ],
    }


@projects.get("/projects/<slug>")
def detail(slug):
    project = PROJECTS_BY_SLUG.get(slug)
    if not project:
        abort(404)
    return render_template(
        "projects/detail.html",
        p=project,
        flasher=_flasher_payload(project),
    )
