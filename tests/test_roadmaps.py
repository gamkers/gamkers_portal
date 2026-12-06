"""Cybersecurity roadmaps pages."""

from app.roadmaps.data import ROLES, ROLES_BY_SLUG


def test_roadmaps_list_shows_every_role(client):
    page = client.get("/roadmaps").get_data(as_text=True)
    assert len(ROLES) == 9
    for role in ROLES:
        assert role["title"] in page
        assert "/roadmaps/" + role["slug"] in page


def test_every_roadmap_renders_with_phases_and_certs(client):
    for role in ROLES:
        page = client.get("/roadmaps/" + role["slug"]).get_data(as_text=True)
        assert role["title"] in page
        # shared first/last phases plus role-specific ones
        assert "Build the base" in page and "Build a portfolio &amp; get hired" in page
        for c in role["certs"]:
            assert c["name"][:12] in page and c["note"]


def test_tie_in_links_resolve_to_the_right_place(client):
    hw = client.get("/roadmaps/hardware-iot-security").get_data(as_text=True)
    assert 'href="/projects"' in hw          # hardware points at the DIY projects
    soc = client.get("/roadmaps/soc-analyst").get_data(as_text=True)
    assert 'href="/#arena"' in soc           # anchors resolve to the home page


def test_unknown_roadmap_is_a_404(client):
    assert client.get("/roadmaps/not-a-role").status_code == 404


def test_home_and_projects_nav_link_to_roadmaps(client):
    assert "/roadmaps" in client.get("/").get_data(as_text=True)
    assert "/roadmaps" in client.get("/projects").get_data(as_text=True)
