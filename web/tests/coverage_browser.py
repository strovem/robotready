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


def check(root, streets=False):
    for name in ("39.800000_30.530000.jpg", "39.800000_30.530200.jpg",
                 "39.800000_30.530200_copy.png", "unknown.JPG", "partial.jpg.part"):
        (root / name).touch()
    server = subprocess.Popen([
        os.getenv("BACKEND_PYTHON", sys.executable), "-m", "robotready.coverage",
        "--source", str(root), "--filename-order", "lat-lon", *(["--streets"] if streets else [])],
        cwd=ROOT / "backend", stdout=subprocess.PIPE, text=True,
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
                    "4 dosya · 2 konum · 1 tekrarlı koordinat · 1 okunamayan ad")
                # Click a rendered pink pin on the Leaflet overlay canvas.
                pin = page.wait_for_function("""() => {
                    const canvas = document.querySelector('.leaflet-overlay-pane canvas');
                    if (!canvas) return false;
                    const {width, height} = canvas;
                    const rgba = canvas.getContext('2d').getImageData(0, 0, width, height).data;
                    const box = canvas.getBoundingClientRect();
                    for (let i = 0; i < rgba.length; i += 4) {
                        if (Math.abs(rgba[i]-189) < 5 && Math.abs(rgba[i+1]-52) < 5 &&
                            Math.abs(rgba[i+2]-136) < 5 && rgba[i+3] > 215) {
                            return [box.left + ((i / 4) % width) * box.width / width,
                                    box.top + Math.floor(i / 4 / width) * box.height / height + 4];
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
                expect(page.locator("#report button")).to_have_count(2)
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
                expect(page.locator("#pilot-totals")).to_contain_text("2 pilot dışında")
                expect(page.locator("#pilot-gap")).to_contain_text("2 konum")
                with page.expect_response(lambda r: "/v1/local/coverage?west=" in r.url) as response:
                    page.click("#pilot-gap")
                assert response.value.ok
                if w < 760:
                    page.click("#show")
                if streets:
                    options = page.locator("#street-filter option:enabled")
                    expect(options.first).to_have_text("Tümü · 2")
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
                    assert data["schema"] == "street-coverage-v1" and data["locations"] == 2
                    assert not data["pixels_read"] and not data["routing_evidence"]
                    assert sum(row["count"] for row in data["groups"].values()) == 2
                    assert all(set(row) == {"count", "outside"} for row in data["groups"].values())
                    assert "39.8" not in str(data) and "30.53" not in str(data)
                else:
                    expect(page.locator("#street-audit")).to_be_hidden()
                page.uncheck("#inventory-on")
                expect(page.locator("#street-audit")).to_be_hidden()
                expect(page.locator("#pilot-coverage")).to_be_hidden()
                expect(page.locator("#inventory-list")).to_be_hidden()
                assert not errors, errors
                page.close()
                print(w, "filename inventory checks passed")
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=15)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
        if (ROOT / "web/dist/assets/atlas/streets/index.json").is_file():
            check(Path(tmp), streets=True)
