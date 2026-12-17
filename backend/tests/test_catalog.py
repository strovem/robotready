import sqlite3

from fastapi.testclient import TestClient

from robotready.api.app import create_app
from robotready.providers.geo.synthetic import load_synthetic_dataset
from robotready.providers.storage.sqlite_store import RobotReadySQLiteStore


def fixture(key, name="Local test"):
    return load_synthetic_dataset().model_copy(update={"dataset_id":key, "name":name})


def test_catalog_backfill_and_atomic_refresh(tmp_path):
    path = tmp_path / "older.sqlite"
    store = RobotReadySQLiteStore(path)
    store.save_dataset(fixture("older"))
    store.close()
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TABLE dataset_catalog")
    store = RobotReadySQLiteStore(path)
    assert store.catalog(set()) == []
    assert store.catalog()[0].segment_count == 11
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT count(*) FROM dataset_catalog").fetchone()[0] == 1
    store.save_dataset(fixture("older", "Updated"))
    assert store.catalog()[0].name == "Updated"
    assert store.load_dataset("older").name == "Updated"
    store.close()


def test_catalog_and_health_avoid_graph_loading(monkeypatch):
    store = RobotReadySQLiteStore()
    store.save_dataset(fixture("custom"))
    def unexpected(*args):
        raise AssertionError("Unexpected full graph load")
    monkeypatch.setattr(store, "list_datasets", unexpected)
    monkeypatch.setattr(store, "load_dataset", unexpected)
    with TestClient(create_app(store=store)) as client:
        assert "custom" in client.get("/health").json()["datasets_available"]
        assert any(d["dataset_id"] == "custom" for d in client.get("/v1/datasets").json()["datasets"])
    store.close()


def test_public_catalog_is_explicit_and_direct_access_is_checked(monkeypatch):
    store = RobotReadySQLiteStore()
    for key in ("shared", "private"):
        store.save_dataset(fixture(key))
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    monkeypatch.delenv("ROBOTREADY_PUBLIC_DATASETS", raising=False)
    with TestClient(create_app(store=store)) as client:
        assert "shared" not in client.get("/health").json()["datasets_available"]
        assert client.get("/v1/dataset?dataset_id=shared").status_code == 404
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DATASETS", "shared")
    with TestClient(create_app(store=store)) as client:
        assert client.get("/v1/dataset?dataset_id=shared").status_code == 200
        assert "private" not in client.get("/v1/datasets").text
        assert "private" not in client.get("/health").text
        for path in ("dataset", "segments", "matrix", "area"):
            assert client.get("/v1/"+path, params={"dataset_id":"private", **(
                dict(west=0, east=1, south=0, north=1) if path.startswith("area") else {})}).status_code == 404
        assert client.post("/v1/routes", json=dict(dataset_id="private", profile_id="narrow_robot_v1",
                            start_node="N_HUB",end_node="N_DEST_A")).status_code == 404
    store.close()


def test_default_demo_does_not_open_configured_db(monkeypatch, tmp_path):
    path = tmp_path / "should-not-be-created.sqlite"
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO", "1")
    monkeypatch.setenv("ROBOTREADY_DB_PATH", str(path))
    monkeypatch.delenv("ROBOTREADY_PUBLIC_DATASETS", raising=False)
    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200
    assert not path.exists()
