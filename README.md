# RobotReady (v0.3 — M0–M7)

**RobotReady**, kentsel yaya segmentlerinin farklı tekerlekli servis/teslimat robotu profilleriyle fiziksel ve operasyonel uyumluluğunu değerlendirmek üzere tasarlanan, üretici bağımsız, kanıt-tabanlı bir karar destek prototipidir.

> [!IMPORTANT]
> Bu prototip **yalnızca teknik karar destek amaçlıdır**. İçerilen robot profilleri (`narrow_robot_v1`, `wider_robot_v1`) ve skor ağırlıkları hipotetiktir; saha ölçümü, yasal onay, operasyonel izin veya güvenlik garantisi sağlamaz. Fiziksel robot sürüşü/kontrolü kapsam dışıdır.

---

## Mimari Genel Bakış

```text
robotready/
├── AGENTS.md / MASTER_PLAN.md / DATA_CONTRACT.md / TASKS.md / PROJECT_STATE.md
├── DECISIONS.md / ERRORS.md          # Otonom mimari karar ve hata/çözüm kayıtları
├── .env.example / .gitignore
├── backend/
│   ├── pyproject.toml                # Python 3.11+ paket & test yapılandırması
│   ├── requirements.lock.txt         # Sabitlenmiş bağımlılık sürümleri
│   ├── robotready/
│   │   ├── models.py                 # Kanonik Pydantic v2 domain modelleri
│   │   ├── cli.py / __main__.py      # Çevrimdışı deterministik CLI demosu
│   │   ├── core/
│   │   │   ├── profiles.py           # İki hipotetik robot profili
│   │   │   ├── score.py              # Saf deterministik skorlayıcı (M1)
│   │   │   ├── route.py              # Strict NetworkX Dijkstra rota çözücü (M1)
│   │   │   ├── calibration.py        # Yer gerçeği kalibrasyon & ağırlık duyarlılık analizi (M6)
│   │   │   ├── whatif.py             # Simüle edilmiş müdahale / iyileştirme planlayıcı (M7)
│   │   │   └── pareto.py             # K-en kısa Pareto alternatif rotalar & profil matrisi (M7)
│   │   ├── providers/
│   │   │   ├── geo/
│   │   │   │   ├── synthetic.py      # 10 düğüm, 11 segment sentetik test ağı
│   │   │   │   ├── geometry.py       # WGS84 CRS doğrulama & haversine metrik mesafe
│   │   │   │   ├── geojson_importer.py
│   │   │   │   ├── osm_importer.py   # Politika uyumlu mikro-OSM içe aktarıcı (ODbL-1.0)
│   │   │   │   └── exporter.py       # WGS84 GeoJSON & Markdown denetim raporu dışa aktarıcı (M7)
│   │   │   ├── terrain.py            # Ölçek kısıtlı arazi/eğim/basamak adaptörü (M6)
│   │   │   ├── network.py            # Kanıt-tabanlı bağlantı gözlem adaptörü (M6)
│   │   │   ├── storage/
│   │   │   │   └── sqlite_store.py   # SQLite yerel veri & rota denetim deposu (M6)
│   │   │   └── vision/
│   │   │       ├── base.py           # Yükleme sınırları (<=5MB) & kanıt sözleşmesi
│   │   │       ├── mock_provider.py  # Açıkça etiketli test mock sağlayıcısı
│   │   │       ├── segformer_onnx.py # CPU SegFormer-B0 ONNX çıkarım sağlayıcısı
│   │   │       └── setup_model.py    # 4.4 MB ONNX ağırlık + 5 görsel değerlendirme betiği
│   │   └── api/
│   │       └── app.py                # FastAPI HTTP uç noktaları + statik dashboard + M6–M7 API
│   └── tests/                        # 81 otomatik backend testi
├── web/                              # Tip güvenli TypeScript + SVG yerel geometri paneli
│   ├── package.json / tsconfig.json / scripts/build.mjs
│   ├── index.html / src/ (types.ts, api.ts, graph_renderer.ts, main.ts, styles.css)
│   └── tests/contract.test.mjs
├── data/
│   ├── synthetic/                    # Sentetik test ağı JSON
│   ├── geo_samples/                  # Küçük izinli GeoJSON örneği
│   ├── osm/                          # Sultanahmet mikro-OSM verisi (ODbL-1.0)
│   └── manifests/                    # data_manifest.json ve vision_manifest.json
└── docs/
    ├── decisions/                    # ADR-0001, ADR-0002
    └── evaluation/                   # m3_vision_evaluation.json ve sınır notları
```

---

## Kurulum ve Yerel Çalıştırma

### 1. Python Backend Kurulumu (CPU, API anahtarsız)

```bash
pip install -r backend/requirements.lock.txt
pip install --no-build-isolation --no-deps -e ./backend
```

### 2. Opsiyonel Gerçek Görüntü Modeli Kurulumu (~4.4 MB ONNX)

Model ağırlıkları ve örnek görseller Git dışında tutulur; gerçek CPU çıkarımı için bir kez çalıştırın:

```bash
cd backend && python3 -m robotready.providers.vision.setup_model
```

### 3. TypeScript Dashboard Derlemesi

```bash
cd web
npm install
npm run build
```

### 4. Tek Komutla Lokal Sunucu (API + Dashboard)

```bash
cd backend
uvicorn robotready.api.app:app --host 127.0.0.1 --port 8000
```

Ardından yerel arayüz `http://127.0.0.1:8000/` ve OpenAPI dokümanı `http://127.0.0.1:8000/docs` adresinden sunulur.

### 5. Çevrimdışı CLI Demosu

```bash
cd backend && python3 -m robotready.cli
```

---

## Otomatik Testleri Çalıştırma

```bash
# Backend test paketi (M0–M7: modeller, profiller, skor, rota, geo, vision, M6–M7 & API)
cd backend && pytest -v

# Frontend tip kontrolü, derleme ve sözleşme testleri
cd web && npm run typecheck && npm run build && npm test
```

---

## Hızlı Demo Yürüyüşü (Walkthrough)

1. **Veri Seti & Kaynak Ayrımı:** Dashboard üst bandında `SENTETİK TEST VERİSİ` (`synthetic_urban_grid_v0_1`, CC0-1.0-SYNTHETIC) veya `İÇE AKTARILAN VERİ` (`osm_sultanahmet_pedestrian_v1`, ODbL-1.0) arasında geçiş yapın.
2. **Profil Karşılaştırması:** Sentetik ağ üzerinde `N_HUB → N_DEST_A` rotasını çalıştırın:
   - `narrow_robot_v1`: `['S01', 'S02', 'S05']` (`454.0 m`, maliyet `607.37`)
   - `wider_robot_v1`: `S03`–`S06` engellendiği için `['S01', 'S02', 'S07', 'S08']` (`532.0 m`, maliyet `695.06`)
3. **Bilinmeyen / Engelli Durumlar:**
   - `S10` segmentini inceleyin: belirsizlik aralığı `[0.020, 0.036]` robot eşiğini kestiği ve genişlik `null` olduğu için `unknown` ve `score=null` görünür.
   - `N_HUB → N_ISOLATED_1` veya `N_HUB → N_ISLAND_2` rotasında `no_path` sonucunu ve hariç tutma özetini doğrulayın.
4. **OSM İçe Aktarılan Veri:** `osm_sultanahmet_pedestrian_v1` seçildiğinde etiketlerde genişlik/eğim/basamak bulunmadığı için segmentlerin dürüstçe `unknown` kaldığını ve yolun uydurulmadığını gözlemleyin.
5. **Görüntü Analizi Paneli:** `Gerçek Model` modu ile JPEG/PNG/WEBP yükleyin; ham dosya diske kaydedilmez, tespit edilen ADE20K sınıfları gösterilir ve `width_m=null`, `slope_pct=null`, `step_m=null` kalır.

---

## M7 Karar Destek, Pareto ve Dışa Aktarım Uç Noktaları

- `GET /v1/segments/{segment_id}/whatif?profile_id=...&dataset_id=...`: Girdi verisini değiştirmeden segment için minimal simüle edilmiş altyapı müdahalelerini (`SegmentRemediationPlan`) ve eksik ölçümler için `requires_field_measurement=True` bilgisini döner.
- `POST /v1/routes/whatif`: `start_node`, `end_node`, `profile_id`, `dataset_id` ve opsiyonel `target_segment_ids` üzerinden baz rota ile müdahale sonrası simüle edilmiş koridor rotasını (`CorridorImprovementReport`) karşılaştırır.
- `POST /v1/routes/alternatives`: Döngüsüz K-en kısa aday rotaları ve mesafe–skor–maliyet ödünleşimleri için Pareto cephesini (`AlternativeRoutesReport`) hesaplar.
- `GET /v1/matrix?dataset_id=...`: Tüm profiller için ağ hazırbulunuşluk özetini ve segment bazlı uyumluluk matrisini (`ProfileReadinessMatrix`) döner.
- `GET /v1/export/geojson?dataset_id=...&profile_id=...&start_node=...&end_node=...`: Kanıt kaynaklarını, `null` skorları ve seçili rota vurgusunu koruyan standart WGS84 GeoJSON `FeatureCollection` çıktısı üretir.
- `GET /v1/export/report?dataset_id=...`: `text/markdown` formatında kendi kendine yeten mühendislik denetim raporu üretir.

---

## Veri ve Model Lisans Manifesti

| Varlık | Tür | Kaynak / Revizyon | Lisans / Koşul |
| :--- | :--- | :--- | :--- |
| `synthetic_urban_grid_v0_1` | Sentetik graf | `data/synthetic/synthetic_pedestrian_network.json` | `CC0-1.0-SYNTHETIC` |
| `geojson_sample_micro_v1` | Yerel GeoJSON | `data/geo_samples/sample_pedestrian_micro_network.geojson` | `CC0-1.0` |
| `osm_sultanahmet_pedestrian_v1` | OSM API v0.6 mikro bbox | `28.9775,41.0078,28.9785,41.0086` | `ODbL-1.0` (`© OpenStreetMap contributors`) |
| `Xenova/segformer-b0-finetuned-ade-512-512` | ONNX segmentasyon (~4.4 MB) | Rev `d3e5499f` (üst: `nvidia/segformer-b0-finetuned-ade-512-512` rev `489d5cd8`) | **NVIDIA Non-Commercial Research** (ticari kullanım izni yok) |
| 5 değerlendirme görseli | Yetkili test örnekleri | `data/manifests/vision_manifest.json` | `apache-2.0`, `unsplash-license`, `ADE20K-Research-NonCommercial` |

---

## Bilinen Sınırlamalar

- **Empirik Doğrulama Yok:** Çevrimdışı testler yazılım doğruluğunu kanıtlar; saha geometrisi, kaldırım kalitesi veya görüntü modeli doğruluk/kesinlik (precision/recall) ölçümü yapılmamıştır.
- **Hipotetik Profiller, Ağırlıklar & Simüle Müdahaleler:** 25/15/15/20/15/10 yumuşak skor ağırlıkları, robot profilleri ve M7 what-if iyileştirme senaryoları deneysel/simüle edilmiş kararlardır; inşaat tasarımı veya saha ölçümü yerine geçmez.
- **Ticari Model Kısıtı:** Mevcut SegFormer-B0 ağırlıkları ticari olmayan araştırma lisansı taşır (`docs/decisions/0002-m3-vision-model-and-license-review.md`).
- **Tek Görüntüden Ölçüm Yok:** Monoküler görsellerden metrik genişlik, eğim veya basamak yüksekliği hesaplanmaz.

---

## Öncelikli MVP-Sonrası Mühendislik Backlog'u

1. **P0 — Ticari Lisanslı Görüntü Modeli Değişimi:** Ticari kullanım için Apache-2.0/MIT lisanslı segmentasyon/engel modeline geçiş ve etiketli yaya veri seti üzerinde nicel doğrulama.
2. **P0 — Saha Yer Gerçeği (Ground Truth) Kalibrasyonu:** İzinli pilot koridorda lazer/şerit metre ile ölçülen genişlik, eğim ve bordür basamağı verisiyle skor ağırlıklarının kalibrasyonu.
3. **P1 — Kalıcı Mekânsal Depolama & Dashboard Entegrasyonu:** Çoklu şehir/oturum senaryoları için kalıcılık genişletmeleri ve M7 what-if / Pareto / dışa aktarım panellerinin web arayüzüne bağlanması.
4. **P1 — Gerçek Arazi (DEM) ve Hücresel Kapsama Sağlayıcıları:** İzinli yüksek çözünürlüklü LiDAR/DEM eğim adaptörü ve saha onaylı ağ kalitesi ölçümleri.
5. **P2 — Erişilebilirlik & Yönetişim Denetimi:** Yaya önceliği, gizlilik (yüz/plaka anonimleştirme) ve belediye/regülasyon onay iş akışları.
