"""Exercise the complete local trial except the native Windows folder/rights dialogs."""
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
for i in range(6):
    Image.linear_gradient("L").resize((1024,512)).rotate(i * 20).save(
        root / f"39.77{i+3}000_30.514570.jpg")
rights = trial.Rights(source_root=str(root), source="synthetic", license="test",
                      authorization="generated chart", local_processing=True, previews=True)
trial.choose = lambda: (root, rights)
trial.main()
"""


def exercise(tmp):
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
                expect(page.locator("#lake-info")).to_contain_text("5 kamera konumu")
                if not page.locator("#lake-list").is_visible():
                    page.click("#show")
                page.click("#lake-list")
                buttons = page.locator("#report button")
                expect(buttons).to_have_count(5)
                buttons.first.click()
                expect(page.locator("#panorama-angle option")).to_have_count(7)
                for i, yaw in enumerate((0, 60, 120, 180, 240, 300, 0, 300)):
                    page.get_by_text("← Önceki açı" if i == 7 else "Sonraki açı →").click()
                    expect(page.locator("#panorama-angle")).to_have_value(str(yaw))
                    page.wait_for_function("document.querySelector('#report img')?.naturalWidth === 240")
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
