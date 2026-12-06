"""DIY projects pages."""

from app.projects.data import PROJECTS_BY_SLUG


def test_projects_list_shows_both_builds(client):
    page = client.get("/projects").get_data(as_text=True)
    assert "WiFi Pentesting Device" in page and "/projects/wifi-pentest-device" in page
    assert "BW16 Specter" in page and "/projects/bw16-specter" in page


def test_wifi_project_has_parts_wiring_and_esptool_flasher(client):
    page = client.get("/projects/wifi-pentest-device").get_data(as_text=True)
    project = PROJECTS_BY_SLUG["wifi-pentest-device"]
    for component in project["components"]:
        assert component["url"] in page
    assert "D1" in page and "GPIO5" in page and "0x3C" in page
    # Built-in Web Serial (esptool) flasher, both firmware downloads from GitHub
    assert project["firmwares"][0]["url"] in page and project["firmwares"][1]["url"] in page
    assert "pj-flasher-data" in page and "js/flasher.js" in page


def test_bw16_project_uses_the_external_flasher(client):
    page = client.get("/projects/bw16-specter").get_data(as_text=True)
    project = PROJECTS_BY_SLUG["bw16-specter"]
    for component in project["components"]:
        assert component["url"] in page
    # BW16 pinout is shown
    assert "PA14" in page and "PB1" in page and "RTL8720DN" in page
    # It links out to the repo's own flasher and the firmware, not the esptool engine
    assert project["web_flasher"] in page and project["firmwares"][0]["url"] in page
    assert "pj-flasher-data" not in page and 'id="fl"' not in page


def test_unknown_project_is_a_404(client):
    assert client.get("/projects/not-a-real-project").status_code == 404


def test_home_nav_links_to_projects(client):
    assert "/projects" in client.get("/").get_data(as_text=True)
