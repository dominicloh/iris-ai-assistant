from fastapi import FastAPI
from fastapi.testclient import TestClient

from spa import mount_frontend


def make_site(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>IRIS APP</html>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "logo.png").write_bytes(b"PNG")
    (tmp_path.parent / "secret.txt").write_text("TOP SECRET")
    app = FastAPI()

    @app.get("/api/ping")
    def ping(): return {"pong": True}

    assert mount_frontend(app, tmp_path)
    return TestClient(app)


def test_pages_files_and_api(tmp_path):
    c = make_site(tmp_path)
    assert "IRIS APP" in c.get("/").text
    assert "IRIS APP" in c.get("/some/page").text           # the React app handles its own addresses
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/logo.png").content == b"PNG"
    assert c.get("/api/ping").json() == {"pong": True}      # real API routes still win


def test_unknown_api_address_is_404_not_the_website(tmp_path):
    c = make_site(tmp_path)
    assert c.get("/api/nothing").status_code == 404 and c.get("/api").status_code == 404


def test_cannot_read_files_outside_the_build_folder(tmp_path):
    c = make_site(tmp_path)
    for attempt in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt"):
        assert "TOP SECRET" not in c.get(attempt).text


def test_no_build_folder_means_nothing_is_mounted(tmp_path):
    assert mount_frontend(FastAPI(), tmp_path / "missing") is False
