# RobotReady Studio

[Geliştirici devir belgesi](docs/DEVIR_TR.md) · [Yeni oturum için başlangıç metni](docs/YENI_OTURUM_TR.txt)

**RobotReady**, kentsel yaya segmentlerinin farklı tekerlekli servis/teslimat robotu profilleriyle fiziksel ve operasyonel uyumluluğunu değerlendirmek üzere tasarlanan, üretici bağımsız, kanıt-tabanlı bir karar destek prototipidir.

> [!IMPORTANT]
> Bu prototip **yalnızca teknik karar destek amaçlıdır**. İçerilen robot profilleri (`narrow_robot_v1`, `wider_robot_v1`) ve skor ağırlıkları hipotetiktir; saha ölçümü, yasal onay, operasyonel izin veya güvenlik garantisi sağlamaz. Fiziksel robot sürüşü/kontrolü kapsam dışıdır.

## Yerel sokak görüntüleri

**Bölgesel OSM topoloji ve paralel kenar denetimi** · `python -m robotready.network_audit` ile paketleri kayıpsız birleştirip bütünlük, paralel koridor ve görüntülenen yol izolasyonunu (`network-topology-v1`) denetleyebilirsiniz. [Ayrıntılar](MAP_FIRST.md#regional-topology-audit-and-multi-pack-merge)

**Referans kümesi ve belirsizlik denetimi** · `python -m robotready.reference_eval` ile paralel sokaklar, kavşaklar ve karşı kaldırımlar için `reference-set-v1` taslağı oluşturup çekinme/hatalı atama oranlarını konumsuz olarak ölçebilirsiniz. [Kılavuz](docs/LOCAL_START_TR.md#referans-kümesi-taslağı-ve-belirsizlik-denetimi)

**Sokak seçilmemiş açılara dönme** · İnceleme raporunda mevcut notu açıp diğer yönleri karşılaştırabilirsiniz. Yalnızca emin olduğunuz sokağı kaydedin. [Önceki notları gözden geçirme](docs/LOCAL_START_TR.md#sokak-seçilmemiş-açılar)

**İnceleme raporu** · Kayıtlı yüzlük denemeyi yeni Studio paketindeki `Panorama-Incele.cmd` ile açın. Sol panelde **İnceleme raporu** üzerinden önerilen açıları inceleyip yalnızca toplu sayıları içeren JSON dosyasını indirebilirsiniz. [Raporu okuma](docs/LOCAL_START_TR.md#inceleme-raporu)

**100 panorama ile ölçüm** · Beşli AI denemesinden sonra `Panorama-100.cmd` ile aynı klasörü seçin. Uygun kayıtlar yeniden kullanılır. İşlem durursa aynı başlatıcıyla devam edin. [Ölçüm ve sonuçları okuma](docs/LOCAL_START_TR.md#100-panoramalık-yerel-ai-denemesi)

**Kayıtlı 100 kamerayı sokaklarla karşılaştırma** · Tam Studio paketindeki `Panorama-Sokak.cmd` mevcut yerel sonuçları açar. Arşivi yeniden taramaz. [Sokak adaylarını inceleme](docs/LOCAL_START_TR.md#kayıtlı-panorama-ve-sokak-adayları)

**Kamera açısına not ekleme** · `Panorama-Incele.cmd` ile mevcut yüzlük denemenin önizlemelerini açın. Sokak ve taraf belirsiz kalabilir. [Yerel inceleme kılavuzu](docs/LOCAL_START_TR.md#açı-bazında-yerel-inceleme)

**Kaldırım ve yol analizi** · Önizlemeden sonra ticari olmayan araştırmada `Panorama-AI.cmd` ile aynı klasörü seçin. Yerel AI ve türev görüntü hakları ayrıca onaylanır. [SegFormer ile beş panorama](docs/LOCAL_START_TR.md#yerel-yüzey-analizi)

**5 panorama ile yerel deneme · 16K JPEG desteği** · Tam Studio ZIP dosyasını çıkartıp `Panorama-Dene.cmd` dosyasını açın. İzinli 2:1 arşivden Eskişehir merkez pilotunda en fazla beş kamera seçilir. Haritadaki mavi noktalardan altı yöne bakabilirsiniz. Model çalışmaz. [Deneme ve veri gizliliği](docs/LOCAL_START_TR.md#panorama-denemesi)

**Pilot kapsamı** · Dosya konumlarını açarak tekil konumların kaçının analiz bölgelerinin dışında kaldığını görün. [En yoğun dış bölgeyi inceleyin](docs/LOCAL_START_TR.md#pilot-kapsamı).

**Örneklem temsil ve hata denetimi** · `Orneklem-Denetle.cmd` ile 100’lük kontrol grubunu ayırıp konumsuz temsil, çeşitlilik ve (izinliyse) başlık hata raporu alın. [Denetim kılavuzu](docs/LOCAL_START_TR.md#örneklem-temsil-ve-hata-denetimi)

**Coğrafi örneklem planı** · Çevrimdışı sokak paketi bulunan Studio’da `Arsiv-Orneklem.cmd` dosyasını açın. Fotoğrafları açmadan ve AI kuyruğuna eklemeden en fazla 1.000 konumu tabakalı olarak planlayın. [Örneklem filtresi ve konumsuz özet](docs/LOCAL_START_TR.md#coğrafi-örneklem-planı)

**Arşivin sokak kapsamı** · Çevrimdışı sokak paketi bulunan Studio’da `Arsiv-Sokak.cmd` dosyasını açın. Fotoğrafları açmadan tekil konumları 25 m içindeki OSM sokak adaylarına göre süzün. [Harita filtresi ve konumsuz özet](docs/LOCAL_START_TR.md#sokak-kapsamı)

**İndirme tamamlandıysa** · Windows’ta `Arsiv-Baslat.cmd` ile klasörü seçin. Dosya adları bir kez taranır. Terminaldeki özet farklı konumları, okunamayan adları ve pilot sınırları dışındaki konum sayısını gösterir. [Tek tarama](docs/LOCAL_START_TR.md#tek-tarama)

**İndirme sırasında** · Windows'ta `Kapsama-Baslat.cmd` dosyasını açın, panorama klasörünü seçin ve terminaldeki yerel adrese gidin. **Harita filtreleri → Tüm konumlara git** seçeneği, enlem_boylam biçimindeki dosya adlarını görüntüleri açmadan haritada gösterir. [Klasör izleme ve yakın çekim adayları](docs/LOCAL_START_TR.md#dosya-konumları).

**Kaldırım incelemesi** · Yerel kamera noktalarındaki “Eşleşmemiş kaldırım ipuçları” filtresiyle yaya ağına bağlanmamış görüntüleri bulun. [Eski arşivi yeniden analiz etmeden açma ve düzeltme adımları](docs/LOCAL_START_TR.md#kesime-bağlanmamış-kaldırım-ipuçları).

[Profil değişiminde kayıtlı gözlemler](docs/TRAVERSABILITY_MODEL.md) · [Yerel işleme ve inceleme](docs/DATA_PIPELINE.md) · [Benzerlik araması](docs/AI_PIPELINE.md) · [Test sonuçları](docs/EVALUATION.md) · [Araştırma](docs/RESEARCH.md). Yerel arşivdeki kesimi açıp robotu değiştirin. Kontrol önerileri kayıtlı gözlemlerden hesaplanır.

İlk örnek için `backend` dizininde `python -m robotready.lake preflight --source "D:/Ornek" --metadata "D:/Belge" --limit 10` komutunu kullanın. Paylaşılabilir çıktı yalnızca ön kontrol özetidir.

[Windows hızlı başlangıç](docs/LOCAL_START_TR.md) · [İzinler, envanter, kesintiden devam, disk taşıma ve özel harita katmanı](docs/FOUNDATION.md) · [Teknoloji araştırması](docs/TECHNOLOGY_RESEARCH.md). Görüntü arşivi Git dışında kalır. Haritadaki kamera noktaları robot geçiş onayı vermez.

## Türkiye haritası

**Robotları karşılaştır** · Pilotu açın, iki profili aynı kesimlerde karşılaştırın ve değişen kararları haritada inceleyin. [Cornell, RampNet, Tile2Net ve Eskişehir değerlendirmesi](docs/ROBOTABILITY_TR.md).

**Pilot dışındaki sokaklar** · Bölgesel yol altlığı içeren pakette **Eskişehir geneline git** seçeneğiyle çevrimdışı gezinin. Pembe dairelerdeki sayı farklı çekim konumlarının adedidir. Kümeye tıklayarak yakınlaşın. Robot renkleri ve rotalar seçili pilotla sınırlı kalır. Diğer şehirlerde **Çevrimiçi sokak haritası** seçeneğini açabilirsiniz. Bu seçenek görüntülenen bölgeyi ve IP adresinizi OpenStreetMap sunucusuna iletir. [Kurulum ve bölgesel veri üretimi](MAP_FIRST.md#regional-street-background).

**Street View ile ön inceleme** — Haritada bir yaya kesimine tıklayın. **Google Street View ile incele** bölümünde iki uçtan birini veya orta noktayı açın. Yalnızca bağlantıya tıkladığınızda o noktanın koordinatları Google’a iletilir. [Maps URLs](https://developers.google.com/maps/documentation/urls/get-started) için API anahtarı gerekmez.

Google en yakın panoramayı seçer. Çekim yoksa veya yanlış sokak, iç mekân ya da karşı kaldırım görünüyorsa kesimi değerlendirmeyin. Çekim tarihini ve kavşakları kontrol edin. Rampa, daralma veya park edilmiş araçlar nerede ölçüm gerekebileceğini gösterebilir. Görüntüden net genişlik, eğim veya basamak yüksekliği doğrulanamaz. Studio görüntüleri indirmez, analiz etmez ve kararları değiştirmez. [Google kullanım kuralları](https://about.google/brand-resource-center/products-and-services/geo-guidelines) uyarınca Street View ekran görüntülerini fotoğraf analizine yüklemeyin veya bunlardan harita verisi üretmeyin.

[Fotoğraf arşivi ve GPS ile kesim inceleme](PHOTO_EVIDENCE_TR.md) · Kamera konumu tek başına geçiş kanıtı sayılmaz.

[Harita araştırması ve örnek yollar](MAP_SOURCES_TR.md) · Eskişehir pilotunda **İnceleme adaylarını keşfet** düğmesiyle mor kesikli yolları inceleyin. Copernicus katmanı yalnızca yüzey yüksekliğini gösterir.

Ana sayfada **Eskişehir pilotunu aç** seçeneğini kullanın. İlçe seçimi bir merkez noktasına yaklaşır. Adres araması pilot paketindeki OSM kayıtlarıyla sınırlıdır. Haritanın sağındaki kesikli kareye basıp iki köşe seçerek analiz alanını belirleyin. Hesaba orta noktası bu alanda kalan tüm ağ kesimleri girer. Alan seçimi rotaları kısıtlamaz.

**Rota** sekmesinde haritadan iki nokta seçin veya **Örnek koridor** düğmesini kullanın. Örnek koridorda katı mod eksik kanıt nedeniyle rota bulamaz. Rota önceliğinden mesafe, model riski, kanıt eksiği veya dengeli sıralamayı seçin. Tüm kesimler doğrulanmamışsa sonuçlar aynı olabilir. Keşif modunda isteğe bağlı Wh/km değeriyle alternatifleri karşılaştırın. Örnek uçlar park içindeki gerçek OSM düğümleridir. Operasyonel bir öneri değildir.

İki hazır profil için 2.839 kesimden 61'i uyumsuz, kalan 2.778 tanesi bilinmiyor. Katmanların aynı görünmesi beklenir. Profil etkisini görmek için **Yeni** ile hipotetik bir senaryo oluşturup uyumsuz yüzeylere `asphalt` ekleyin. Gri kesimler geçilebilir sayılmaz. Görsel analiz ve eski araçlar [Laboratuvar](http://127.0.0.1:8765/studio) sayfasında da kullanılabilir.

Türkiye genel görünümü Natural Earth verilerini kullanır. Merkezler ve Eskişehir ağı [© OpenStreetMap katkıcıları](https://www.openstreetmap.org/copyright) tarafından ODbL 1.0 ile sağlanır. [Veri üretimi, lisanslar ve sınırlamalar](MAP_FIRST.md).

## Yerel çalışma ve doğrulama

Depo kökünde Python 3.12 ve Node 24 ile çalıştırın. İlk kurulum internet erişimi gerektirir. Model kurulumu isteğe bağlıdır. SegFormer ve ADE20K örneklerini yalnızca ticari olmayan araştırmada kullanın.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.lock.txt
(cd web && npm ci && npm run typecheck && npm run build && npm test)
# İsteğe bağlı, model ve test örnekleri
(cd backend && python -m robotready.providers.vision.setup_model --fixtures)
(cd backend && python -m robotready.providers.vision.setup_model --depth)
(cd backend && python -m robotready.providers.vision.setup_model --detector)
(cd backend && pytest -q)
python -m uvicorn robotready.api.app:app --app-dir backend --host 127.0.0.1 --port 8765 --no-access-log
```

[Studio](http://127.0.0.1:8765/) ve [API](http://127.0.0.1:8765/docs) aynı sunucudadır. Yalnızca SegFormer gerekiyorsa `--fixtures` yerine `--weights-only` kullanın. Seçeneksiz eski kurulum betiği kayıtlı değerlendirme dosyalarını yeniden yazar. Ağırlıklar Git ve Docker imajının dışındadır. `/v1/vision/status` yanıtındaki `reason` alanını inceleyin. Kurulum ve servis aynı model dizinini görmelidir. Model değişikliğinde servisi yeniden başlatın. Görseller yerel işlenir. Multipart kitaplığı büyük dosyalar için geçici depolama kullanabilir.

- İkinci terminalde aynı sanal ortamda `pip install playwright==1.62.0 && playwright install chromium` ve `REAL_VISION=1 python web/tests/browser.py` çalıştırın. Model kurmadıysanız REAL_VISION değişkenini kaldırın. Backend testlerinde üç modeli zorunlu kılmak için `REAL_VISION=1 pytest -q` kullanın.
- Linux üzerinde backend dizininde `python -m robotready.providers.vision.benchmark` etiket maskelerini indirir. [Ölçüm yöntemi ve lisanslar](docs/decisions/0003-vision.md). `python -m robotready.benchmark` 10 bin kenarlı sentetik zinciri ölçer.
- Profil seçimiyle erişim haritası, matris ve raporlar değişir. Özel profiller varsayılan olarak oturum belleğindedir. Tek sunucu süreci kullanın. SQLite ile profilleri, verileri ve rota geçmişini saklamak için ROBOTREADY_DB_PATH ayarlayın.
- `GET /v1/area?west=-1&south=-1&east=1&north=1` WGS84 çevreleyen dikdörtgenleri sorgular. `truncated` doğruysa alanı küçültün. Güncel veri için dışarıdan dosya değişikliğinde yeniden başlatın.
- `POST /v1/segments/S01/review` boş JSON ile temel analizi ve ±%20 duyarlılığı verir. Ek ölçümleri observations dizisinde feature, measurement ve evidence alanlarıyla gönderin. Çelişkilerde decision alanını kullanın. İnceleme geçicidir. Ağırlıkların tamamı weights ile değiştirilebilir. Görüntüden metrik ölçüm kabul edilmez.
- Alternatiflerde Wh/km girilirse düz mesafe çarpımı gösterilir. Şarj ve rezerv girilirse profildeki batarya kapasitesiyle karşılaştırılır. Yük, sıcaklık ve eğim etkisi tahmin edilmez. Pareto yalnızca üretilen adaylar arasındadır.

### Kısıtlı demo

```bash
docker build -t robotready:studio .
docker run --rm -p 127.0.0.1:8000:8000 --memory=1g --cpus=2 --read-only --tmpfs /tmp robotready:studio
```

Kurumsal TLS aracısı varsa derlemede `--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt` kullanılabilir. İmajda varsayılan ROBOTREADY_PUBLIC_DEMO=1 ayarı yükleme, geçmiş ve profil yazmayı engeller. Yalnızca paylaşılabilir veri kullanın. Yerel API kimlik doğrulaması sağlamaz. İnternete açmadan önce TLS, erişim kontrolü, istek hızı ve günlük saklama kuralları gerekir. Dağıtım yapılmadı.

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
│   └── tests/                        # otomatik backend testi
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

## Çevrimdışı komut satırı demosu

`(cd backend && python -m robotready.cli)`

## Hızlı Demo Yürüyüşü (Walkthrough)

1. **Veri Seti & Kaynak Ayrımı:** Dashboard üst bandında `SENTETİK TEST VERİSİ` (`synthetic_urban_grid_v0_1`, CC0-1.0-SYNTHETIC) veya `İÇE AKTARILAN VERİ` (`osm_sultanahmet_pedestrian_v1`, ODbL-1.0) arasında geçiş yapın.
2. **Profil Karşılaştırması:** Sentetik ağ üzerinde `N_HUB → N_DEST_A` rotasını çalıştırın:
   - `narrow_robot_v1`: `['S01', 'S02', 'S05']` (`454.0 m`, maliyet `607.37`)
   - `wider_robot_v1`: `S03`–`S06` engellendiği için `['S01', 'S02', 'S07', 'S08']` (`532.0 m`, maliyet `695.06`)
3. **Bilinmeyen / Engelli Durumlar:**
   - `S10` segmentini inceleyin: belirsizlik aralığı `[0.020, 0.036]` robot eşiğini kestiği ve genişlik `null` olduğu için `unknown` ve `score=null` görünür.
   - `N_HUB → N_ISOLATED_1` veya `N_HUB → N_ISLAND_2` rotasında `no_path` sonucunu ve hariç tutma özetini doğrulayın.
4. **OSM İçe Aktarılan Veri:** `osm_sultanahmet_pedestrian_v1` seçildiğinde etiketlerde genişlik/eğim/basamak bulunmadığı için segmentlerin dürüstçe `unknown` kaldığını ve yolun uydurulmadığını gözlemleyin.
5. **Görüntü Analizi Paneli:** `Gerçek Model` modu ile JPEG/PNG/WEBP yükleyin; ham dosya kalıcı olarak saklanmaz, tespit edilen ADE20K sınıfları gösterilir ve `width_m=null`, `slope_pct=null`, `step_m=null` kalır.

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

- İki ADE20K örneğinin ölçümleri [CPU raporunda](docs/evaluation/cpu.json) bulunuyor. Kent veya saha genellemesi yapılamaz.
- **Hipotetik Profiller, Ağırlıklar & Simüle Müdahaleler:** 25/15/15/20/15/10 yumuşak skor ağırlıkları, robot profilleri ve M7 what-if iyileştirme senaryoları deneysel/simüle edilmiş kararlardır; inşaat tasarımı veya saha ölçümü yerine geçmez.
- **Ticari Model Kısıtı:** Mevcut SegFormer-B0 ağırlıkları ticari olmayan araştırma lisansı taşır (`docs/decisions/0002-m3-vision-model-and-license-review.md`).
- **Tek Görüntüden Ölçüm Yok:** Monoküler görsellerden metrik genişlik, eğim veya basamak yüksekliği hesaplanmaz.

---

## Öncelikli MVP-Sonrası Mühendislik Backlog'u

1. **P0 — Ticari Lisanslı Görüntü Modeli Değişimi:** Ticari kullanım için Apache-2.0/MIT lisanslı segmentasyon/engel modeline geçiş ve etiketli yaya veri seti üzerinde nicel doğrulama.
2. **P0 — Saha Yer Gerçeği (Ground Truth) Kalibrasyonu:** İzinli pilot koridorda lazer/şerit metre ile ölçülen genişlik, eğim ve bordür basamağı verisiyle skor ağırlıklarının kalibrasyonu.
3. Birden fazla şehir ve eşzamanlı kullanıcı için depolama, yetkilendirme ve indeks güncelliğini doğrulayın.
4. **P1 — Gerçek Arazi (DEM) ve Hücresel Kapsama Sağlayıcıları:** İzinli yüksek çözünürlüklü LiDAR/DEM eğim adaptörü ve saha onaylı ağ kalitesi ölçümleri.
5. **P2 — Erişilebilirlik & Yönetişim Denetimi:** Yaya önceliği, gizlilik (yüz/plaka anonimleştirme) ve belediye/regülasyon onay iş akışları.

İçe aktarılan bir segmenti seçip yalnızca o segmente ait, kullanım izni olan bir görüntü yükleyin. Sonuçtaki eşleştirme düğmesi geçici bir katı rota incelemesi çalıştırır. Konum kullanıcı beyanına dayanır. Kadrajın herhangi bir yerinde olası engel veya basamak tespiti inceleme gerektirebilir. Temel harita ve raporlar değişmez. [Kanıt kuralları](DATA_CONTRACT.md).

### Yerel şehir kesiti

Python 3.12 ve Linux ile backend dizininde çalıştırın. Örnek kaynak [Geofabrik Monako](https://download.geofabrik.de/europe/monaco.html), © OpenStreetMap contributors, ODbL 1.0. Günlük dosyalar zamanla kaldırılabilir. Eşdeğer bir kesitle yeni ölçüm yaparsanız SHA256 değerini karşılaştırın.

```bash
pip install -r requirements.city.txt
source_url=https://download.geofabrik.de/europe/monaco/monaco-261216.osm.pbf
curl -fL "$source_url" -o monaco.osm.pbf
python -m robotready.providers.geo.city monaco.osm.pbf --source "$source_url" --database city.sqlite
ROBOTREADY_DB_PATH=city.sqlite uvicorn robotready.api.app:app --port 8765
```

[Ölçüm raporu](docs/evaluation/monaco.json) aynı OSM düğüm kimliklerini kullanan yolları bağlar. Alan poligonları dışarıda kalır. Her ardışık düğüm çifti bir segmenttir. Etiket sayıları benzersiz nesne sayısı değildir. Erişim kısıtlarından sonra en büyük güçlü bağlı bileşendeki ilk kimlikten, kenar sayısına göre en uzak düğüme rota aranır. Süreler tek çalıştırmaya aittir. PBF okuma, indeks, skor ve rota süreleri ayrıdır. Ağ belleğe sığmalıdır. Ulusal kesit yüklemeyin.

### Model durumunu ayırt etme

- `ROBOTREADY_ALLOW_RESEARCH=0` ayarı SegFormer yüklemesini ve çıkarımını engeller. Apache-2.0 etiketli YOLOS-Tiny ve Depth Anything V2 Small bağımsız çalışabilir. Bu ayar ticari kullanımın hukuki uygunluğunu doğrulamaz.
- `/health` yanıtında `available_vision_modes` kullanılabilen gerçek modları listeler. Eski `vision_real_available` alanı yalnızca SegFormer durumunu bildirir. `/v1/vision/status` her modelin gerekçesini verir. `research_disabled` bir sunucu tercihidir. `read_only_demo` tüm yüklemeleri kapatır. Eksik ve bozuk dosyalar için ilgili kurulum seçeneğini çalıştırın.
- Bağlantı sorunu varsa önce sunucu makinesinden `curl -fsS http://127.0.0.1:8765/v1/vision/status` ile yerel servisi kontrol edin. Tünel üzerinden gelen 403, ağırlıkların kurulu olup olmadığını göstermez. Yükleme ve yazma açıkken geliştirme servisini internete açmayın.

## Windows PowerShell

Kaynak kodla ilk kurulum için proje kökünde Python 3.12 ve Node 24 kullanın.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
.\RobotReady-Baslat.cmd
```

Hazır paketi ayrı bir klasöre çıkarın. Başlatıcı önce yerel `.venv` klasörünü, yoksa `%USERPROFILE%\robotready\.venv` ortamını kullanır. SegFormer için de yerel ağırlıklar eksikse aynı eski kurulumdaki dosyalara bakar. Panel hazırsa Node gerekmez. Sunucu çalışınca terminalde yazan adresi açın. 8765 doluysa başlatıcı yalnızca bu bilgisayara açık başka bir port seçer. Önceki süreç açık kalır. Durdurmak için Ctrl+C kullanın.

Kaynak güncellemesinden sonra web klasöründe `npm.cmd ci` ve `npm.cmd run build` çalıştırıp sunucuyu yeniden başlatın. Derleme, kurulu TypeScript derleyicisini doğrudan Node ile çağırır. Klonlama hedef klasör dolu olduğu için başarısız olursa mevcut dosyalarınızı koruyup yeni bir klasör adı seçin.

### Yerel model kontrolü

- `Modeller-Kontrol.cmd` indirme yapmadan üç modeli yapay bir PNG ile sınar. Model kimliği, sürümü, durum ve tek çıkarım süresini gösterir. Bu bir doğruluk testi veya performans karşılaştırması değildir. Python karşılığı backend içinde `python -m robotready.providers.vision.check` komutudur.
- `Modeller-Kur.cmd` onayla birlikte YOLOS-Tiny ve Depth Anything V2 Small dosyalarını Hugging Face üzerinden kurar. Gösterilen hedef önceki kurulumun model klasörü olabilir. SHA-256 kontrolünü geçen mevcut dosyalar korunur. SegFormer ayrı bir ticari olmayan araştırma modelidir ve bu işlemde indirilmez.
- Kurulumdan sonra paneli yeniden başlatın. Kontrol ayrı bir Python sürecinde çalışır. Açık sunucunun gördüğü modeller için o sunucudaki `/v1/vision/status` adresini kullanın.

### Tek fotoğrafla birleşik analiz

Görsel analiz panelinde **Birleşik analiz** seçin ve izinli bir görsel yükleyin (en fazla 5 MiB). Yerel sunucu aynı kareyi sırayla izin verilen gerçek modellere gönderir. Her sonuç kendi sürümünü, lisansını, çıkarım süresini ve görsel katmanını taşır. Derinlik yalnızca göreli olarak yorumlanır. Birleşik mod simülasyon kullanmaz. SegFormer ticari olmayan araştırma içindir. Devre dışı bırakmak için sunucuyu `ROBOTREADY_ALLOW_RESEARCH=0` ile başlatın.

`POST /v1/vision/combined` tek bir multipart `file` alır. `results` başarılı modelleri, `skipped` atlananları belirtir. Hiçbir gerçek sonuç yoksa HTTP 503 döner. Ortak yüzey ve engel listeleri benzersiz etiketlerdir. Güven puanları birleştirilmez. Nesne kutuları ile yüzey tahminleri görüntü düzleminde karşılaştırılır. İçe aktarılan bir ağda kullanıcı segmenti doğrularsa gerçek sonuçlar birlikte geçici rota incelemesine aktarılabilir. Aynı görüntüden gelen bulgular fiziksel uygunluğu doğrulamaz.

### SegFormer ölçüm sınırları

[10 görüntülük ADE20K raporu](docs/evaluation/README.md) 150 sınıfın etiket desteğini ve hata ölçülerini içerir. Yalnızca bir görüntüde kaldırım etiketi var. Model 22.518 kaldırım pikselinin 4.299'unu buldu. Görselde etiket çıkmaması kaldırım veya engel bulunmadığını göstermez.

### Nesne ve yüzey eşleşmesi

Birleşik analizde YOLOS kutuları 1'den başlayarak numaralanır. API yanıtındaki `box_coverage` alanının `box_index` değeri ise 0'dan başlar. Kaldırım, taşıt yolu ve basamak tahminlerinin her kutu içindeki alan payı, normalize edilmiş kutuyla kesişen 128×128 SegFormer hücrelerinin kesişim alanlarıyla hesaplanır. Diğer sınıflar paydada kaldığından toplam %100 olmak zorunda değildir. Gerekli modellerden biri yoksa değer `null`, kutu yoksa boş listedir.

Bir nesne zemini örtebilir veya kutu arka planı içerebilir. Bu paylar fiziksel temas, derinlik, geçiş açıklığı ya da rota uygunluğu kanıtı sayılmaz. Rota kararı bu oranlara göre gevşetilmez.

### Kaldırım ve taşıt yolu karşılaştırması

Studio içinde **Görüntü analizi → Kaldırım ve yol algılaması ne kadar başarılı?** bölümünü açın. İki SegFormer sürümünün aynı 470 görüntüdeki sonuçlarını inceleyebilir, sınıfı değiştirebilir ve JSON raporunu indirebilirsiniz. Paneldeki ölçümler kayıtlı deneyden gelir. Cityscapes modeli yalnızca bu deneyde kullanılır. Raporu görmek için model indirmeniz gerekmez. [Veri seçimi, yöntem, lisanslar ve yeniden üretim](docs/evaluation/urban.md).

### Zorunlu yüzey eşiği

Profil düzenleyicisinde **Yüzey puanı eşiğini zorunlu tut** seçeneğiyle 0–100 aralığındaki asgari puanı katı rota koşuluna dönüştürün. Örneğin 80 sınırında 79 engellenir, 80 kabul edilir, 78–82 belirsizlik aralığı ölçüm gerektirir. Eski profillerde bu seçenek kapalıdır. Yüzey malzemesi yasakları ve diğer fiziksel sınırlar ayrıca uygulanır.

### Batarya bütçesi

Alternatif rotalar bölümünde nominal tüketimi ve isteğe bağlı batarya senaryosunu girin. Başlangıç şarjı ve rezerv, tam kapasitenin yüzdesidir. Yüksek tüketim değeri ikinci bir varsayımdır. Örneğin 10 Wh kapasiteli varsayımsal bir profil, %80 başlangıç ve %20 rezervle 6 Wh kullanabilir. 454 m uzunluğundaki tek yönlü aday 10 Wh/km ile 4,54 Wh, 15 Wh/km ile 6,81 Wh gerektirir. Panel ikinci durumda bütçenin aşıldığını bildirir. Bu değerlendirme rota sıralamasını değiştirmez. Geri dönüş enerjisi dahil değildir.

### Profili sürümler arasında taşıma

**Hipotetik profil oluştur** bölümünden seçili özel profili JSON olarak indirin. Yeni pakette aynı bölümden dosyayı seçip **Yükle ve seç** düğmesine basın. Var olan bir kimliğin üzerine yazılmaz. Yerleşik profiller zaten dahildir. İçe aktarılan profiller üretici onayı taşımaz.

Yerel kalıcı kayıt için Windows PowerShell'de paket klasöründen çalıştırın.

```powershell
$env:ROBOTREADY_DB_PATH = Join-Path $env:LOCALAPPDATA "RobotReady\studio.sqlite"
.\RobotReady-Baslat.cmd
```

Sonraki açılışlarda aynı yolu kullanın. Veritabanı profillerle birlikte içe aktarılan ağları ve rota geçmişini de tutar. Özel veritabanınızı başkalarıyla paylaşmayın. Varsayılan bellek oturumundan otomatik veri taşıma yapılmaz.

### Demo ve özel ağlar

`ROBOTREADY_PUBLIC_DEMO=1` yalnızca paketle gelen örnekleri gösterir. Varsayılan olarak yerel SQLite dosyası açılmaz. Paylaşma izniniz olan ağlar için ayrıca `ROBOTREADY_PUBLIC_DATASETS` değişkeninde tam veri kümesi kimliklerini virgülle ayırın. Yıldız işareti tüm ağları açmaz. Seçilen ağların geometri, kaynak, not ve diğer kanıt alanları herkesçe okunabilir. Özel profiller ile rota geçmişi yayımlanmaz. Demo kullanıcı doğrulaması sağlamaz.

SQLite veri kataloğu ağları yüklemeden sayı ve lisans bilgilerini sunar. Önceki sürümle yazılmış veritabanlarında her ağ ilk listeleme sırasında bir kez okunur. Bu işlem için yazma erişimi gerekir. Sağlık kontrolü yalnızca ağ kimliklerini sorgular.

### Rota belirsizliği ve ek mesafe

**Alternatifler, iyileştirme ve raporlar** altında mesafeye göre veya mesafe ve uygunluğu birlikte değerlendirerek arama yapın. Belirsiz kesimin her metresi için ek maliyet seçebilirsiniz. Örneğin mesafe modunda 100 m uzunluğunda tamamen belirsiz bir yolun maliyeti katsayı 1 ile 200 olur. Bu durumda 130 m uzunluğunda belirsizlik işareti taşımayan bir alternatif öne çıkabilir. Sonuçta 30 m ek mesafe gösterilir. Bu değerler model varsayımıdır.

Belirsiz kesim uzunluğu tekil engel boyunu göstermez. Keşif modunda salt mesafe sıralaması ölçülmemiş bir kestirmeyi öne çıkarabilir. Katı modun kuralları değişmez. **Adayları ve varsayımları indir** seçeneği JSON karşılaştırmasını verir. Markdown raporu temel rota içindir.

### Katı rota neden bulunamadı?

Başlangıç ve hedefi seçtikten sonra **Katı rota için kanıt eksiklerini incele** düğmesine basın. Sistem yönlü bağlantı kopukluğunu, bilinen engelleri ve kanıt eksiklerini ayırır. Kanıt eksikse incelenecek segmentleri haritada vurgulayabilir ve kanıt referanslarıyla JSON olarak indirebilirsiniz. Panelin gösterdiği ilk 30 kayıt dışındaki segmentler de indirmeye dahildir. Liste en az sayıda belirsiz segment içeren bir koridoru inceler. Daha fazla kanıt toplandığında yeni engeller ortaya çıkabilir.

### Kaynak koddan Windows paketi üretme

Depo kökünde Git, Node 24, npm ve backend bağımlılıkları kurulu Python 3.12 kullanın. Paketleme yalnızca son Git commit'ini alır. Çalışma klasörünüzdeki kaydedilmemiş değişiklikler, sanal ortamlar, model ağırlıkları ve yerel veriler eklenmez. Betik geçici bir klasörde kilitli npm kurulumunu, tür denetimini, derlemeyi ve web testlerini çalıştırır. Çıktı dizinindeki aynı adlı ZIP'in üzerine yazmaz.

```powershell
python scripts/package_studio.py ../release
$paket = Get-ChildItem ../release/RobotReady-Studio-*.zip | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python scripts/verify_package.py $paket.FullName
```

Doğrulama yalnızca güvenilen yerel paketler için uygundur. SHA-256 sağlama toplamı bozulmayı tespit eder, yayıncı kimliğini kanıtlamaz. Denetim boş bir model diziniyle geçici bir sunucu açar, 8765 doluyken başka bir yerel port seçildiğini, paneli ve deney verilerini sınar. Windows CMD betiklerinin satır sonlarını kontrol eder. Windows üzerinde çift tıklayarak başlatmanın ayrıca sınanması gerekir. Paket Python yorumlayıcısı içermez.

---

## v0.5 Unified Core Ek Uç Noktaları ve OSM Kaldırım Politikası

- `POST /v1/datasets/import-osm-bbox`: Kenar başına en fazla `0.005°` WGS84 mikro-bölgeyi OpenStreetMap 0.6 API'sinden (`ODbL-1.0`) canlı içe aktarır (`split_edges=True` kavşak korumalı).
- **Ayrı Çizilmemiş `sidewalk=*` Yollar:** `osm_importer.py` ve PBF aktarıcısı (`city.py`) üzerinde `sidewalk=both|left|right|yes` taşıyan yollar artık yok sayılmaz veya otomatik uyumlu varsayılmaz; `pedestrian_allowed=None` (`status="unknown"`) aday segment olarak eklenir ve taşıt yolu genişliği (`width=*`) kaldırım genişliğiymiş gibi kopyalanmaz (`GET /v1/routes/evidence-gaps` ile incelenebilir).
- `GET /v1/vision/compliance` & `POST /v1/vision/audit-privacy`: Tüm görsel sağlayıcıların (SegFormer ticari olmayan araştırma, YOLOS/Depth Anything Apache-2.0, Mock simüle ve sunucu politikasıyla kapalı modlar) lisans durumunu ve KVKK/GDPR kişi/araç ipucu denetim özetini döner (`persists_raw_uploads=False`).
- `Dockerfile`: Zorunlu `--mount=type=secret,id=ca` bağımlılığı kaldırılarak standart `docker build -t robotready:studio .` komutuyla taşınabilir hale getirilmiştir.
- `POST /v1/routes/compare`, `Sehir-Dogrula.cmd` ve `python -m robotready.city_verify --all-packs --strict` (`--osm-file` ile yeni ham OSM kesitleri için): Aynı çevre gözlemlerini birden fazla robot profilinde yeniden oynatır, bilinmeyen kesimleri, darboğazları, mesafeyi ve tahmini enerjiyi harita panelindeki **Profilleri bu rotada karşılaştır** (`#compare-routes`) tablosunda görünür kılar, sonucu **Karşılaştırmayı indir (.json)** (`#compare-routes-export`, `RobotReady-rota-karsilastirma.json`) ile dışa aktarır ve tüm şehir paketlerini aynı üç aşamalı kapıdan geçirir (`routing_verified=false`, `ground_truth_for_city=false`).
- **Yol Haritası:** `v0.5 Unified Core` → `v0.6 AI Intelligence` → `v0.7 Physics Engine` → `v0.8 Urban Intelligence` → `v0.9 RobotReady Studio` → `v1.0 Validated Platform` (`docs/ROADMAP.md`).
