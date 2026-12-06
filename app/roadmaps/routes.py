"""Public cybersecurity roadmaps for freshers."""

from flask import Blueprint, abort, render_template

from app.roadmaps.data import ROLES, ROLES_BY_SLUG

roadmaps = Blueprint("roadmaps", __name__)


@roadmaps.get("/roadmaps")
def index():
    return render_template("roadmaps/index.html", roles=ROLES)


@roadmaps.get("/roadmaps/<slug>")
def detail(slug):
    roleitem = ROLES_BY_SLUG.get(slug)
    if not roleitem:
        abort(404)
    return render_template("roadmaps/detail.html", r=roleitem)
