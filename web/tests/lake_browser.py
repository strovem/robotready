"""Exercise the local CLI and real map via Playwright in a temporary, authorized lake."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
PYTHON = os.getenv("BACKEND_PYTHON", sys.executable)


def check(tmp):
    root = tmp / "source"
    root.mkdir()
    env = dict(os.environ, ROBOTREADY_LAKE=str(tmp / "lake"), ROBOTREADY_LOCAL_PREVIEW="1",
               ROBOTREADY_PUBLIC_DEMO="0")
    real = os.getenv("REAL_VISION") == "1"
    pano = not real and os.getenv("TEST_PANORAMA") == "1"
    count = 9 if real else (1 if pano else 100)
    subprocess.run([PYTHON, "-c", "import sys; from pathlib import Path; from benchmark_lake import fixtures; "
                    "fixtures(Path(sys.argv[1]), int(sys.argv[2]))",
                    str(root), str(count)], cwd=ROOT / "scripts", check=True)

    if pano:
        subprocess.run([PYTHON, "-c", "from PIL import Image; Image.new('RGB',(1024,512)).save('0.png')"],
                       cwd=root, check=True)
        (root / "coordinates.jsonl").rename(root / "unused.txt")
        (root / "0.png").rename(root / "39.7777717_30.5149659.png")

    def cli(action, *args):
        return subprocess.check_output([PYTHON, "-m", "robotready.lake", action,
            "--source", str(root), "--mode", "research" if real else "off", *(["--overlays"] if real else []), *(["--panorama", "--filename-order", "lat-lon"] if pano else []), *args],
            cwd=ROOT / "backend", env=env, text=True).splitlines()

    cli("scan")
    assert json.loads(cli("run")[-1])["states"] == {"done": count}
    if real:
        report = json.loads(cli("sidewalks")[-1])
        assert report["indexed"] == 0
        assert report["camera_records"]["indexed"] == count
        print("Sidewalk layer before test link", report["camera_records"], flush=True)
        assert json.loads(cli("semantic")[-1])["processed"] == count
        assert json.loads(cli("priorities")[-1])["items"]
    if pano:
        cli("sidewalk-review", "--image", "1", "--yaw", "180", "--finding", "visible")
        assert json.loads(cli("sidewalks")[-1])["camera_records"]["in_layer"] == 1
    # Exercise a candidate selection in a disposable lake. This is not ground truth.
    first = next(row for row in map(json.loads, cli("candidates")[:-1]) if json.loads(row["candidates"]))
    seg = json.loads(first["candidates"])[0]["segment_id"]
    cli("review", "--image", str(first["image"]), "--segment", seg, "--cue", "obstacle")
    proc = subprocess.Popen([PYTHON, "-m", "robotready.local"], cwd=ROOT / "backend", env=env,
                            stdout=subprocess.PIPE, text=True)
    try:
        url = next(m[0] for line in proc.stdout if (m := re.search(r"http://127.0.0.1:\d+/", line)))
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            for width in [1440, 390]:
                page = browser.new_page(viewport={"width":width, "height":900})
                page.set_default_timeout(10000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                start = time.perf_counter()
                page.click(".pilot span")
                expect(page.locator("#scope")).to_contain_text("2.839")
                print(width, "pilot seconds", round(time.perf_counter()-start, 3), flush=True)
                if not page.locator("#lake-on").is_visible():
                    page.click("#show")
                page.check("#lake-on")
                if real:
                    page.select_option("#lake-layer", "sidewalks")
                    expect(page.locator("#lake-info")).to_contain_text("Turkuaz")
                    page.click("#lake-list")
                    expect(page.locator("#report")).not_to_contain_text("Elle eşleştirildi")
                    page.locator("#report button").first.click()
                    expect(page.locator("#sidewalk-cues")).to_contain_text("SegFormer")
                    expect(page.locator("#sidewalk-cues")).to_contain_text("Kalibre edilmedi")
                    page.click("#close")
                    if not page.locator("#lake-layer").is_visible():
                        page.click("#show")
                    page.select_option("#lake-layer", "cameras")
                page.click("#lake-list")
                buttons = page.locator("#report button")
                buttons.filter(has_text="Elle eşleştirildi").first.click()
                page.wait_for_function('document.querySelector("#report img")?.naturalWidth > 0')
                if pano:
                    page.select_option("#panorama-angle", "180")
                    page.wait_for_function('document.querySelector("#report img")?.naturalWidth === 240')
                    expect(page.locator("#panorama-angle")).to_have_value("180")
                    expect(page.locator("#sidewalk-cues")).to_contain_text("İnsan incelemesi · Görünüyor")
                    expect(page.locator("#location-reasons")).to_contain_text("360°")
                if real:
                    expect(page.locator("#report")).to_contain_text("Xenova/yolos-tiny")
                    expect(page.locator("#report")).to_contain_text("Yeni inceleme")
                    original = page.locator("#report img").get_attribute("src")
                    for layer in ["real", "detector"]:
                        page.select_option("#camera-layer", layer)
                        page.wait_for_function("""key => document.querySelector('#camera-layer')?.value === key &&
                            document.querySelector('#report img')?.naturalWidth > 0""", arg=layer)
                        assert page.locator("#report img").get_attribute("src") != original
                    expect(page.locator("#location-reasons")).to_contain_text("GPS hata payı bilinmiyor")
                else:
                    expect(page.locator("#report")).to_contain_text("İlişkili kesim")
                    expect(page.locator("#location-reasons")).to_contain_text(
                        "GPS hata payı bilinmiyor" if pano else "Birden fazla kesim")
                buttons.filter(has_text=seg).first.click()
                expect(page.locator("#report")).to_contain_text("Veri güveni")
                expect(page.locator("#report")).to_contain_text("Yerel gözlemler")
                expect(page.locator("#review-limits")).to_contain_text("0.75 m")
                if width == 1440:
                    page.select_option("#profile", "wider_robot_v1")
                    expect(page.locator("#review-limits")).to_contain_text("1.1 m")
                    expect(page.locator("#report")).to_contain_text("Engel çevresindeki açıklığı ölçün")
                assert not errors, errors
                page.close()
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=15)


with tempfile.TemporaryDirectory() as tmp:
    check(Path(tmp))
