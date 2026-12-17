from fastapi.testclient import TestClient

from robotready.api.app import create_app
from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore


def test_profile_persistence_and_public_isolation(tmp_path, monkeypatch):
    path = tmp_path / "studio.db"
    db = RobotReadySQLiteStore(path)
    with TestClient(create_app(store=db)) as client:
        body = client.get("/v1/profiles").json()
        assert body["profile_storage"] == "sqlite"
        profile = dict(body["profiles"][0], id="test-stored", battery_wh=42,
                       minimum_surface_rating=100, require_surface_rating=True)
        assert client.post("/v1/profiles", json=profile).status_code == 201
    db.close()
    db = RobotReadySQLiteStore(path)
    with TestClient(create_app(store=db)) as client:
        assert profile in client.get("/v1/profiles").json()["profiles"]
        assert client.post("/v1/profiles", json=profile).status_code == 409
        assert "test-stored" in client.get("/v1/matrix").json()["profile_ids"]
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    with TestClient(create_app(store=db)) as client:
        assert profile not in client.get("/v1/profiles").json()["profiles"]
        assert client.get("/health").json()["profile_storage"] == "read_only"
        assert "test-stored" not in client.get("/v1/matrix").json()["profile_ids"]
        assert client.post("/v1/profiles", json=profile).status_code == 403
    db.close()


def test_default_profile_isolation_and_size_limits():
    with TestClient(create_app()) as client:
        data = client.get("/v1/profiles").json()
        assert data["profile_storage"] == "session"
        profile = dict(data["profiles"][0], id="test-temp")
        assert client.post("/v1/profiles", json=dict(profile, id="bad`id")).status_code == 422
        assert client.post("/v1/profiles", json=dict(profile, name="a"*65536)).status_code == 413
        assert client.post("/v1/profiles", json=profile).status_code == 201
    with TestClient(create_app()) as client:
        assert profile not in client.get("/v1/profiles").json()["profiles"]
