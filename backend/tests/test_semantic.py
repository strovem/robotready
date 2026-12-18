"""The stub counts requests. It supplies no evidence to routing."""
import json

from PIL import Image
import pytest

from robotready.lake.semantic import enrich, review_page
from robotready.lake.store import setup, writer
from robotready.lake.worker import configuration, scan, run
from robotready.providers.vision.reasoner import LocalChat, Interpretation


class Stub:
    identity = "simulated/test-v1"
    calls = 0

    def interpret(self, jpeg):
        self.calls += 1
        return Interpretation(objects=["bus"], surfaces=["stairs"], evidence="fixture A",
                              motion="unknown", confidence=None, uncertainty="fixture",
                              explanation="test", checks=["occlusion"])


@pytest.fixture
def lake(tmp_path):
    source, home = tmp_path/"src", tmp_path/"out"
    source.mkdir()
    setup(source, home)
    (source/"rights.json").write_text(json.dumps(dict(source="test", license="own",
        authorization="generated", local_processing=True, previews=True, inference=True)))
    for i, color in enumerate([90, 91, 92, 90]):
        Image.new("RGB", (64,64), (color, 20, 25)).save(source/f"{i}.png")
    cfg = configuration(source, "osm_city_eskisehir", "off")
    with writer(home, cfg) as db:
        scan(db, source, 4, 2)
        run(db, home, cfg, 4, 2, 1, 0)
        assert db.execute("SELECT count(*) FROM results").fetchone()[0] == 3
        with db:
            db.execute("""UPDATE results SET observation='{"models":[],"surfaces":["path"],"obstacles":[]}'""")
        yield db, home, cfg


def test_selective_review(lake):
    db, home, cfg = lake
    provider = Stub()
    before = list(db.execute("SELECT * FROM matches"))
    (home/"PAUSE").touch()
    assert not enrich(*lake, 3, provider=provider)["processed"]
    (home/"PAUSE").unlink()
    first = enrich(*lake, 1, provider=provider)
    assert first["calls"] == first["misses"] == 1
    more = enrich(*lake, 3, provider=provider)
    assert more["hits"] == more["near"] == 2
    assert provider.calls == 1
    assert enrich(*lake, 3, provider=provider)["processed"] == 0
    for row in db.execute("SELECT * FROM semantic WHERE status='hit'"):
        assert row["interpretation"] is None
        assert set(json.loads(row["checks"])) == {"surface", "occlusion"}
    assert list(db.execute("SELECT * FROM matches")) == before
    assert not db.execute("SELECT * FROM results WHERE observation LIKE '%stairs%'").fetchone()
    page = review_page(db, 1, 3)
    assert page["next_image"] == 4
    assert "surface_disagreement" in page["items"][0]["reasons"]
    assert enrich(*lake, 3, provider=provider, reuse=False)["calls"] == 3
    provider.identity = "simulated/test-v2"
    assert enrich(*lake, 3, provider=provider)["version"] != first["version"]
    assert enrich(*lake, 3, threshold=0, provider=provider)["version"] != first["version"]


def test_failure_and_retry(lake):
    class Broken(Stub):
        def interpret(self, jpeg):
            raise ValueError("malformed")

    db, home, cfg = lake
    assert enrich(*lake, 3, provider=Broken())["errors"] == 3
    assert enrich(*lake, 3, provider=Stub(), retry=True)["hits"] == 2
    for f in home.rglob("*.jpg"):
        f.unlink()
    assert enrich(*lake, 3)["errors"] == 3
    assert enrich(*lake, 3)["processed"] == 0
    cfg["rights"]["inference"] = False
    with pytest.raises(PermissionError):
        enrich(*lake, 3)


def test_local_contract():
    assert LocalChat("mock", "r1", 9000).url == "http://127.0.0.1:9000/v1/chat/completions"
    with pytest.raises(ValueError):
        LocalChat("local", "", 8080)
    body = Stub().interpret(b"").model_dump()
    with pytest.raises(ValueError):
        Interpretation(**body, width_m=1)
    with pytest.raises(ValueError):
        Interpretation(**(body | {"checks":["passable"]}))


def test_local_http_adapter():
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    class MockServer(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["content-length"])))
            assert self.path == "/v1/chat/completions" and data["model"] == "fixture"
            assert data["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
            self.send_response(200)
            self.end_headers()
            result = Stub().interpret(b"").model_dump_json()
            self.wfile.write(json.dumps({"choices": [{"message":{"content":result}}]}).encode())

    with HTTPServer(("127.0.0.1", 0), MockServer) as server:
        thread = Thread(target=server.handle_request, daemon=True)
        thread.start()
        assert LocalChat("fixture", "v1", server.server_port).interpret(b"test").checks == ["occlusion"]
        thread.join(3)
