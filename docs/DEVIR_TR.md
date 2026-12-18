# RobotReady | Yeni geliştirici ve yapay zekâ için devir

## 1. Buradan başla

Bu belgeyi yeni oturumun başlangıç bağlamı olarak kullan. Proje sahibi Türkçe konuşuyor ve Windows kullanıyor. Uygulama üzerinde çalış, her değişikliğin neyi çözdüğünü ve nasıl doğrulandığını Türkçe anlat. Sadece öneri istenirse kod değiştirme. Mevcut depoyu koru.

- Depo [strovem/robotready](https://github.com/strovem/robotready)
- Aktif dal `feature/robotready-intelligence-engine`. Geçmişteki `integration/v0.5-unified-core` ve `feature/foundation-geospatial-infrastructure` önceki aşamalardır. Yeni oturumu yanlışlıkla main üzerinden başlatma.
- Son kullanıcı sorunu, pembe fotoğraf konumları göründüğü halde Eskişehir merkezinin dışında sokakların kaybolmasıydı. `5818cf0` konum katmanını içerir, geniş yol altlığından önceki sürümdür. Bu belgeye eşlik eden sürümde `web/src/streets.ts` ve `scripts/map_streets.py` var. Kaynak kod ile bölgesel veriyi içeren ZIP arasındaki farkı önce kontrol et.
- İlk hedef, Eskişehir'deki arşivi güvenilir şekilde haritaya bağlamak. **Bir görüntüyü aynı işlem yapılandırmasında bir kez analiz et. Robot değiştiğinde kayıtlı çevre gözlemlerini yeni fiziksel sınırlarla yeniden değerlendir.**
- Aynı yaklaşım ileride diğer Türkiye şehirlerine taşınacak. Fiziksel sürüş, ROS 2, Nav2, saha kampanyası, yeni bir sohbet arayüzü veya ücretli API bu aşamanın kapsamı dışında.

### İlk oturumda çalıştır

```sh
git status -sb
git remote
git branch -avv
git log -8 --oneline
git fetch origin feature/robotready-intelligence-engine
git rev-list --left-right --count HEAD...origin/feature/robotready-intelligence-engine
```

Uzak depo erişimi yoksa kullanıcıdan sohbet içinde token isteme. Yerel değişiklikleri koru. Boş çalışma alanı varsa yetkili bağlantıyla aşağıdaki komutu kullan.

```sh
git clone --branch feature/robotready-intelligence-engine https://github.com/strovem/robotready.git
```

İlk olarak AGENTS.md, README.md, MASTER_PLAN.md, PROJECT_STATE.md, DATA_CONTRACT.md, TASKS.md, DECISIONS.md, ERRORS.md, PROMPTS.md, MAP_FIRST.md ve docs/ROADMAP.md dosyalarını incele. Günlüklerin son kayıtlarını mutlaka oku. Eski sayılar tarihsel sonuçlardır. Kod, testler ve güncel Git geçmişi ile karşılaştır. ZIP içindeki REVISION.txt sürüm kimliğini verir. Git geçmişi için klonu kullan.

## 2. Üç farklı kapsamı karıştırma

| Katman | Kullanıcı ne görür? | Ne anlama gelir? |
|---|---|---|
| Altlık | Sokak çizgileri, mahalleler, su yolları | OSM kartografisi. Araç yolu merkez hattı fiziksel kaldırım değildir. |
| Kamera kapsamı | Pembe nokta veya sayılı küme | Dosya adındaki koordinat. Aynı konumdaki ek dosyalar ayrı sayılır. Görüntü içeriği, çekim yönü ve geçilebilirlik henüz bilinmez. |
| Robot değerlendirmesi | Seçili pilotun renkli kesimleri | Belirli robot ve mevcut fiziksel kanıtlarla yapılan modelleme. Rota ve istatistikler yalnızca bu ağa dayanır. |

Yeşil kanıta göre olası uyum, sarı koşul veya belirsizlik, kırmızı uyumsuzluk, gri yetersiz kanıt. Altlıkta çizilen sokakların renklerini analiz katmanıyla karıştırma. Bilinmeyen bir değeri 0 ile doldurma. Harita eşleşme güveni, modelin görsel tahmini, doğrulanmış ölçüm ve veri tazeliği ayrı tutulur. Kullanıcı geçilebilir yollar olduğuna inanıyor. Eksik etiketler fiziksel engel olduğunu da geçiş imkânını da kanıtlamaz.

### Eskişehir analitik paketleri

| Paket | Mevcut kesim | Boylam ve enlem kutusu, batı-güney-doğu-kuzey |
|---|---:|---|
| osm_city_eskisehir | 2.839 | 30.495, 39.754, 30.547, 39.795 |
| osm_city_eskisehir_sazova | 1.494 | 30.465, 39.758, 30.487, 39.776 |
| osm_city_eskisehir_kuzey | 214 | 30.49, 39.793, 30.515, 39.806 |

Merkez ve kuzey kısmen örtüşür. Toplam sayı tekil şehir kapsamını vermez. Paketler arasında rota henüz yok. Tek analitik pakette 5.000 kenar sınırı var. Dosya konumları tüm alanda görünebilir. Kalıcı görüntü inceleme katmanı seçili paket ve indeks ayarlarına bağlıdır. Bu fark, haritada kameranın görünüp bir kesimde fotoğraf bulunamamasını açıklayabilir.

## 3. Kullanıcının arşivi ve sınırlar

Kullanıcı, bir arkadaşının ekibinin araç üstünden çektiği yaklaşık **179.686 panorama** olduğunu bildirdi. Bu rakam hedef arşiv boyutu. Paylaşılan ekran görüntüsünde bir taramada 5.160 dosya ve 5.160 farklı konum, 0 tekrarlı koordinat ve 0 okunamayan ad görülüyor. Önceki terminal sayısı 5.114. Bu iki sayaç farklı tarama zamanlarından gelebilir. İndirmenin bittiği veya görüntülerin eksiksiz olduğu doğrulanmış değil. Kullanıcının Windows klasörüne bu çalışma alanından doğrudan erişildiğini varsayma.

- Ad biçimi örneği sentetiktir, `39.800000_30.530000_202605.jpg`. Sıra enlem, boylam. Son alanın anlamı doğrulanana kadar tarih, yön ve sıra üretme. WGS84 varsayımını kaynak sahibiyle teyit et. GeoJSON boylam-enlem, Leaflet enlem-boylam kullanır.
- Kamera konumu yolun ortasında olabilir. Aynı fotoğrafta iki kaldırım, yan sokak ve farklı yönlerdeki engeller görülebilir. Yakın kamera noktaları aynı sokağı, ardışık çekimi veya aynı nesneyi garanti etmez.
- Çekimlerin ekibe ait olduğu beyan edildi. Yerel AI işleme, önizleme, türev kayıt ve paylaşım kapsamlarını ayrı doğrula. Belge uydurma. Yüzler, plakalar ve konumlar hassas olabilir. Kaynak fotoğrafları, gerçek dosya adlarını, belgeleri, koordinat listelerini, SQLite verisini, ağırlıkları ve kimlik bilgilerini Git dışında tut.
- Fotoğrafın buluta, VLM servisine ya da herkese açık tünele gönderimi varsayılan olarak kapalı kalmalı. Gerekirse yalnızca anonim toplu sayaç iste. Kısıtlı Street View görüntülerini kazıma veya model verisine dönüştürme. Önceki sohbetlerdeki kimlik bilgilerini kullanma. Açığa çıkmış anahtarların iptali hesap sahibinin sorumluluğunda.

## 4. Kodun çalışma haritası

| Bileşen | Nerede | Davranış veya risk |
|---|---|---|
| Başlatma | RobotReady-Baslat.cmd, Kapsama-Baslat.cmd, backend/robotready/local.py, coverage.py | Loopback sunucusu. 8765 doluysa terminalde yazan portu kullan. Eski sunucu açık kalabilir. |
| Web | web/src/map.html, map.ts, cartography.ts, streets.ts, inventory.ts, atlas/map.css | Leaflet ve TypeScript. Ana sayfa Türkiye, /studio araştırma arayüzü. web/dist derleme çıktısıdır. |
| API | backend/robotready/api/app.py, lake.py, limits.py | FastAPI fabrikası, yerel izinler, yükleme sınırları, genel demo korumaları. /docs canlı sözleşme. |
| Analitik ağ | providers/geo/atlas.py, city.py, osm_importer.py, geometry.py, scripts/map_city.py | data/osm/atlas içindeki .meta, .json, .context.json dosyaları. Sokak altlığı ayrı. |
| Altlık | scripts/map_streets.py, web/src/streets.ts | Bölgesel PBF verisini görünüm hücrelerine dönüştürür. Yakınlaşma 8, 11 ve 14 eşiklerinde ayrıntı artar. Kamera veya yönlendirme girdisi oluşturmaz. |
| İsim taraması | lake/filenames.py, lake/coverage.py | Geçici SQLite R-tree. Piksel açmaz. Başarılı tarama sürümü değişince eski kimlik geçersiz olur. |
| Kalıcı arşiv | lake/__main__.py, preflight.py, inventory.py, manifests.py, store.py, worker.py | Hak kontrolü, kaynak kimliği, hash, kuyruk, yeniden başlatma ve sonuçlar. Uygulamanın profil veritabanından ayrıdır. |
| Mekânsal eşleme | lake/pose.py, spatial.py, sidewalks.py, replay.py | Kamera adayları, insan düzeltmeleri, ilişkilendirilmemiş kaldırım ipuçları ve profil bazında yeniden yorumlama. |
| Algılama | providers/vision/, lake/panorama.py | ONNX sağlayıcıları, simülasyon, göreli derinlik, gizlilik ve değerlendirme. |
| Benzerlik | lake/semantic.py, providers/vision/reasoner.py | Sürümlü deneysel yakın komşular ve isteğe bağlı yerel VLM. |
| Karar | core/score.py, intelligence.py, profiles.py, custom_profiles.py | Deterministik kurallar, veri kalitesi, varsayımsal profiller ve açıklamalar. |
| Rota | core/route.py, pareto.py, energy.py, whatif.py, gaps.py | Alternatif yollar, belirsizlik, senaryo enerjisi, iyileştirme ve veri açığı. |
| Kalite | backend/tests/, web/tests/, scripts/benchmark_*.py, .github/workflows/verify.yml | Sözleşmeler, tarayıcı, performans ve kesinti testleri. |

Tablodaki Python modüllerinin çoğu backend/robotready altındadır. Başlıca uçlar GET /health, /v1/profiles, /v1/map/cities, /v1/map/network, /v1/map/context, /v1/vision/status, POST /v1/vision/combined, /v1/routes, /v1/routes/alternatives ve /v1/routes/whatif. Yerel /v1/local/coverage ve /v1/lake yalnızca ilgili sunucu modunda, yerel istemciden X-RobotReady-Local değeri 1 ile kullanılır. Bu korumaları aşma.

## 5. Çalıştırma ve teşhis

**Hazır Windows ZIP** paketini ayrı dizine çıkar. Model kurmadan kapsam haritasını açabilirsin. Kapsama-Baslat.cmd mevcut .venv veya kullanıcının robotready altındaki .venv ortamını arar. Klasörü simgenin üzerine bırakabilir ya da çift tıklayarak seçebilirsin. Windows yerel arayüzü bu Linux ortamında doğrulanmadı.

**Kaynak kurulum** için PowerShell'de depo kökünden başla. Python 3.12 ve Node 24 önerilir. Hazır ZIP ile gelen bölgesel hücreleri korumak için ZIP üzerinde npm build çalıştırma.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
cd web
npm ci
npm run typecheck
npm run build
npm test
cd ..\backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -m robotready.local
```

Kapsam sunucusu için backend dizininde ayrı komut kullanılabilir. Dizin örneğini yerel gerçek yolla değiştir.

```powershell
..\.venv\Scripts\python.exe -m robotready.coverage --source "D:/Panorama" --filename-order lat-lon --watch 120
```

Haritada **Tüm konumlara git** tüm kabul edilen dosya adlarını kapsar. **Eskişehir geneline git** bölgesel pakette kenti ortalar. Küme sayısı tekil konumlardır. Yakın kamera listesi 15, 35, 75 ve 150 m yarıçapta en çok sekiz aday verir. Yoğun pencerede 512 adaylık ön eleme gerçek en yakın komşuyu kaçırabilir. İki noktanın açısı kamera yönü değildir.

**Boş harita teşhisi** için terminaldeki port, Ctrl+F5, /health, /v1/profiles içinde filename_inventory, /assets/streets.json içinde cells ve tarayıcı ağ hatalarını sırayla kontrol et. Boş cells normal kaynak derlemesinde geçerlidir. Bölgesel altlığı üretmek için MAP_FIRST.md içindeki komutları uygula. ZIP'teki web/dist/assets/atlas/streets klasörünü yetkili bir yerel klonda web/src/atlas/streets olarak kopyalayıp yeniden derlemek de mümkündür. Çevrimiçi OSM anahtarı isteğe bağlıdır ve görünüm bölgesiyle IP'yi dış servise iletir. Özel konumlar için kapalı tut.

**Modeller** için Modeller-Kontrol.cmd ve /v1/vision/status kullan. Dosyaların varlığından sonra gerçek test çıkarımı da yap. Yeni ZIP model ağırlıkları taşımaz. Kurulum ve sunucunun aynı ROBOTREADY_MODEL_DIR yolunu gördüğünü kontrol et. Gerçek model yoksa sonuç üretmiş gibi davranma.

## 6. Yetkili görüntüleri küçük ölçekte işleme

Kullanıcının orijinallerini değiştirme. İndirmesi tamamlanmış, ayrı, yetkili ve temsili 5–10 görüntüyle başla. Kamera geometrisi için tam küresel 2:1 equirectangular projeksiyonunu doğrula. Oran tek başına yeterli kanıt sayılmaz. GPS doğruluğu, kamera yönü, montaj yüksekliği, görüntü merkezinin araç yönüne göre açısı, zaman dilimi ve çekim sırası varsa kaynağını kaydet. Bilinmeyen değerler null kalsın.

Üç ayrı dizin kullan. Örneğin D:/Pilot salt okunur örnek, D:/Belge özel izin ve koordinat kayıtları, D:/Sonuc yeni yerel çalışma alanı. D:/Belge/rights.json alanları source, source_root, license, authorization, local_processing, previews, inference. source_root gerçek kaynak dizini ile eşleşmelidir. Her izin gerçek belgeyi yansıtır. Uygulama izin beyanını denetler, hukuki yetkiyi doğrulayamaz. Varsa coordinates.csv sütunları path,lon,lat,accuracy_m,heading,captured. Başlıkları ve zaman dilimini docs/FOUNDATION.md ile kontrol et.

Aşağıdaki PowerShell komutları backend dizininde çalışır. Örnekteki kuzey pilotunu yalnızca örneğin koordinatları bu bölgedeyse kullan. İzin doğrulanmadan names sonrasında ilerleme.

```powershell
$py = "..\.venv\Scripts\python.exe"
& $py -m robotready.lake names --source D:/Pilot --limit 100 --filename-order lat-lon
$env:ROBOTREADY_LAKE = "D:/Sonuc"
$a = @("--source","D:/Pilot","--metadata","D:/Belge","--limit","5","--panorama","--filename-order","lat-lon","--region","osm_city_eskisehir_kuzey","--mode","off")
& $py -m robotready.lake preflight @a
```

`blocked` veya `review` varsa önce nedenini çöz. `sample_ready` sonrası seçili ayarlarla devam et. Yukarıdaki off modunda yalnızca veri akışı sınanır. Gerçek modelleri başlatmadan önce ilgili kullanım izinlerini ve lisansları kontrol et, yeni bir sonuç klasörü kullan, modu seç ve ön kontrolü tekrarla.

```powershell
& $py -m robotready.lake scan @a
& $py -m robotready.lake run @a --batch 4 --workers 1
& $py -m robotready.lake status @a
& $py -m robotready.lake candidates @a
$env:ROBOTREADY_LOCAL_PREVIEW = "1"
& $py -m robotready.local
```

- Portalda aynı pilotu seç, yerel kameraları aç, eşleşmeyi incele. Özel önizleme gösterimi ayrıca previews izni ister. Kapsama sunucusunun geçici nokta numaralarını kalıcı arşiv kimlikleriyle eşleştirme.
- `scan --limit` dizinin başından itibaren sayar. Aynı komutun tekrarı sonraki örnek grubuna geçmez. Daha büyük örneği bilinçli seç. 100 fotoğrafı art arda ilk 100 dosya olarak seçmek temsili olmayabilir.
- Çalışma dizininde PAUSE dosyasıyla gruplar arasında durdur, kaldırıp aynı yapılandırmayla devam et. `retry` ile hataları yeniden dene. `backup` almadan şema değişikliğine girişme. Orijinaller ve türetilmiş veriler ayrı kalır. Model sürümü, seçenekler, ağ ve izin değişince eski çalışma alanını zorla kullanma.
- `semantic`, `priorities`, `sidewalks`, `sidewalk-review`, `review` ve `rematch` işlemleri için docs/DATA_PIPELINE.md ile CLI yardımını kontrol et. Model çıktısı ve insan düzeltmesi ayrı kayıtlardır. Düzeltme geçmişini silme.

## 7. Yapay zekânın sınırları ve araştırma kararları

| Mod veya bileşen | Yapabildiği | Sınır |
|---|---|---|
| off | Dosya ve coğrafi iş akışı | Sinir ağı çalışmaz. |
| apache | YOLOS-Tiny nesne önerileri ve Depth Anything V2 Small göreli derinlik | Projedeki sabitlenmiş ağırlıklar Apache-2.0 olarak kayıtlı. Araç görülmesi kalıcı engel veya kaldırım işgali anlamına gelmez. |
| research | Yukarıdakilere SegFormer B0 ADE20K ekler | Üst model NVIDIA ticari olmayan araştırma lisanslı. Ticari dağıtıma sokma. |
| mock | Tekrarlanabilir yazılım testi | Gerçek saha gözlemi olarak saklama. |
| Panorama | Merkezden itibaren 60 derece aralıklı altı perspektif, her biri 448×448, görüş açısı 80 derece | Göreli 0 derece kuzeyi göstermez. Örtüşen bakışlar aynı engeli tekrar gösterebilir. |
| Semantik önbellek | SHA-256 ile aynı içerikte analiz tekrarı önlenir. dHash olası benzerleri işaretler. Basit RGB ve etiket tanımlayıcısı son 512 kayıt içinde kNN arar. | Öğrenilmiş CLIP modeli yok. Varsayılan k=5 ve 0,12 eşiği deneysel. Benzer sahneler arasında yalnızca genel inceleme kategorileri paylaşılır. |
| Yerel VLM | İsteğe bağlı, açıkça yapılandırılmış yerel sunucuda yapılandırılmış inceleme | Varsayılan kapalı. Görsel gönderim izni gerekir. Karar yetkisi yok. |

Genişlik, bordür yüksekliği, eğim ve net geçiş boşluğunu kalibrasyonsuz fotoğraftan metre cinsinden doğrulama. Copernicus yüzey yüksekliği bina ve ağaçları içerebilir. Doğrudan kaldırım eğimi sayılmaz. Araç yüksekliği, dönüş zarfı ve dinamik hareket için doğrulanmış fizik modeli varmış gibi davranma.

Mevcut kaynak incelemeleri docs/RESEARCH.md ve docs/TECHNOLOGY_RESEARCH.md içindedir. CATNAV görsel önbellek ve robot özelliklerine bağlı risk, G2-Nav nesne önerisi ile bağlamsal denetim, BehAV davranış maliyetleri, Wild Visual Navigation görsel özellikler, CHUNGUS insan incelemesi ve VLFM harita güncelleme bakımından incelendi. OmniVLA geleceğe bırakıldı. Araştırma listesi kurulu özellik listesi değildir. OpenSfM, COLMAP ve LightGlue görsel örtüşme deneyi için aday. SuperPoint ve diğer çıkarıcıların ağırlık lisanslarını ayrıca denetle. ROS bağımlılıkları ekleme.

## 8. Kararlar ve rota

Robot profilinde sınırlar belgelenmemişse profil varsayımsaldır. Profil tipi tek başına yetenek eklemez. Mevcut fiziksel ve erişim kısıtlarını puanla aşma. Katı rota belirsiz, engelli ve yetersiz kanıtlı kenarları dışlar. Keşif rotası engelli kesimi yine dışlar ve belirsiz mesafeyi açıkça gösterir. Sıralama seçenekleri balanced, distance, coverage ve risk. Risk sezgisel bir maliyettir. Enerji bir senaryo tahminidir. Hiçbir çıktı emniyet sertifikası veya yasal geçiş izni vermez.

Özel fotoğraf işaretleri bugün ölçüm ve insan incelemesi önerir. Yalnızca fotoğrafın bir kesime bağlanması kesim rengini yeşile çevirmez. Gerçek iyileştirme için doğrulanabilir ölçüm kaynağı, tarih, belirsizlik, çelişki ve geri alma mekanizması gerekir. Uygunluk hesabı ile görsel sınıflandırmayı bağımsız tut.

## 9. Son doğrulama ve yeniden üretim

Harita düzeltmesinin Git kimliği **c4990e9**. Dosya katmanı **5818cf0**, kaldırım ipuçları **f298157**, önizleme katmanları **7b02a94**, alternatif rota sıralaması **ce3b5b2**, semantik inceleme **a9f737d**, profil tekrar değerlendirmesi **2310b76**. Dalın daha yeni kayıtları varsa güncel farkları kontrol et.

- Linux, Python 3.12 ortamında gerçek sağlayıcı testleri açıkken 241 backend testi geçti. İki bağımlılık kullanım dışı bırakma uyarısı vardı. TypeScript denetimi, derleme ve dört web testi geçti. Chromium'da model bulunan ve bulunmayan ortamda ana harita ve Studio sınandı. Yerel kapsam ve pilot dışı sokak testleri 1440 ve 390 pikselde geçti. Çevrimiçi kare yanıtları ve hata durumu testte taklit edildi. Windows ve kullanıcının asıl arşivi üzerinde doğrulama bekliyor.
- Bölgesel PBF özeti MAP_FIRST.md içinde. 1.709 görüntüleme hücresi ve 71.171 OSM yol kaydı üretildi. Dikdörtgen kırpma komşu alanları da içerir. Bu sayı doğrulanmış kaldırım veya robotun geçebildiği sokak sayısı değildir.
- Önceki sentetik ad deneyinde 179.686 ad ile 4,508 saniye ve bir milyon ad ile 27,521 saniye ölçüldü. Bunlar dosya yolu üretimi ve geçici indeks süresi. Disk taraması ve çıkarım dahil değil. Küme sınırlarının eklenmesi sonrası performansı hedef cihazda yeniden ölç. docs/EVALUATION.md küçük lisanslı Commons örneklerini ve diğer deneyleri ayrı açıklar. Özel arşivde doğruluk, hız, eşleşme başarısı ve yanlış geçilebilirlik oranı bilinmiyor.

Depo kökünde etkin ortam ve derlenmiş web ile çalıştır. Gerekirse Playwright ve Chromium kur. Gerçek ağırlıklar ve izinler hazırsa backend testleri için REAL_VISION=1 ayarla. `browser.py` çalışan yerel sunucu gerektirir. STUDIO_TEST_URL değişkenini terminaldeki URL'ye ayarla. Diğer iki tarayıcı testi kendi sunucularını açar.

```sh
python scripts/benchmark_inventory.py --count 179686
python scripts/benchmark_lake.py --count 100
python web/tests/coverage_browser.py
python web/tests/street_browser.py
python web/tests/browser.py
```

İlk iki komut sentetik girdi kullanır. Street testi Eskişehir hücrelerini gerektirir. Ayrı ölçümlerde kamera eşleştirme doğruluğu, eşleşmeyen ve belirsiz oranları, yanlış geçilebilir kararları, bilinmeyen oranı, süre dağılımı, bellek, disk, önbellek isabeti ve kesintiden dönüşü raporla. Etiket yoksa doğruluk ölçülemedi yaz. Kullanıcıya model doğruluğu diye yazılım testi yüzdesi verme.

## 10. Öncelikli yol haritası ve bitiş koşulları

### P0 · İlk yeni oturum

1. Çalışma dalını, uygulama sürümünü ve son testleri kontrol et. Kullanıcının ZIP sürümünde çevrimdışı altlığı ve pembe kümeleri doğrula. Boş haritada çekim konumu, çizim hücresi ve pilot sınırını ayrı incele.
2. İndirme sürüyorsa yalnızca isim kapsamını kullan. İndirme bitmişse hakları, biçimi ve koordinat sırasını teyit et. Tam arşive otomatik iş başlatma.
3. Özel arşive erişim yoksa **ilk bağımsız geliştirme görevi** olarak mevcut `names` ve `preflight` raporlarını incele. Var olan sayımları tekrar yazmadan, her pilotta kaç tekil konum olduğunu, örtüşen konumları ve tüm pilotlar dışındaki boşluğu toplu göster. Kimlik veya tam konum gerektirmeyen paylaşılabilir özet üret. Sınırdaki ve tekrarlı konumlar, boş klasör ve karışık dosya adlarıyla test et. Tekil kapsam toplamı çifte sayım içermemeli. Bu, sonraki ağ genişletmesinin önceliğini belirleyecek.

### P1 · İlk yetkili uçtan uca deneme

5–10 panorama ile başla. Sonra dar kaldırım, kavşak, paralel yol, yüksek bordür, araç işgali, merdiven, inşaat, bulanıklık ve açık koridor örnekleri içeren 100 görüntü seç. Aynı kayıt grubunda farklı robot profilleri arasında geçiş yap. Model çağrı sayısı artmamalı. Kesinti sonrası tamamlanmış SHA'lar tekrar işlenmemeli. Hatalı dosya diğer işleri durdurmamalı. Orijinallerin hash değerleri değişmemeli. Belirsiz eşleşmeler inceleme kuyruğunda kalmalı.

### P2 · Şehir ölçeğinde analiz ağı

Fotoğraf yoğunluğu yüksek, mevcut pilotun hemen dışındaki bir bölge seç. Önce iki komşu bölgeyi bağla. OSM way ve özgün düğüm kimliklerini, yönü, paralel kenarları ve kat farklılıklarını koru. Çakışan paketlerde aynı fiziksel yayı iki kez sayma. Eksik düğümlerden atlayıp bağlantı kurma. Kaldırım etiketi ve ayrı kaldırım geometrisini farklı kaydet. Tek bir dev ağ yüklemek veya 5.000 sınırını körlemesine artırmak yerine görünüm sorgusu ve bölge sınırı geçişlerini test et. Sınır aşan rota küçük referans grafiğiyle aynı sonucu vermeli. Katı mod bilinmeyene girmemeli.

### P3 · Kamera eşleme ve kanıt kalitesi

İnsan etiketli bir alt kümede GPS yakınlığı, doğruluk, yol doğrultusu, kavşak, karşı kaldırım, zaman ve varsa gerçek kamera pozu ile adayları değerlendir. 8 aday içinde doğru eşleşme, yanlış sokak, yanlış taraf ve çekimserlik oranlarını ölç. Görsel eşleştirmeyi yalnızca izinli ve örtüşen örneklerde dene. Hareketli nesne, tekrarlı cephe, bulanık araç tabanı ve düşük paralaksı ayıkla. Örtüşme yetersizse yön üretme. İnsan düzeltmesini tarihçeli ve geri alınabilir tut.

### P4 · Ölçek ve bilimsel doğrulama

100 → 1.000 → 10.000 → 100.000 → tüm yetkili arşiv. Her basamakta donanımı, disk bütçesini, işçi sayısını, hata dağılımını ve kurtarmayı ölç. Aynı sokağın yakın çekimlerini değerlendirme ve ayar grupları arasında sızdırma. Somut darboğaz oluşursa GeoParquet, DuckDB Spatial, PMTiles veya PostGIS dene. SQLite yerel uyumluluğunu koru. Ücretli servis ve ağır altyapı eklemeden önce kullanıcı kararı gerekir.

## 11. Çalışma disiplini

Önce mevcut davranışı tekrar üret. Bir seferde küçük ve geri alınabilir bir değişiklik yap. İlgili birim, API, tarayıcı ve regresyon testlerini çalıştır. PROJECT_STATE, TASKS, DECISIONS ve ERRORS kayıtlarını güncelle. Commit öncesi git diff ve sahnelenen dosyaları kontrol et. Kullanıcının izni kapsamındaki geliştirme dalına açıklayıcı commit gönder. Main'e doğrudan yazma, force push yapma. Ağ veya erişim engeli varsa yerel commit ile uzak durumu ayrı bildir. Her oturumun sonunda değişen davranışı, gerçek test sonuçlarını, doğrulanamayan noktaları, commit kimliğini ve sıradaki tek önceliği yaz.
