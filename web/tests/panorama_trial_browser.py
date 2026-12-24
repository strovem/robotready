"""Exercise the complete local trial except the native Windows folder/rights dialogs."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright


FIXTURE = """
import os
from pathlib import Path
from PIL import Image
from robotready import panorama_trial as trial

root = Path(os.environ["LOCALAPPDATA"]) / "synthetic"
root.mkdir()
bench = os.getenv("TEST_BENCHMARK") == "1"
# Many camera locations but six distinct charts keep real-model CI bounded.
for i in range(105 if bench else 6):
    Image.linear_gradient("L").resize((1024,512)).rotate((i % 6) * 20).save(
        root / f"39.77{3000+i*10:04d}_30.514570.jpg")
surface = bench or os.getenv("TEST_SURFACE") == "1"
rights = trial.Rights(source_root=str(root), source="synthetic", license="test",
                      authorization="generated chart", local_processing=True, previews=True, inference=surface)
trial.choose = lambda **kwargs: (root, rights)
if os.getenv("TEST_STREETS") == "1":
    import builtins, sys
    from robotready import panorama_streets
    base = root.parent / "RobotReady" / "Panorama5"
    trial.prepare(root, base, rights, surface=True, limit=100)
    root.rename(root.with_name("offline"))
    trial.prepare = lambda *a, **kw: sys.exit("Unexpected rescan")
    builtins.input = lambda _: "e"
    panorama_streets.main(notes=os.getenv("TEST_NOTES") == "1")
else:
    trial.main(surface=surface, limit=100 if bench else 5)
"""


def exercise(tmp):
    count = 100 if os.getenv("TEST_BENCHMARK") == "1" else 5
    server = subprocess.Popen([os.getenv("BACKEND_PYTHON", sys.executable), "-c", FIXTURE],
        cwd=Path(__file__).resolve().parents[2] / "backend", stdout=subprocess.PIPE, text=True,
        env=dict(os.environ, LOCALAPPDATA=tmp, ROBOTREADY_PUBLIC_DEMO="0", ROBOTREADY_DB_PATH=":memory:"))
    try:
        url = next(m[0] for line in server.stdout if (m := re.search(r"http://127.0.0.1:\d+/", line)))
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
            for width in (1365, 390):
                page = browser.new_page(viewport={"width": width, "height": 768})
                page.set_default_timeout(8000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                expect(page.locator("#lake-info")).to_contain_text(f"{count} kamera konumu")
                if not page.locator("#lake-list").is_visible():
                    page.click("#show")
                page.click("#lake-list")
                buttons = page.locator("#report button")
                expect(buttons).to_have_count(count)
                if os.getenv("TEST_STREETS") == "1":
                    buttons.filter(has_text=re.compile(r"[1-9]\d* sokak çizgisi")).first.click()
                    line = page.locator("#street-context button").first
                    line.click()
                    expect(line).to_have_attribute("aria-pressed", "true")
                    expect(page.locator(".street-context-line")).to_have_count(1)
                    expect(page.locator("#report")).to_contain_text("Pilot yaya ağı")
                    line.click()
                    expect(page.locator(".street-context-line")).to_have_count(0)
                else:
                    buttons.first.click()
                expect(page.locator("#panorama-angle option")).to_have_count(7)
                for i, yaw in enumerate((0, 60, 120, 180, 240, 300, 0, 300)):
                    page.get_by_text("← Önceki açı" if i == 7 else "Sonraki açı →").click()
                    expect(page.locator("#panorama-angle")).to_have_value(str(yaw))
                    page.wait_for_function("document.querySelector('#report img')?.naturalWidth === 240")
                if count == 100 or os.getenv("TEST_SURFACE") == "1":
                    expect(page.locator("#camera-layer option")).to_have_count(2)
                    page.select_option("#camera-layer", "real")
                    page.wait_for_function("document.querySelector('#report img')?.naturalWidth === 320")
                    expect(page.locator("#report")).to_contain_text("SegFormer".lower())
                    page.get_by_text("Sonraki açı →").click()
                    expect(page.locator("#panorama-angle")).to_have_value("0")
                    expect(page.locator("#camera-layer")).to_have_value("real")
                if os.getenv("TEST_NOTES") == "1":
                    box = page.locator("#street-review")
                    expect(box).to_be_visible()
                    expect(page.locator("#note-side")).to_be_disabled()
                    page.locator("#street-context button").first.click()
                    page.select_option("#note-decision", "visible")
                    page.select_option("#note-side", "NE")
                    box.get_by_text("Notu kaydet").click()
                    expect(box).to_contain_text("Bu açıya kaydedildi")
                    page.get_by_text("Sonraki açı →").click()
                    expect(page.locator("#panorama-angle")).to_have_value("60")
                    expect(page.locator("#note-decision")).to_have_value("")
                    page.get_by_text("← Önceki açı").click()
                    expect(page.locator("#panorama-angle")).to_have_value("0")
                    expect(page.locator("#note-side")).to_have_value("NE")
                    expect(box).to_contain_text("Kuzeydoğu")
                    box.get_by_text("Notu kaldır").click()
                    expect(box).to_contain_text("Not kaldırıldı")
                    expect(page.locator("#note-side")).to_be_disabled()
                    page.select_option("#note-decision", "uncertain")
                    box.get_by_text("Notu kaydet").click()
                    expect(box).to_contain_text("Bu açıya kaydedildi")
                    expect(box).to_contain_text("Sokak belirsiz")
                    page.get_by_text("Tüm deneme kameraları", exact=True).click()
                    expect(buttons).to_have_count(count)
                    expect(page.locator("#report")).to_contain_text("1 açı incelendi")
                    expect(page.locator("#report")).to_contain_text("Çok aday")
                    if not page.locator("#review-report").is_visible():
                        page.click("#show")
                    page.click("#review-report")
                    if width == 1365:
                        expect(page.locator("#report")).to_contain_text("Henüz karşılaştırılabilir not yok")
                    with page.expect_download() as download:
                        page.click("#review-export")
                    summary = json.loads(download.value.path().read_text())
                    assert summary["annotated"] == (1 if width == 1365 else 3)
                    if width == 1365:
                        assert summary["nearest"]["agreement"] is None
                    assert "queue" not in summary and "image" not in summary and "way" not in summary
                    page.click("#review-next")
                    expect(page.locator("#note-decision")).to_have_value("")
                    expect(page.locator("#street-context button").first).to_be_visible()
                    page.get_by_text("Rapora dön", exact=True).click()
                    expect(page.locator("#review-next")).to_be_visible()
                    page.click("#review-next")
                    page.get_by_text("Tüm deneme kameraları", exact=True).click()
                    buttons.filter(has_text=re.compile(r"[2-9] sokak çizgisi")).first.click()
                    page.select_option("#panorama-angle", "120")
                    page.select_option("#note-decision", "visible")
                    box.get_by_text("Notu kaydet").click()
                    expect(box).to_contain_text("Bu açıya kaydedildi")
                    box.get_by_text("Rapora dön").click()
                    revisit = page.locator("#street-revisit button")
                    expect(revisit).to_have_count(1)
                    expect(revisit).to_contain_text("120°")
                    with page.expect_download() as download:
                        page.click("#review-export")
                    before = json.loads(download.value.path().read_text())
                    assert "revisit" not in before and before["nearest"]["unspecified"] == 1
                    revisit.click()
                    page.get_by_role("button", name="Kaydetmeden dön", exact=True).click()
                    expect(revisit).to_have_count(1)
                    revisit.click()
                    expect(page.locator("#save-street")).to_be_disabled()
                    page.get_by_text("Aynı kameranın diğer açılarına bak").click()
                    expect(page.locator("#report details img")).to_have_count(5)
                    page.get_by_text("Aynı kameranın diğer açılarına bak").click()
                    candidates = page.locator("#street-context button")
                    assert all(" m · #" not in s for s in candidates.all_text_contents())
                    candidates.first.click()
                    expect(page.locator(".street-context-line")).to_have_count(1)
                    page.click("#save-street")
                    expect(page.locator("#review-export")).to_be_visible()
                    expect(revisit).to_have_count(0)
                    with page.expect_download() as download:
                        page.click("#review-export")
                    after = json.loads(download.value.path().read_text())
                    assert after["nearest"]["unspecified"] == 0
                    assert after["annotated"] == before["annotated"]
                    assert after["sidewalk_cue"] == before["sidewalk_cue"]
                assert not errors, errors
                page.close()
                print("Panorama trial passed", width)
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(tmp)
