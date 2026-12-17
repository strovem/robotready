"""Exercise a local Uvicorn instance after building the web app."""
import os
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page()
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    url = os.getenv("STUDIO_TEST_URL", "http://127.0.0.1:8765/").rstrip("/")
    page.goto(url + "/studio")
    find = page.locator
    expect(find("#segment-table-body tr")).to_have_count(11)
    page.click("#evaluation summary")
    expect(find("#evaluation-results caption")).to_contain_text("311 etiketli")
    expect(find("#evaluation-results tbody tr")).to_have_count(2)
    page.select_option("#evaluation-class", "road")
    expect(find("#evaluation-results caption")).to_contain_text("407 etiketli")
    page.click("#evaluation summary")
    page.check("#coverage")
    page.click("[data-move=in]")
    expect(find("#graph-container svg")).to_have_attribute("viewBox", "190 115 380 230")
    page.click("[data-move=reset]")
    page.click("#matrix")
    expect(find("#matrix-result tr")).to_have_count(12)
    page.click("#review")
    expect(find("#review-result")).to_contain_text("Ağırlık")
    page.click("#plan-route-btn")
    expect(find("#route-result-box")).to_contain_text("454.0")
    page.click("#diagnose")
    expect(find("#diagnose-result")).to_contain_text("Katı kurallara uyan bağlantı var")
    page.click("#scenario > summary")
    page.fill("#energy", "10")
    page.click("#alternatives")
    expect(find("#scenario-result")).to_contain_text("4.54 Wh")
    expect(find("#scenario-result")).to_contain_text("Enerji bütçesi bilinmiyor")
    page.click("#battery-scenario summary")
    page.fill("#charge", "80")
    page.fill("#reserve", "90")
    page.click("#alternatives")
    expect(find("#scenario-result")).to_contain_text("Rezerv başlangıç şarjını aşamaz")
    page.fill("#reserve", "20")
    page.fill("#high-rate", "15")
    page.click("#alternatives")
    find("#scenario-result button").first.click()
    expect(find(".is-route").first).to_be_visible()
    page.select_option("#ranking", "distance")
    page.fill("#uncertainty-penalty", "1")
    page.click("#alternatives")
    expect(find("#scenario-result")).to_contain_text("Belirsiz kesim")
    with page.expect_download() as comparison:
        page.click("#download-comparison")
    data = json.loads(comparison.value.path().read_bytes())
    assert data["report"]["ranking"] == "distance"
    assert data["report"]["uncertainty_penalty"] == 1
    assert data["report"]["shortest_eligible_m"] > 0
    page.click("#whatif")
    expect(find("#scenario-result")).to_contain_text("Sonra")
    page.click("#audits")
    expect(find("#scenario-result")).to_contain_text("narrow_robot_v1")
    for link in ("#report", "#geojson"):
        with page.expect_download() as result:
            page.click(link)
        assert result.value.path().stat().st_size > 100
    page.select_option("#end-node-select", "N_ISLAND_2")
    page.click("#plan-route-btn")
    expect(find("#route-result-box")).to_contain_text("NO_PATH")
    page.click("#diagnose")
    expect(find("#diagnose-result")).to_contain_text("bu yönde bağlantı yok")
    page.click("details:has(#profile-editor) summary")
    page.fill("#profile-editor [name=name]", "Browser fixture")
    page.check("#profile-editor [name=require_surface_rating]")
    page.fill("#profile-editor [name=minimum_surface_rating]", "1")
    page.fill("#profile-editor [name=battery_wh]", "10")
    page.click("#profile-editor button")
    expect(find("#profile-summary")).to_contain_text("Zorunlu · en az 1/100")
    expect(find("#profile-summary")).to_contain_text("Browser fixture")
    page.select_option("#end-node-select", "N_DEST_A")
    page.click("#alternatives")
    expect(find("#scenario-result")).to_contain_text("Yüksek tüketimde bütçe aşılır")
    with page.expect_download() as saved:
        page.click("#download-profile")
    content = json.loads(saved.value.path().read_bytes())
    assert content["battery_wh"] == 10 and content["require_surface_rating"]
    content.update(id="restored", name="Restored profile")
    page.set_input_files("#restore-profile", {"name":"profile.json","mimeType":"application/json",
                                              "buffer":json.dumps(content).encode()})
    page.click("#restore-button")
    expect(find("#profile-summary")).to_contain_text("Restored profile")
    sample = Path(__file__).resolve().parents[2] / "data/vision_samples/picsum_17_footpath.jpg"
    if os.getenv("NO_MODELS"):
        expect(find("#vision-mode-select")).to_have_value("mock")
        expect(find("#vision-status-box")).to_contain_text("Yalnızca simülasyon")
    if os.getenv("REAL_VISION"):
        page.select_option("#dataset-select", "geojson_sample_micro_v1")
        expect(find("#segment-detail-panel")).to_contain_text("GJ_01")
        page.set_input_files("#vision-file-input", sample)
        for mode in ["real", "depth", "detector", "combined"]:
            page.select_option("#vision-mode-select", mode)
            page.click("#vision-analyze-btn")
            expect(find("#vision-result-box img").first).to_be_visible(timeout=30000)
            if mode == "combined":
                expect(find("#vision-result-box img")).to_have_count(3)
                expect(find("#vision-result-box")).to_contain_text("3/3 model")
                expect(find("#vision-result-box")).to_contain_text("Nesne kutusundaki yüzey payları")
            expect(find("#vision-result-box")).to_contain_text("GERÇEK MODEL")
            page.click("#vision-result-box button")
            expect(find("#vision-result-box")).to_contain_text("Katı senaryo")
    page.click("#import-panel summary")
    for key in ["name", "license_id", "attribution"]:
        page.fill(f"#geo-import [name={key}]", "CC0 shared example")
    page.set_input_files("#geo-import [name=file]", sample.parents[1] / "geo_samples/sample_pedestrian_micro_network.geojson")
    page.click("#geo-import button")
    expect(find("#provenance-banner")).to_contain_text("CC0 shared example")
    page.set_viewport_size({"width":390, "height":844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.reload()
    expect(find("#dataset-select")).to_have_value("synthetic_urban_grid_v0_1")
    expect(find("#segment-table-body tr")).to_have_count(11)
    from map_first import exercise
    page.set_viewport_size({"width":1440, "height":900})
    exercise(page, url)
    assert not errors, errors
    browser.close()
    print("Studio browser checks passed")
