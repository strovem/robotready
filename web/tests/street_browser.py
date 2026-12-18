"""Exercise a packaged regional street layer and the optional raster fallback."""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from time import sleep

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]


def exercise(page, url, width):
    remote = []
    errors = []
    successful = []
    offline = False

    def tiles(route):
        remote.append(route.request.url)
        if offline:
            route.abort()
        else:
            route.fulfill(content_type="image/svg+xml",
                          body='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>')

    page.route("https://tile.openstreetmap.org/**", tiles)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda r: successful.append(r.url) if r.ok else None)
    page.goto(url)
    if width < 760:
        page.click("#show")
    page.click("#metro")
    expect(page.locator("#street-status")).to_contain_text("Çevrimdışı OSM")
    if width < 760:
        page.click("#show")
    page.click("#pilot")
    expect(page.locator("#scope")).to_contain_text("2.839")
    if width < 760:
        page.click("#show")
    page.click("#inventory-fit")
    expect(page.locator("#inventory-stats")).to_contain_text("520 konum")
    expect(page.locator(".file-cluster").first).to_be_visible()
    expect(page.locator("#street-status")).to_contain_text("Sokaklar görünür")
    page.locator(".file-cluster").first.click()
    expect(page.locator(".file-cluster")).to_have_count(0)
    expect(page.locator("#street-status")).to_contain_text("Sokaklar görünür")
    assert any("/atlas/streets/20-" in x for x in successful)
    # Outside all three pilots. Check actual local canvas paint beneath the marker layer.
    page.wait_for_function("""() => {
        const c = document.querySelector('.leaflet-tile-pane canvas');
        return c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3 && v>150)
    }""", timeout=6000)
    assert not remote
    if width < 760:
        page.click("#show")
    page.check("#online")
    expect(page.locator(".leaflet-tile-loaded").first).to_be_attached()
    assert remote
    page.uncheck("#online")
    expect(page.locator("#street-status")).to_contain_text("Çevrimdışı OSM")
    offline = True
    page.locator("#online").click()
    # Reopening the same viewport may reuse decoded images. Request a fresh level.
    if page.locator("#online").is_checked():
        if width < 760:
            page.click("#hide")
        page.click("#minus")
    expect(page.locator("#street-status")).to_contain_text("Yerel görünüme dönüldü")
    expect(page.locator("#online")).not_to_be_checked()
    expect(page.locator("#scope")).to_contain_text("2.839")
    assert not errors, errors
    print(width, "local streets and mocked raster checks passed")


def main(root):
    # Synthetic positions west of the existing packs.
    for k in range(520):
        (root / f"{39.788+(k%20)*0.0004:.6f}_{30.470+(k//20)*0.0005:.6f}.jpg").touch()
    proc = subprocess.Popen([os.getenv("BACKEND_PYTHON", sys.executable), "-m", "robotready.coverage",
        "--source", str(root), "--filename-order", "lat-lon"], cwd=ROOT / "backend",
        stdout=subprocess.PIPE, text=True, env=dict(os.environ, ROBOTREADY_PUBLIC_DEMO="0"))
    try:
        url = next(m[0] for line in proc.stdout if (m := re.search(r"http://127.0.0.1:\d+/", line)))
        for _ in range(50):
            try:
                with urlopen(url, timeout=2):
                    break
            except OSError:
                sleep(0.1)
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            for width in (1440, 390):
                page = browser.new_page(viewport={"width": width, "height": 850})
                exercise(page, url, width)
                page.close()
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=15)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        main(Path(tmp))
