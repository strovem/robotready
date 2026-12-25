"""Filename-only inventory smoke test, using empty synthetic files outside the repository."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from time import sleep

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]


def make_synthetic_streets(folder: Path):
    cells = ["20-609-795", "20-610-795"]
    (folder / "index.json").write_text(json.dumps(dict(version=1, cells=cells, source_sha256="b" * 64)))
    lines = [
        ["10-0", 1, "Single St", [[39.77, 30.47], [39.77, 30.53]]],
        ["20-0", 1, "Multi A", [[39.78, 30.47], [39.78, 30.53]]],
        ["21-0", 0, "Multi B", [[39.7802, 30.47], [39.7802, 30.53]]],
    ]
    for cell in cells:
        (folder / (cell + ".json")).write_text(json.dumps(lines))
    return folder


def check(root, streets=False, streets_dir=None, sample_budget=None):
    for p in root.iterdir():
        if p.is_file():
            p.unlink()
    base_names = (
        "39.800000_30.530000.jpg",
        "39.800000_30.530200.jpg",
        "39.800000_30.530200_copy.png",
        "unknown.JPG",
        "partial.jpg.part",
    )
    extra_sample_names = (
        "39.770000_30.510000.jpg",  # inside:single (central)
        "39.780100_30.510000.jpg",  # inside:multiple (central)
        "39.770000_30.480000.jpg",  # inside:single (Sazova)
        "39.780100_30.480000.jpg",  # outside:multiple
    ) if sample_budget is not None else ()
    for name in (*base_names, *extra_sample_names):
        (root / name).touch()
    expected_files = 4 + len(extra_sample_names)
    expected_unique = 2 + len(extra_sample_names)
    cmd = [
        os.getenv("BACKEND_PYTHON", sys.executable), "-m", "robotready.coverage",
        "--source", str(root), "--filename-order", "lat-lon",
    ]
    if streets:
        cmd.append("--streets")
        if streets_dir is not None:
            cmd.extend(["--streets-dir", str(streets_dir)])
    if sample_budget is not None:
        cmd.extend(["--sample", str(sample_budget)])
    server = subprocess.Popen(cmd, cwd=ROOT / "backend", stdout=subprocess.PIPE, text=True,
                              env=dict(os.environ, ROBOTREADY_PUBLIC_DEMO="0"))
    try:
        url = next(m[0] for line in server.stdout if (m := re.search(r"http://127.0.0.1:\d+/", line)))
        for _ in range(50):
            try:
                with urlopen(url, timeout=2):
                    break
            except OSError:
                sleep(0.1)
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            for w in (1440, 390):
                page = browser.new_page(viewport={"width": w, "height": 844})
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(url)
                if w < 760:
                    page.click("#show")
                page.click("#inventory-fit")
                expect(page.locator("#inventory-stats")).to_contain_text(
                    f"{expected_files} dosya · {expected_unique} konum · 1 tekrarlı koordinat · 1 okunamayan ad")
                # Click a rendered pink pin on the Leaflet overlay canvas that is not covered by a label button.
                pin = page.wait_for_function("""() => {
                    const canvas = document.querySelector('.leaflet-overlay-pane canvas');
                    if (!canvas) return false;
                    const {width, height} = canvas;
                    const rgba = canvas.getContext('2d').getImageData(0, 0, width, height).data;
                    const box = canvas.getBoundingClientRect();
                    for (let i = 0; i < rgba.length; i += 4) {
                        if (Math.abs(rgba[i]-189) < 5 && Math.abs(rgba[i+1]-52) < 5 &&
                            Math.abs(rgba[i+2]-136) < 5 && rgba[i+3] > 215) {
                            const x = box.left + ((i / 4) % width) * box.width / width;
                            const y = box.top + Math.floor(i / 4 / width) * box.height / height + 4;
                            const top = document.elementFromPoint(x, y);
                            if (top && (top === canvas || top.id === 'map')) return [x, y];
                        }
                    }
                    return false;
                }""", polling=200, timeout=5000).json_value()
                page.mouse.click(*pin)
                expect(page.locator("#title")).to_have_text("Yakın çekim adayları")
                page.click("#close")
                if w < 760:
                    page.click("#show")
                page.click("#inventory-list")
                expect(page.locator("#report button")).to_have_count(expected_unique)
                if sample_budget is None:
                    page.locator("#report button").first.click()
                    expect(page.locator("#title")).to_have_text("Yakın çekim adayları")
                    expect(page.locator("#report button")).to_contain_text("17,")
                    page.get_by_label("Arama yarıçapı").select_option("15")
                    expect(page.locator("#report")).to_contain_text("başka konum bulunamadı")
                    page.get_by_label("Arama yarıçapı").select_option("75")
                    before = page.locator("#report p").first.inner_text()
                    page.locator("#report button").click()
                    expect(page.locator("#report p").first).not_to_have_text(before)
                page.click("#close")
                if w < 760:
                    page.click("#show")
                page.click("#pilot-coverage summary")
                expect(page.locator("#pilot-totals")).to_contain_text(
                    f"{3 if sample_budget is not None else 2} pilot dışında")
                expect(page.locator("#pilot-gap")).to_contain_text("2 konum")
                with page.expect_response(lambda r: "/v1/local/coverage?west=" in r.url) as response:
                    page.click("#pilot-gap")
                assert response.value.ok
                if w < 760:
                    page.click("#show")
                if streets:
                    options = page.locator("#street-filter option:enabled")
                    expect(options.first).to_have_text(f"Tümü · {expected_unique}")
                    key = options.nth(1).get_attribute("value")
                    with page.expect_response(lambda r: "street=" + key in r.url) as filtered:
                        page.select_option("#street-filter", key)
                    assert filtered.value.ok
                    assert all(p["street"] == key for p in filtered.value.json()["points"])
                    if w < 760:
                        page.click("#show")
                    expect(page.locator("#street-summary")).to_contain_text("görünür")
                    with page.expect_download() as event:
                        page.click("#street-export")
                    data = json.loads(event.value.path().read_text())
                    assert data["schema"] == "street-coverage-v1" and data["locations"] == expected_unique
                    assert not data["pixels_read"] and not data["routing_evidence"]
                    assert sum(row["count"] for row in data["groups"].values()) == expected_unique
                    assert all(set(row) == {"count", "outside"} for row in data["groups"].values())
                    assert "39.8" not in str(data) and "30.53" not in str(data)
                    with page.expect_response(lambda r: "/v1/local/coverage?" in r.url and "street=all" in r.url) as fit_resp:
                        page.click("#inventory-fit")
                    assert fit_resp.value.ok
                    if w < 760:
                        expect(page.locator("#filters")).to_be_hidden()
                        page.click("#show")
                    expect(page.locator("#street-summary")).to_contain_text(f"{expected_unique} görünür")
                else:
                    expect(page.locator("#street-audit")).to_be_hidden()

                if sample_budget is not None:
                    expect(page.locator("#sample-plan")).to_be_visible()
                    expect(page.locator("#sample-summary")).to_contain_text(f"{sample_budget} / {sample_budget} seçili")
                    expect(page.locator("#sample-reset")).to_be_hidden()
                    with page.expect_response(lambda r: "/v1/local/coverage?" in r.url and "sampled=true" in r.url) as s_resp:
                        page.check("#sample-only")
                    assert s_resp.value.ok
                    s_points = s_resp.value.json()["points"]
                    assert sum(pt["locations"] for pt in s_points) == sample_budget
                    assert all(pt.get("sampled") is True for pt in s_points)
                    if w < 760:
                        page.click("#show")
                    expect(page.locator("#sample-summary")).to_contain_text(f"{sample_budget} görünür")
                    expect(page.locator("#sample-reset")).to_be_visible()
                    with page.expect_response(lambda r: "/v1/local/coverage?" in r.url and "sampled=true" not in r.url) as r_resp:
                        page.click("#sample-reset")
                    assert r_resp.value.ok
                    if w < 760:
                        page.click("#show")
                    expect(page.locator("#sample-summary")).to_contain_text(f"{expected_unique} görünür")
                    expect(page.locator("#sample-only")).not_to_be_checked()
                    expect(page.locator("#sample-reset")).to_be_hidden()
                    with page.expect_response(lambda r: "/v1/local/coverage?" in r.url and "sampled=true" in r.url):
                        page.check("#sample-only")
                    if w < 760:
                        page.click("#show")
                    with page.expect_response(lambda r: "/v1/local/coverage?" in r.url and "street=all" in r.url and "sampled=true" not in r.url) as fit_resp2:
                        page.click("#inventory-fit")
                    assert fit_resp2.value.ok
                    if w < 760:
                        expect(page.locator("#filters")).to_be_hidden()
                        page.click("#show")
                    expect(page.locator("#sample-only")).not_to_be_checked()
                    expect(page.locator("#street-filter")).to_have_value("all")
                    with page.expect_download() as s_dl:
                        page.click("#sample-export")
                    s_data = json.loads(s_dl.value.path().read_text())
                    assert s_data["schema"] == "sample-plan-v1"
                    assert s_data["method"] == "stratified-grid-v1"
                    assert s_data["seed"] == "robotready-sample-v1"
                    assert s_data["selected"] == sample_budget
                    assert s_data["locations"] == expected_unique
                    assert s_data["pixels_read"] is False and s_data["queued_for_ai"] is False
                    assert s_data["direct_city_projection_valid"] is False
                    assert s_data["equal_area_cells"] is False
                    assert "bounds" not in s_data
                    for leaked in ("39.8", "30.53", "39.77", "30.51", str(root)):
                        assert leaked not in str(s_data)
                else:
                    expect(page.locator("#sample-plan")).to_be_hidden()

                page.uncheck("#inventory-on")
                expect(page.locator("#sample-plan")).to_be_hidden()
                expect(page.locator("#street-audit")).to_be_hidden()
                expect(page.locator("#pilot-coverage")).to_be_hidden()
                expect(page.locator("#inventory-list")).to_be_hidden()
                assert not errors, errors
                page.close()
                mode = f"sample={sample_budget}" if sample_budget is not None else f"streets={streets}"
                print(w, f"filename inventory ({mode}) checks passed")
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=15)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as streets_tmp:
        root = Path(tmp)
        check(root)
        regional = ROOT / "web/dist/assets/atlas/streets/index.json"
        s_dir = None if regional.is_file() else make_synthetic_streets(Path(streets_tmp))
        check(root, streets=True, streets_dir=s_dir)
        check(root, streets=True, streets_dir=s_dir, sample_budget=3)
