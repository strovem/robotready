from io import BytesIO
from PIL import Image
from PIL.TiffImagePlugin import IFDRational
from fastapi.testclient import TestClient
from robotready.api.app import create_app
from robotready.providers.geo.atlas import load_city
from robotready.providers.geo.area import AreaIndex
from robotready.providers.geo.photo import nearby

KEY = "osm_city_eskisehir"
API = "/v1/map/photo-nearby?dataset_id=" + KEY


def photo(gps=True):
    data = BytesIO()
    exif = Image.Exif()
    if gps:
        exif[34853] = {1:"N", 2:tuple(map(IFDRational, (39,46,40.5372))),
                       3:"E", 4:tuple(map(IFDRational, (30,30,51.372)))}
    Image.new("RGB", (64,64)).save(data, "JPEG", exif=exif)
    return {"file":("private.jpg",data.getvalue(),"image/jpeg")}


def test_camera_never_auto_assigns_or_returns_exif():
    with TestClient(create_app()) as c:
        missing = c.post(API,files=photo(False)).json()
        assert not missing["location_available"] and missing["candidates"] == []
        result = c.post(API,files=photo()).json()
        assert result["location_available"] and not result["assigned"]
        assert result["count"] > 1
        assert set(result)=={"location_available","assigned","radius_m","count","candidates"}
        d = [e["distance_m"] for e in result["candidates"]]
        assert d == sorted(d) and max(d)<=25
        assert c.post(API,files={"file":("broken.jpg",b"bad")}).status_code==422


def test_archive_reproduces_nearby_and_stays_non_metric():
    with TestClient(create_app()) as c:
        rows=c.get("/v1/map/photo-archive",params={"dataset_id":KEY}).json()
        assert len(rows)==9
        index=AreaIndex(load_city(KEY))
        for row in rows:
            assert row["nearby"]==nearby(index,row["lon"],row["lat"])
            assert not row["nearby"]["assigned"]
            assert row["vision"]["revision"] and row["license"]
            assert "overlay_png" not in row["vision"]
        assert max(r["nearby"]["count"] for r in rows)>10
        assert c.get("/v1/map/photo-archive?dataset_id=../").status_code==404


def test_demo_disallows_private_photo_matching(monkeypatch):
    monkeypatch.setenv("ROBOTREADY_PUBLIC_DEMO","1")
    with TestClient(create_app()) as c:
        assert c.post(API,files=photo()).status_code==403
