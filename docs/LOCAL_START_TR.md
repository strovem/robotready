# RobotReady yerel arşiv başlangıcı

1. Önce kurulum için ana README dosyasını izleyin. Kaynak klasöründeki görsellere ve konumlarına erişim, analiz ve türev görsel üretme haklarını ayrı ayrı doğrulayın. Gerçek arşivin tamamını kullanmayın. İlk aşama en fazla 100 örnektir.
2. Windows örneğinde D:/Ornek görüntü klasörü, D:/Belge izinler ve konum kayıtları, D:/Sonuc özel işlem dizinidir. Üçünü de Git ve web klasörleri dışında tutun. D:/Ornek içeriği değişmez.
3. D:/Belge/rights.json içinde source, source_root, license, authorization, local_processing, previews ve inference alanlarını kullanın. source_root örnekte D:/Ornek olmalı. Belge gerçek izinleri yansıtmalı. Önizleme ve model izni ayrı ayrı etkinleştirilir. [Veri sözleşmesine bakın](FOUNDATION.md).
4. Konumları D:/Belge/coordinates.csv içine path,lon,lat,accuracy_m,heading,captured başlıklarıyla koyabilirsiniz. path alanı görüntü klasörüne göre göreli yol, lon boylam, lat enlem olmalı. Bilinmeyen değerleri boş bırakın. Koordinat dosyası yoksa araç desteklenen EXIF konumlarını arar.

Etkin Python ortamında backend dizininden PowerShell ile ilk deneme

    $env:ROBOTREADY_LAKE = "D:/Sonuc"
    $ayar = @("--source", "D:/Ornek", "--metadata", "D:/Belge", "--limit", "100")
    python -m robotready.lake preflight @ayar

Ön kontrol model çalıştırmaz. Kalıcı arşiv dizini oluşturmadan en fazla 100 görüntüyü inceler. Çıktıda görüntü adları, kesin koordinatlar veya izin metni bulunmaz. Paylaşmak için yalnızca bu komutun JSON çıktısını kullanın. discover komutu yerel inceleme içindir ve izin ayrıntılarını içerir.

| decision | Anlamı | Yapılacak işlem |
|---|---|---|
| sample_ready | Örnek teknik kontrollerden geçti | Görselin gerçekten o kesime ait olduğunu ayrıca kontrol edin |
| review | Belirsizlik veya konum hatası var | issues ve geography sayaçlarını inceleyin |
| blocked | İzin, dosya biçimi veya bölge uygun değil | Sorunu düzeltip ön kontrolü tekrarlayın |

Örneğin possible_axis_swap enlem ve boylam yer değiştirince noktanın seçilen bölgeye düştüğünü belirtir. Araç otomatik düzeltme yapmaz. location_conflicts, EXIF ile dış kayıt arasında inceleme gerektiren fark olduğunu gösterir. İki değer de korunur ve konum düzeltilip tekrar taranana kadar bu fotoğrafa harita noktası atanmaz.

Koordinat dosyası CSV, TSV, JSON veya JSONL olabilir. Başlıkları tanınmayan ek sütunlar için yalnızca gerekli alanları içeren ayrı bir örnek çıkarın. Dosya adları göreli olmalı. Örnek coordinates.csv içeriği aşağıdadır. Bu satır temsili bir konumdur.

    Dosya Adı;Enlem;Boylam;Yön Derece;gps_accuracy_m
    cadde/001.jpg;39,778906;30,51457;311;2

Ön kontrolde tüm koordinat dosyaları toplamda 10.000 kaydı geçmemeli. CSV, TSV ve JSONL dosyası başına 8 MB, JSON dizisi için 4 MB sınırı var. Büyük arşivin yalnızca örneğe karşılık gelen satırlarını kullanın. İzin ve veri kontrolünden sonra

    python -m robotready.lake scan @ayar
    python -m robotready.lake run @ayar
    python -m robotready.lake status @ayar
    $env:ROBOTREADY_LOCAL_PREVIEW = "1"
    python -m robotready.local

**Eskişehir pilotunu aç → Yerel kamera noktaları → Görüntüleri incele** yolunu izleyin. Kişisel arşiv açıkken tünel veya genel demo kullanmayın. Fotoğraflarda yüz ve plakalar bulanıklaştırılmaz. Şüpheli eşleşmelerde adayları kontrol edin. Kamera konumu nesnenin konumunu veya kaldırımın ölçüsünü göstermez.

Öntanımlı işlem modeli çalıştırmaz. Gerçek çıkarım için gerekli izin ve ağırlıklar hazır olduğunda ayrı sonuç dizininde ayarlara --mode apache ekleyin. Bu seçenek nesne algılama ve göreli derinlik içindir. Ticari olmayan araştırmada --mode research ayrıca SegFormer çalıştırır. Sazova için tüm işlemlerde --region osm_city_eskisehir_sazova kullanın ve haritada bölgeyi değiştirin. Bu sürüm bölgeler arası rota üretmez.

## Belirsiz konumları inceleme

Ön kontrol raporundaki **review_reasons** aynı fotoğraf için birden fazla neden sayabilir. Haritada bir kamera noktasını açtığınızda **Konum kontrolü** bölümünde Türkçe açıklamaları görebilirsiniz. Bu uyarılar en yakın harita çizgisiyle yapılan otomatik karşılaştırmaya aittir. Elle seçtiğiniz kesim ayrıca gösterilir.

- **competing_edges** birden fazla yolun GPS hata aralığında aday olabildiğini bildirir.
- **near_boundary** bölge sınırının hemen ötesinde görünmeyen bir yol olabileceğini bildirir.
- **junction** en yakın kesimin üç veya daha fazla komşusu olan bir düğüme bağlandığını gösterir.
- **missing_accuracy** ve **missing_heading** GPS hata payının ve çekim yönünün eksik olduğunu gösterir. Eksik bilgileri tahmin ederek doldurmayın.

Önceki sürümle oluşturulmuş bir arşivde yalnızca coğrafi eşleşmeleri yenilemek için aynı kaynak, izin, bölge, cihaz ve model ayarlarıyla şu komutu çalıştırın.

    python -m robotready.lake rematch @ayar

İşlem var olan görüntü sonuçlarını kullanır. Elle seçilen ve elle kaldırılan bağlantılar korunur. next_image sayısal bir değerse bir sonraki sayfa için örneğin `python -m robotready.lake rematch @ayar --image 101` kullanın. 101 yerine çıktıda verilen değeri yazın. next_image boş olduğunda tarama tamamlanmıştır. PAUSE dosyası varsa işlem bekler. Fotoğraf veya koordinat dosyası değiştiyse önce scan ve run işlemleriyle güncelleyin.

## 360° sokak fotoğrafları

Görüntüler tam küresel, 2:1 oranlı eşdikdörtgensel panorama ise ayrı bir örnek klasörü ve yeni sonuç dizini kullanın. Örnek ayarlar ve izinler için yukarıdaki adımları uygulayın.

    $env:ROBOTREADY_LAKE = "D:/Sonuc360"
    $ayar = @("--source", "D:/Ornek360", "--metadata", "D:/Belge360", "--limit", "5", "--panorama")
    python -m robotready.lake preflight @ayar

İzin ve bölgeyi kontrol ettikten sonra aynı ayarlarla scan ve run adımlarını çalıştırın. İzin dosyasındaki source_root görüntü klasörüyle aynı olmalı. Normal fotoğrafları ayrı işleyin. check_projection uyarısı yalnızca en-boy oranını bildirir. invalid_panorama durumunda dosyanın biçimini ve dönüşünü kontrol edin.

Haritada kamera noktasını açıp **360° bakış açısı** menüsünden bir yön seçin. 0° panoramanın ortası, 180° sağ ve sol kenarların birleştiği yöndür. Açılar pusula yönü değildir. Aynı nesne komşu açılarda tekrar görünebilir. Otomatik kesim ataması yapılmaz. Bulanık veya görünmeyen alanlardan genişlik ve bordür yüksekliği çıkarılmaz.

## Dosya adındaki koordinatları kontrol etme

Kurulumu yapılmış RobotReady klasöründe PowerShell açın. Örnek yolu fotoğraf klasörünün gerçek yoluyla değiştirin.

    cd backend
    ..\.venv\Scripts\python.exe -m robotready.lake names --source "D:/Eskisehir" --limit 100

Etkin Python ortamınız başka yerdeyse onun python.exe yolunu kullanın. İndirme devam ederken bu komut yalnızca o anda görünen adları sayar. Görüntüleri açmaz, dosya yazmaz ve indirmelerin tamamlandığını kontrol etmez. Sıra dosya sistemine bağlıdır. Tüm adları saymak için indirme sonrasında sınırı örneğin 200000 yapın. more_files varsa sayım kesilmiştir.

- images taranan görüntü adedi, parsed okunabilen koordinat çifti sayısıdır. lat-lon enlem önce, lon-lat boylam önce anlamına gelir. İki sıra da görülüyorsa önce grupları ayırın.
- ambiguous_order iki sıranın da mümkün olduğunu gösterir. unrecognized desteklenmeyen ad biçimini, multiple_values ikiden fazla ondalık adayını gösterir.
- inside_packs yalnızca yüklü harita dikdörtgenlerini sayar. outside_packs içindeki görüntüler Eskişehir'de olsa bile pilot sınırlarının dışına düşebilir.
- Örnek adlar temsili olarak 39.778906_30.514570.jpg ve 30.514570,39.778906.jpg biçimindedir. WGS84 ve eksen sırasını çekim ekibiyle doğrulayın. Sayım raporu isimleri ve konumları içermez.

Tamamlanmış ve izinli beş örneği ayrı klasöre kopyalayın. Yukarıdaki 360° ayarlarına, yalnızca enlem önceyse aşağıdaki satırı ekleyip ön kontrolü tekrar çalıştırın.

    $ayar += @("--filename-order", "lat-lon")
    python -m robotready.lake preflight @ayar

Boylam önceyse lon-lat kullanın. Tüm işlemlerde aynı ayarı ve yeni bir sonuç klasörünü kullanın. filename_rejected veya location_conflicts görüldüğünde kaynağı doğrulayın. Konum araca aittir. Kaldırım tarafı, pusula yönü ve GPS doğruluğu ad içindeki ondalık basamaklardan öğrenilemez.

Eskişehir → Kuzey pilotu için yeni bir sonuç dizininde tüm adımlara `--region osm_city_eskisehir_kuzey` ekleyin. Örneğin enlemle başlayan tam küresel görüntülerde ön kontrol için

    python -m robotready.lake preflight --source "D:/Ornek360" --metadata "D:/Belge360" --region osm_city_eskisehir_kuzey --panorama --filename-order lat-lon --limit 5

Merkez ve Kuzey alanları kısmen örtüşür. Sayıları toplamayın. no_nearby_edge yakın çevrede uygun yaya ağı kaydı bulunamadığını gösterir. Fotoğrafta görünen kaldırım haritada kayıtlı olmayabilir.

## Kayıtlı görüntüyü farklı robotlarla inceleme

İzinlerde hem previews hem inference açık olmalı. Yeni bir sonuç dizininde, seçtiğiniz model ve bölgeyle tüm komutlara aynı --overlays ayarını ekleyin. Apache modunda nesne kutuları, ticari olmayan araştırma modunda ayrıca SegFormer yüzeyleri saklanır. Dosya başına daha çok alan gerektirir. Önce birkaç örnekle sınayın. Panorama için önce bakış açısını seçin.

Haritada yerel kamera noktalarını açın. Kameraya basıp görüntü katmanını değiştirin. Kesim eşleştirmesi varsa ilgili kesimde Yerel gözlemler bölümünü açın. Robot profilini değiştirince kontrol önerileri kayıtlı sonuçlar üzerinden yenilenir. Kamera ile kesim eşleşmediyse görüntüden geçiş kararı verilmez. Puan kapsamını vurgula seçeneği eksik puan verisi olan çizgileri soluk gösterir.

İsteğe bağlı yerel benzerlik taraması için [işlem kılavuzunu](DATA_PIPELINE.md) izleyin. Bir görüntüye benzeyen başka bir sokaktan engel veya ölçüm taşınmaz.

## Kesime bağlanmamış kaldırım ipuçları

Bu katman bir fotoğrafı incelemek için kameranın konumunu gösterir. Yolun hangi yanında kaldırım olduğunu, ölçülerini veya bağlantılarını belirlemez. Haritada hiç nokta görünmemesi kaldırım bulunmadığını göstermez.

1. İzinli küçük örnekte mevcut scan ve run işlemlerini tamamlayın. Otomatik ipucu için ticari olmayan araştırma izni ve SegFormer içeren research modu gerekir. Apache ve off modlarında yalnızca insan incelemesiyle ipucu eklenebilir.
2. Daha önce işlenmiş bir arşivde aynı PowerShell ayarlarını ve ROBOTREADY_LAKE dizinini kullanın. Kaynak, model modu, bölge, panorama ve varsa --overlays seçimi arşivle aynı olmalı. Önce yedek alın. Örnekte @ayar, arşivi oluştururken kullanılan değişkendir.

       python -m robotready.lake sidewalks @ayar

   Bu işlem eski research kayıtlarını sonuçlardan dizine ekler. Görüntüleri tekrar açmaz. Üst düzey indexed o komutta eklenen kayıt adedidir. Mevcut --limit sınırına ulaşıldıysa aynı komutu indexed sıfır olana dek tekrarlayın. PAUSE dosyası işlemi durdurur. Yeni research işleri dizine otomatik eklenir.
3. Yerel önizleme açıkken Studio'da ilgili bölgeyi seçin. **Yerel kamera noktaları → Eşleşmemiş kaldırım ipuçları** seçeneğini açın. Turkuaz noktaya veya görüntü listesine basın. Bir panoramada ilgili açıya geçin. Piksel yüzdesi yalnızca karede modelin kaldırım etiketi verdiği alanı gösterir. Ortalama model puanı doğruluk oranı değildir.
4. Kaldırım etiketini kontrol etmek için kameranın sayısal kimliğini ve panoramadaki açıyı kullanın. Aşağıdaki 12 ve 180 örnek değerlerdir. Düz fotoğraflarda --yaw kullanmayın.

       python -m robotready.lake sidewalk-review @ayar --image 12 --yaw 180 --finding visible

   visible görüntüde kaldırım görüldüğünü kaydeder. not_visible ve uncertain o açıyı ipucu listesinden çıkarır. reset insan kararını kaldırıp mevcut model bulgusuna döner. Her kararın geçmişi saklanır. İncelemeyi değiştirdikten sonra katmanı tekrar açın. Bir kamera listeden çıkmışsa **Tüm kameralar** seçeneğinden erişebilirsiniz.

camera_records içindeki completed tamamlanmış kamera kayıtları, indexed dizine girenler, with_cues etkin ipucu olanlar, in_layer ise seçili paket içinde kesime bağlanmamış ve konumu bulunan ipuçlarıdır. Aynı içeriği taşıyan farklı kamera kayıtları ayrı sayılır. Birden fazla çekim açısı aynı kamerayı çoğaltmaz. Bu sayılar benzersiz kaldırım veya sokak sayısı değildir.

## Dosya konumları

İndirme sürerken konumlarına erişim izniniz olan klasörü kullanın. Fotoğrafları Git dizini dışında tutun. ZIP paketini yeni bir klasöre çıkarın. Önceden kurulmuş Python ortamı varsa `Kapsama-Baslat.cmd` önce paketin içindeki `.venv`, sonra kullanıcı klasörünüzdeki `robotready\.venv` dizinine bakar. İkisi de yoksa paketin kökünde PowerShell ile kurun.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
.\Kapsama-Baslat.cmd
```

1. İndirme klasörünü seçin. Başlatıcı enlem_boylam düzenini kullanır. Örneğin `39.800000_30.530000_202605.jpg` için son alan yorumlanmaz. Başlatıcı ilk taramada bekler. Model kurulumu gerekmez.
2. Terminalde yazan 127.0.0.1 adresini açın. 8765 doluysa yeni portu kullanın. Sayfayı tünelle paylaşmayın. Harita filtresindeki **Tüm konumlara git** düğmesine basın. Mobil görünümde önce filtreleri açın. İsterseniz Eskişehir pilotunu açıp tekrar tüm konumlara gidin. Yol verisi yalnızca yüklü bölgede çizilir.
3. Pembe kümeye basarak yakınlaşın. Tekil noktayı seçin veya **Görünen noktaları incele** listesini açın. Arama yarıçapını 15, 35, 75 veya 150 metreye ayarlayın. Açı, seçili noktadan komşuya kuzeyden saat yönünde hesaplanır. Çekim yönü ve sırası bilinmiyor. Yakındaki bir kamera farklı sokakta olabilir.
4. Başlatıcı her tamamlanan taramadan 120 saniye sonra yeniden tarar. Görünür sekmede açık katman 30 saniyede bir güncellenir. Yeni dizin eski nokta seçimini kapatır. İlk tarama boşsa dosyalar geldikten sonra **Tüm konumlara git** düğmesine tekrar basın. Kapatmak için terminalde Ctrl+C kullanın.

Özet, tüm klasör ve alt klasörlerdeki desteklenen uzantıları sayar. `.part` gibi geçici uzantılar atlanır. Son uzantısı şimdiden `.jpg` olan eksik veya bozuk dosyalar sayılabilir. Sayaç indirme ilerlemesini veya görüntü bütünlüğünü doğrulamaz. Tekrarlı koordinat, aynı noktadaki ilk dosyadan sonraki ek dosya sayısıdır. İçerik özdeşliği kontrol edilmez. Eski sonuç uyarısı görürseniz diskin bağlantısını kontrol edin.

Komut satırı alternatifi için ortamı etkinleştirin ve derlenmiş paketin `backend` dizininde çalıştırın. Boylam önce geliyorsa `lon-lat` seçin. Tek tarama için `--watch 0` kullanın.

```sh
python -m robotready.coverage --source "D:/Panorama" --filename-order lat-lon --watch 120
```

Bu aşamada fotoğraflar açılmaz, analiz kuyruğuna iş eklenmez. İndirme bitince kaynak ve izin bilgileriyle küçük bir örnek üzerinde ön kontrol yapın. Bütün arşivi doğrudan analize vermeyin.

### Pilot sınırlarının dışında harita

Yeni ZIP paketini ayrı bir klasöre çıkarın. Önceki sürüm açıksa kendi terminalinde Ctrl+C ile kapatın veya yeni terminalde çıkan farklı portu açın. Fotoğraf indiren uygulamayı kapatmanız gerekmez. Klasörü Dosya Gezgini'nde doğrudan `Kapsama-Baslat.cmd` simgesine bırakabilir veya çift tıklayıp seçebilirsiniz. Tarayıcı eski sayfayı gösteriyorsa Ctrl+F5 ile yenileyin.

- **Eskişehir geneline git** bölgesel altlık paketinde şehir merkezini ve çevresini gösterir. Pilot seçmek zorunlu değildir. Sokakların görünmesi için yakınlaşın.
- **Tüm konumlara git** klasördeki konumların tamamını ekrana sığdırır. Pembe dairelerdeki sayılar o kümedeki farklı konumların adedidir. Bir kümeyi seçerek yakınlaşın. Dosya konumları kutusunu kaldırarak yolları tek başına inceleyebilirsiniz.
- **Çevrimiçi sokak haritası** varsayılan olarak kapalıdır. Açarsanız tarayıcı görüntülenen alanın harita karelerini doğrudan tile.openstreetmap.org üzerinden ister. IP adresi ve yaklaşık görüntüleme alanı paylaşılır. Görüntüleriniz ve dosya adlarınız gönderilmez. Gizli konumlarla çalışırken bu seçeneği kapalı tutun.
- **Ağ kapsamına dön** seçili pilotu tekrar ortalar. Merkez, Sazova ve Kuzey ayrı analiz alanlarıdır. Pilot dışındaki gri veya beyaz sokak çizgileri yalnızca yön bulmaya yardımcı olur. Bir yolun görünmesi robotun geçebileceğini göstermez.

### Pilot kapsamı

Kapsama-Baslat.cmd ile klasörü seçin. Harita filtrelerinde Dosya konumları kutusunu açın, sonra Pilot kapsamı satırını genişletin. Özet tüm klasörü kapsar. Aynı koordinattaki dosyalar tek konumdur. Örtüşen pilot sayılarını toplamayın. En yoğun dış bölgeye git düğmesi pilotların dışında en çok farklı kamera konumu bulunan 0,01° kareyi açar. Tüm konumlar pilotlardaysa düğme görünmez. Bu karedeki sokakları analiz ağına almak için ayrıca OSM ağı hazırlanmalıdır.

### Tek tarama

Windows için **RobotReady-Studio** ZIP dosyasını yeni bir klasöre tamamen çıkartın. `Arsiv-Baslat.cmd`, `backend` ve `web` aynı klasörde bulunmalıdır. Eski iki dosyalı RobotReady-Arsiv güncellemesi tek başına açılırsa `No module named 'robotready.lake'` hatası verir. Bu modül Studio ile birlikte gelir. Tam paketi kullanın. Panorama klasörünü taşımanız gerekmez.

İndirme tamamlandığında Kapsama-Baslat.cmd penceresini Ctrl+C ile durdurun. Aynı Studio klasöründe `Arsiv-Baslat.cmd` dosyasına çift tıklayıp enlem_boylam sırasındaki panorama klasörünü seçin. Terminalde çıkan yeni yerel adresi açın. Harita filtrelerinden Tüm konumlara git düğmesini kullanın. Klasör değiştiğinde kapatıp tekrar seçin. Bu başlatıcı geçici dizini her açılışta yeniden kurar. Oturum boyunca klasörü tekrar taramaz. Studio kurulumu ve web derlemesi için üstteki Dosya konumları bölümünü kullanın.

Desteklenen dosya sayısı, farklı konumlar ile aynı konumdaki ek dosyalar ve koordinatı okunamayan dosyaların toplamıdır. Geçici .part dosyaları ve desteklenmeyen uzantılar dahil edilmez. Beklenen arşiv sayısıyla önce desteklenen dosya sayısını karşılaştırın. Fark varsa ana klasörü ve dosya uzantılarını kontrol edin. Aynı konumda farklı çekimler bulunabilir. Bu özetle dosya silmeyin. Pilot sınırları içinde sayılan konumlar henüz yollara atanmadı. Özet görüntüleri açmaz, arşivin eksiksiz olduğunu kanıtlamaz.

Diğer sistemlerde derlenmiş Studio’nun backend dizininden aynı denetimi çalıştırabilirsiniz.

```sh
python -m robotready.coverage --source "/path/to/panoramas" --filename-order lat-lon --watch 0
```

### Sokak kapsamı

1. Çevrimdışı sokak katmanlı Studio paketini yeni bir klasöre çıkarın. `Arsiv-Sokak.cmd` dosyasını açıp fotoğrafların bulunduğu klasörü seçin. Klasör harici diskte de olabilir. Eski inceleme oturumları gerekmez.
2. Terminalde yazan yerel adresi açın. Harita filtrelerinde **Tüm konumlara git** ve ardından **OSM sokak adayları · 25 m** seçeneğini kullanın. Filtre seçilen grubun konumlarına yaklaşır. Tüm konumlara git filtreyi sıfırlar.
3. **Konumsuz özeti indir** ile tüm arşivin sayılarını alın. `RobotReady-sokak-kapsami.json` içinde nokta, dosya adı, klasör yolu ve görüntü bulunmaz. Filtre, pembe noktaları etkiler. Yakın çekim incelemesi çevredeki tüm çekimleri, pilot özeti tüm arşivi kullanır.

| Grup | Yorum |
| --- | --- |
| Tek aday | 25 m içinde bir OSM yol kimliği bulundu. Otomatik atama yapılmaz. |
| Birden fazla aday | Kavşak, paralel yollar veya aynı sokağın farklı OSM parçaları olabilir. |
| Aday yok | Taranan katmanda yakın ana veya yerel yol çizgisi bulunamadı. Gerçekte yol bulunabilir. |
| Eksik harita | Arama alanındaki en az bir hücre eksik, bozuk veya işlem sınırını aşıyor. |

Sayılar farklı koordinatlara aittir. Aynı konumdaki dosyalar bir kez sayılır. Her grubun pilot dikdörtgenlerinin dışında kalan sayısı ayrıca verilir. 25 m sabit arama yarıçapıdır. GPS hatasını veya kaldırımın yerini ölçmez. Kamera yönü ve sokak tarafı bilinmiyor. Kaldırım, geçiş puanı veya rota üretilmez.

Kaynak kurulumunda `web/dist/assets/atlas/streets/index.json` ve ilgili bölgesel dosyalar gerekir. Bunlar yoksa `Arsiv-Baslat.cmd` ile konumları görebilirsiniz. Sokak kapsamı için backend dizininden eşdeğer komut aşağıdadır.

```sh
python -m robotready.coverage --source "/path/to/panoramas" --filename-order lat-lon --watch 0 --streets
```

Fotoğraflar açılmaz ve AI çalışmaz. Konum dizini geçicidir. Taşıma sonrası yeni klasörü seçin. Özel oturumu tünelle paylaşmayın. Çevrimiçi harita katmanını kapalı tutun.

### Coğrafi örneklem planı

1. Çevrimdışı sokak katmanlı Studio paketini yeni bir klasöre çıkarın ve `Arsiv-Orneklem.cmd` dosyasını açarak arşiv klasörünü seçin. Fotoğraflar açılmaz, mevcut 5/100 denemeleri ve yerel notlar değişmez, AI kuyruğuna hiçbir iş eklenmez.
2. Terminalde verilen yerel adresi açın. Harita filtrelerinde **Tüm konumlara git** ardından **Yalnızca örneklem planı** kutusunu işaretleyin. Seçilen konumlar turkuaz noktalarla gösterilir; **Örneklem filtresini sıfırla** veya **Tüm konumlara git** tüm konuma döner.
3. **Örneklem özetini indir (.json)** düğmesi `RobotReady-orneklem-plani.json` dosyasını üretir. Özet yalnızca yöntem, tohum, bütçe, aday/seçilen konum ve `0,01°` hücre sayıları, tabaka toplamları ve boş/eksik harita gruplarını içerir. Koordinat, sınır, hücre indeksi, dosya yolu, dosya adı ve nokta kimliği dışa aktarılmaz.

Kaynak kurulumunda backend dizininden eşdeğer komut aşağıdadır (isteğe bağlı `--streets-dir` ile ayrı sokak hücresi klasörü ve `--sample-seed` ile sabit tohum verilebilir):

```sh
python -m robotready.coverage --source "/path/to/panoramas" --filename-order lat-lon --watch 0 --streets --sample 1000
```

Pilot içi/dışı ve dört sokak grubu (`single`, `multiple`, `none`, `missing`) birleştirilerek 8 tabaka oluşturulur; çakışan pilotlardaki konumlar yalnızca bir kez sayılır. Küçük tabakanın artan kotası diğer tabakalara aktarılır. `0,01°` derece hücreleri eşit alanlı metrekare değildir. Seçilen 1.000 konum, 1.000 doğrulanmış kaldırım veya robot rotası anlamına gelmez; tabaka oranları şehir geneline doğrudan yansıtılmaz.

### Örneklem temsil ve hata denetimi

1. Çevrimdışı sokak katmanlı Studio paketinde `Orneklem-Denetle.cmd` dosyasını açıp arşiv klasörünü seçin. Bu başlatıcı mevcut 100’lük kontrol grubunu ayırarak (`--exclude-control`) yalnızca dosya adlarından konumsuz özet üretir; görüntüleri açmaz ve AI çalıştırmaz.
2. Kaynak kurulumunda `backend` dizininden JSON çıktı ve isteğe bağlı özel eşleştirme listesi için şu komutu kullanın (özel liste kaynak klasörün **dışında** olmalıdır):

```sh
python -m robotready.sample_audit --source "/path/to/panoramas" --filename-order lat-lon --streets --budget 100 --exclude-control --output sample-audit.json
```

3. İzinli alt kümede dosya başlığı, 2:1 oranı, yinelenen içerik, EXIF dönüşü ve konum çelişkisi saymak için `--inspect-headers` (gerekirse `--metadata /yol/rights-klasoru`) ekleyin. Geçerli `rights.json` doğrulaması olmadan hiçbir dosya açılmaz; AI çalıştırılmaz ve küçük görüntü kaydedilmez. `sample-audit-v1` çıktısında koordinat, sınır, dosya yolu, dosya adı ve içerik özeti yer almaz.

### Panorama denemesi

1. Kurulu Python ortamınızla tam **RobotReady-Studio** paketini kullanın. Önceki sunucuyu kendi penceresinde Ctrl+C ile kapatın. Yeni klasörde **Panorama-Dene.cmd** dosyasını çift tıklayın. Linux/macOS üzerinde derlenmiş Studio’nun backend dizininden Tk desteği bulunan Python ile `python -m robotready.panorama_trial` çalışır.
2. Tam küresel 2:1 panorama klasörünü seçin. Görüntülerin kaynağını ve yerel işleme ile türev önizleme yetkisinin dayanağını girin. Gizli bilgi girmeyin. Yalnızca yetkiniz varsa onaylayın. Erişim veya dosyaya sahip olma tek başına izin sağlamaz. Yazılım beyanınızı kaydeder, doğruluğunu bağımsız olarak teyit edemez.
3. Enlem_boylam biçimli adlar merkez pilotunun dikdörtgenine göre süzülür. Göreli dosya adlarının SHA-256 sıralamasında en küçük beş değer seçilir. Bu seçim temsili bir doğruluk örneklemi değildir. Dosya adları bir kez taranır. En fazla beş dosyanın içeriği okunur. Bozuk, döndürülmüş, 2:1 olmayan ve konumu çelişkili örneklerin yerine sıradaki dosyalar açılmaz. EXIF konumu varsa adla karşılaştırılır. Bu deneme ayrı bir koordinat tablosunu kullanmaz.
4. Terminaldeki yerel adresi açın. Varsayılan Studio Türkiye görünümünü korur. Deneme oturumu Eskişehir merkez pilotunu ve mavi kameraları açar. Bir noktayı veya **Yerel kamera noktaları → Görüntüleri incele** listesini seçin. **360° bakış açısı** menüsünden ya da önceki/sonraki açı düğmelerinden ilerleyin. 0° kaynak merkezidir. Altı yatay görünüm 60° aralıklı ve 80° görüş açılıdır. Yönler pusulaya göre ölçülmedi. En çok 30 farklı açı önizlemesi oluşur. Aynı içerik tek kez işlenir. Geçiş onayı ve model çıkarımı yoktur.
5. Önizlemeler, kaynak yolları, izin metni, özetlenmiş görüntüler ve konumlar Windows'ta `%LOCALAPPDATA%\RobotReady\Panorama5` altında, diğer sistemlerde LOCALAPPDATA tanımlı değilse kullanıcı dizininde RobotReady/Panorama5 altında kalır. Yüzler ve plakalar maskelenmez. Sunucuyu tünelle paylaşmayın. Çıktı veya izin dosyalarını göndermeyin. Oturumu Ctrl+C ile durdurun. Aynı kaynak dizini, seçim ve beyanla yeniden açıldığında dosyalar kontrol edilir ve tamamlanmış görünümler yeniden üretilmez. Dizin, seçilen adlar veya beyan değişirse ayrı sonuç klasörü oluşur. Kaynak arşivi taşımadan önce denemeyi kapatın.

Deneme tek işçi kullanır. 2:1 JPEG panoramalarda kaynak üst sınırı 16.384 × 8.192 pikseldir. Bu boyutta çözücüden 2.048 × 1.024 piksellik çıktı istenir. Küçültme sonrası JPEG kontrolündeki 8 milyon piksel sınırı aşılırsa işlem durur. JPEG dışındaki görüntülerde 32 milyon piksel sınırı korunur. Bu değerler toplam RAM tüketimini garanti etmez. Özellikle progressive JPEG dosyalarında çözücü ek bellek kullanabilir. 2:1 oranı tek başına projeksiyonu kanıtlamaz. Kartografik konum, çekim zamanı, yol genişliği ve kaldırım tarafı doğrulanmış kabul edilmez. Yapay zekâ için ayrı yetki ve ayrı sonuç dizini gereklidir.

Sentetik doğrulama için backend içinde `pytest -q tests/test_panorama_trial.py`, derlenmiş proje kökünde Playwright ve Chromium ile `python web/tests/panorama_trial_browser.py` çalıştırın. İkinci test klasör ve izin diyaloglarını sentetik bir beyanla değiştirir. Özel Python ve Chromium yollarını BACKEND_PYTHON ve CHROMIUM ile belirleyebilirsiniz.

#### 16K panorama yeniden denemesi

Eski sürümde 134.217.728 piksel uyarısı ve beş okunamayan görüntü gördüyseniz güncel tam paketi ayrı bir klasöre çıkartın. Panorama-Dene.cmd ile aynı kaynak klasörünü seçin ve geçerli izin bilgilerini yeniden girin. Eski veritabanını silmeyin. Aynı deneme dizini kullanıldığında yeni okuyucunun açabildiği dosyalar otomatik olarak tekrar kuyruğa girer. Fotoğrafları yeniden boyutlandırmanız gerekmez.

Okunamayan dosyalar biçim, boyut, küçültme, konum veya dosya erişimi hatası olarak özetlenir. Tek başına piksel sayısı dosyanın JPEG olduğunu veya bozuk olduğunu kanıtlamaz. Hata sürerse yalnızca terminaldeki sayıları ve hata türünü paylaşın.

### Yerel yüzey analizi

1. Önizleme denemesini Ctrl+C ile kapatın. Yeni tam Studio ZIP paketini yeni bir klasöre çıkarın. **Panorama-AI.cmd** dosyasını açın. **Panorama-Dene.cmd** AI kullanmayan sürümdür.
2. SegFormer-B0 ADE20K modelinin [NVIDIA lisansı](https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512) ticari olmayan araştırmayla sınırlıdır. Kullanımınız kapsam dışındaysa ilerlemeyin. Program ROBOTREADY_MODEL_DIR ayarını veya mevcut yerel kurulumu kullanır. Eksikse Windows başlatıcısı model ve ayarlar için yaklaşık 5 MB indirmeyi teklif eder. Onaylanırsa Hugging Face'e internet bağlantısı kurulur. Model dosyaları SHA-256 ile denetlenir. Görüntüler indirme işlemine dahil edilmez.
3. Aynı panorama klasörünü seçin. Gerçek kaynağı ve yerel AI, önizleme ve türev görüntü işlemlerine izin veren dayanağı belirtin. Bu izinler doğrulanmadıysa iptal edin. Yüz ve plakalar otomatik maskelenmez. Fotoğrafları, çalışma klasörünü veya localhost bağlantısını paylaşmayın.
4. Dosya adları ve klasör yapısı değişmediyse aynı merkez pilotu örnekleri seçilir. En fazla beş dosya, dosya başına altı bakış, tek CPU işçisi. Görüntüler birer birer işlenir. Tahmin katmanları, konumlar ve izin belgesi kullanıcı profilinde RobotReady/Panorama5/surface-v1 altında kalır. Yeniden başlatmada aynı kaynak, örnekler ve izin beyanıyla tamamlanan sonuçlar kullanılır. İşlem yarıda kesildiyse son tamamlanmayan panorama baştan işlenebilir. Kaynağı koruyun.
5. Terminaldeki yerel adresi açın. Mavi kamera noktasını veya **Görüntüleri incele** listesini seçin. **360° bakış açısı** menüsünden bir açı seçin, ardından **Görüntü katmanı → Yüzey sınıfları** seçin. Önceki ve sonraki açı düğmeleri seçili katmanı korur. Mavi kaldırım, mor yol, sarı basamak, turuncu olası engel etiketidir. Bunlar kalibre edilmemiş görsel tahminlerdir. Model nesne kutusu veya metrik ölçü üretmez.
6. Kaldırım ipucu sayacı benzersiz görüntü içeriklerinin açılarında modelin özetinde kaldırım etiketi bulunanları sayar. Özet en az %0,5 piksel payına sahip ilk 12 sınıfı içerir. Görüş alanları örtüşür. Sıfır bulgu, kaldırımın bulunmadığını kanıtlamaz. Kamera konumu ve tahminler hiçbir yolu geçişe açmaz. Süre tarama ve model başlatmayı da içerir. Önbellekten açılan oturumu ilk analizle karıştırmayın.

Diğer platformlarda CPU modelini kurmak için araştırma koşullarını kontrol ettikten sonra backend dizininde etkin Python ortamıyla `python -m robotready.providers.vision.setup_model --weights-only` komutunu kullanabilirsiniz. Deneme komutu `python -m robotready.panorama_trial --surface`. ROBOTREADY_ALLOW_RESEARCH=0 veya ROBOTREADY_PUBLIC_DEMO=1 olduğunda bu deneme çalışmaz. Tarayıcı testinde TEST_SURFACE=1 gerçek modelle sentetik görüntüler kullanır.

### 100 panoramalık yerel AI denemesi

1. Beşli denemede görüntü ve katmanları kontrol edin. Eski sunucuyu Ctrl+C ile kapatın. Tam Studio ZIP dosyasını yeni klasöre çıkartın ve **Panorama-100.cmd** dosyasını açın. Windows'ta önceki Python ve model dizinleri aranır. Diğer sistemlerde backend dizininden `python -m robotready.panorama_trial --surface --benchmark` kullanın.
2. Aynı arşivi seçin. Görüntüleri yerel olarak işleme ve türev üretme izninin bu daha geniş örneği de kapsadığını doğrulayın. SegFormer ağırlıkları yalnızca ticari olmayan araştırma içindir. Uygunluk devam ediyorsa kaynak ve izin bilgilerini öncekiyle aynı biçimde girin. Koşullar değiştiyse güncel bilgileri kullanın. Beyanınız değişince eski sonuçlar taşınmaz.
3. Program Eskişehir merkez pilot sınırları içindeki enlem_boylam adlarını tarar. Göreli dosya adı özetlerine göre en fazla 100 dosya seçer. Arşiv değişmediyse ilk beş ad önceki denemeyle aynıdır. Geçersiz dosyanın yerine yeni bir dosya açılmaz. Sonuçlar şehrin tamamını temsil etmez.
4. Yüzlük deneme `%LOCALAPPDATA%\RobotReady\Panorama5\surface-100-v1` altında kendi dizinini kullanır. İlk beşli denemeye yazmaz. İlk çalıştırmada kaynak, izin, model, ağ sürümü, dosya yolu, dosya içeriği ve türevlerin varlığı eşleşirse önceki AI çıktıları alınır. Coğrafi adaylar yeniden hesaplanır. Eski konum düzeltmeleri ve elle yapılan değerlendirmeler taşınmaz. Eski analiz bulunamazsa işleme sıfırdan başlar.
5. Terminalde dosya kontrolünden sonra işlem sırası ilerler. Ctrl+C ile durdurabilirsiniz. Aynı klasör, dosya seçimi ve izin beyanıyla aynı başlatıcıyı tekrar açın. Dosyalar yeniden kontrol edilir. Tamamlanan çıkarımlar yeniden kullanılabilir. Yarım kalan panorama baştan işlenebilir. Bilgisayar uykuya geçerse çalışma bekleyebilir.
6. Terminalde yeni verilen yerel adresi açın. Önceki penceredeki port farklı olabilir. Mavi kameraların açılarını ve **Yüzey sınıfları** katmanını inceleyin. Yüzler ve plakalar maskelenmez. Sunucuyu tünelle paylaşmayın.

**Sayaçlar**

- Önceki oturumdan hazır sayısı yalnızca yüzlük dizindeki tamamlanan kayıtları gösterir. Beşli denemeden alınan analiz sayısı bu oturumda içe aktarılan benzersiz sonuçlardır.
- Yeni analiz, bu çalıştırmada yeni kaydedilen benzersiz içerik sonucudur. Aynı içeriğe sahip birden fazla kamera tek analiz kullanabilir. 100 ayrı içeriğin tamamı işlenirse 600 ayrı açı oluşur. Tekrar eden açıların görüş alanları örtüşür.
- Kuyruk hızı, yeni analiz sayısını kuyruk süresine böler. Süreye işçi hazırlığı ve coğrafi karşılaştırma dahildir. Kaynak taraması ve kontrolü yalnızca toplam sürede yer alır. Yeni analiz yoksa hız gösterilmez.
- En yüksek RAM, ölçülebiliyorsa sunucu başlamadan önce Python işleminin gördüğü en yüksek yerleşik bellek miktarıdır. Sonuç boyutu yüzlük çalışma dizinindeki sonuç dosyalarının toplamıdır. Tarayıcı belleği ve kaynak arşiv bu sayılara girmez.
- Yakında yol adayı yok sayısı yüklü yaya ağındaki arama yarıçapına göredir. GPS hassasiyeti bilinmiyorsa yarıçap 25 metredir. Belirsiz eşleşmede en az bir aday vardır fakat kamera görüşü ve kaldırım tarafı doğrulanmamıştır. İki durumda da görüntüden otomatik geçiş kararı üretilmez.

**Tekrarlanabilir kontrol** · Backend dizininde `REAL_VISION=1 pytest -q tests/test_panorama_trial.py` önbellek ve kesinti testlerini içerir. Proje kökünde `TEST_BENCHMARK=1 python web/tests/panorama_trial_browser.py` kurulu model ve Chromium ile 100 sentetik kamera kaydını test eder. Bu testte hız için altı farklı sentetik görüntü kullanılır. Model başarımı ölçülmez.

### Kayıtlı panorama ve sokak adayları

1. Önceki yerel sunucuyu Ctrl+C ile kapatın. Çevrimdışı Eskişehir sokaklarını içeren tam Studio ZIP'ini yeni klasöre çıkartın. Önceki yüzlük denemeyi çalıştıran Windows hesabını kullanın.
2. **Panorama-Sokak.cmd** dosyasını açın. Birden fazla deneme varsa numarayla seçin. İzin ve ticari olmayan araştırma koşulları sürüyorsa E yazıp Enter'a basın. Kaynak klasörü seçilmez. Bu başlatıcı yeni görüntü işleyemez.
3. Program `%LOCALAPPDATA%\RobotReady\Panorama5\surface-100-v1` içindeki sonuçları, izin kaydını ve ağ sürümünü kontrol eder. Orijinal görüntülerin içeriği yeniden doğrulanmaz. Ekrandaki sonuçlar önceki çalışmaya aittir. Kesilmiş bir denemede yalnızca tamamlanmış kameralar gösterilir.
4. CMD'deki yeni yerel adresi açın. Bir mavi kamera noktasını veya görünür kamera listesinden bir kaydı seçin. Görüntünün altında **OSM sokak adayları** bölümünde bir çizgiye tıklayın. Harita kameraya yaklaşır ve seçimi mor kesikli çizgiyle gösterir. Tekrar tıklayınca vurgu kalkar. Kameralar ve önizlemeler özeldir. Adresi dışarı açmayın.
5. Sonucu paylaşmak isterseniz yalnızca toplam sayaçları paylaşın. Özel görüntüleri, konumları, dosya adlarını veya izin belgesini paylaşmanız gerekmez.

**Sayaçların anlamı**

- Pilot yaya ağı sınırlı sayıda kesim içerir. Burada eşleşmeyen bir noktada çevrimdışı sokak çizgileri bulunabilir. Geçiş durumunu belirlemek için ayrıca yaya altyapısı bilgisi gerekir.
- Sokak sayacı 25 metre içindeki farklı OSM yol kimliklerini sayar. Aynı isimde birden fazla parça çıkabilir. Listede en yakın beş parça gösterilir. Eksik harita hücresi olan kameralar ayrı sayılır. Tek aday bile otomatik bağlanmaz.
- Son satır yaya adayı bulunmayan kameraların kaçında en az bir sokak adayı çıktığını söyler. Bu oran, eşleştirme doğruluğunu ölçmez. Kamera GPS hatası, çekim yönü ve kaldırım tarafı hâlâ belirsiz olabilir.
- Çizgi seçimi yalnızca inceleme içindir. Fotoğraf gözlemini bir sokağa yazmaz. Puanlar, yaya eşleşmeleri ve rotalar aynen kalır. Kaynak koddan derlemede bölgesel hücre paketi yoksa tam Studio ZIP'ini kullanın.

Test için bölgesel sokak paketi, yerel model ve Chromium ile proje kökünden `TEST_BENCHMARK=1 TEST_STREETS=1 python web/tests/panorama_trial_browser.py` çalıştırılabilir. Test 100 sentetik konumu hazırladıktan sonra orijinal klasörü yeniden adlandırır ve kayıtlı sonuçlardan sokak seçimini, açıları ve segmentasyon katmanını kontrol eder.

### Açı bazında yerel inceleme

**Panorama-Incele.cmd** tamamlanmış denemenin küçük görüntülerini açar. Fotoğraf klasörünü taramaz, modeli yeniden çalıştırmaz. Önceki **Panorama-Sokak.cmd** varsayılan olarak yalnızca okur. Diğer sistemlerde backend klasöründen `python -m robotready.panorama_streets --notes` kullanın.

1. Eski pencereyi Ctrl+C ile kapatın. Studio ZIP'ini yeni bir klasöre çıkartın ve **Panorama-Incele.cmd** dosyasını açın. Kayıtlı denemeyi seçip izniniz devam ediyorsa E ve Enter'a basın. Terminalin verdiği yerel adrese gidin. Bu adresi tünelle paylaşmayın.
2. **Görüntüleri incele** ile listeyi açın. Önce notu olmayan tek adaylı kayıtlar görünür. Kamerayı ve ardından belirli bir açıyı seçin. Genel panorama görünümünde not kaydedilmez.
3. Önizlemeden başlayın. Kaldırımı görüyorsanız **Kaldırım görünüyor**, görünmüyorsa **Görünmüyor**, karar veremiyorsanız **Belirsiz** seçin. Bir aracın kapattığı bölüm için belirsiz seçimi uygundur. Görünmeyen bir kaldırımın olmadığı sonucunu çıkarmayın.
4. Görüntüdeki sokağı ayırt edebiliyorsanız ilgili OSM çizgisini seçin. Mor kesikli çizgiyi haritadan kontrol edin. En yakın yol her zaman doğru yol değildir. Emin değilseniz sokak seçmeden not kaydedebilirsiniz. Bölgesel hücre eksikse sokak bağlantısı kaydedilemez.
5. Yalnızca görünür kaldırım ve seçilen yol için haritadaki tarafı belirtebilirsiniz. Örneğin doğu-batı doğrultusundaki bir caddenin üst kenarı kuzeydir. Bakış açısı coğrafi yön vermez. İki taraf da görünüyorsa veya konumdan emin değilseniz **Bilinmiyor** seçin.
6. **Notu kaydet** ile kaydedip onay mesajını bekleyin. Kaydetmeden açı, katman veya kamera değiştirirseniz taslak kaybolur. Mevcut notu değiştirebilir veya **Notu kaldır** ile geçerli kararı temizleyebilirsiniz. Eski kararlar yerel geçmişte saklanır.
7. **Tüm deneme kameraları** ile yakınlaştırmayı geri almadan tüm listeye dönün. Tek ve çok adaylı gruplar ayrı sayılır. Sayı, belirsiz dahil en az bir aktif notu olan kameraları gösterir. Altı açının hepsinin doğrulandığı anlamına gelmez.

Kayıt yeri ilgili denemenin `results/assessments/street-notes-v1.sqlite` dosyasıdır. Dosya yerel ve özeldir. Aynı Windows hesabında aynı denemeyi yeniden açın. Model, görüntü, konum veya harita adayları değiştiğinde eski notlar yeni görüntüye taşınmaz. Kaynak fotoğraflar, otomatik eşleşmeler, model çıktıları, robot puanları ve rotalar değişmez. İki sekme aynı açıya yazdıysa kaydetmeden önce açıyı yeniden açın.

Önerilen ilk kontrol tek adaylı beş ve çok adaylı beş kamerada birer açı incelemektir. Bu küçük örnek iş akışını sınar. Şehir geneli doğruluk ölçümü için bağımsız etiketler ve temsili örnekleme gerekir.

Tarayıcı testi bölgesel harita, yerel model ve Chromium ile `TEST_BENCHMARK=1 TEST_STREETS=1 TEST_NOTES=1 python web/tests/panorama_trial_browser.py` komutuyla çalışır.

### İnceleme raporu

1. Önceki CMD penceresini Ctrl+C ile kapatın. Yeni Studio ZIP'ini ayrı bir klasöre çıkartın. Aynı Windows hesabında **Panorama-Incele.cmd** dosyasını açın. İzniniz sürüyorsa E ve Enter'a basın. CMD'de o an yazan yerel adrese gidin. Fotoğraf ve model dosyalarını taşımanız gerekmez.
2. Eskişehir pilotunda **Yerel kamera noktaları** açıkken **İnceleme raporu** düğmesine basın. Harita yakınlaştırılmış olsa da rapor kayıtlı denemenin tamamını kapsar. Okuma modunda rapor kapalıdır.
3. **Sıradaki inceleme** altındaki kamera düğmesine basın. Önce orijinal açı önizlemesini inceleyin. Yön değiştirilebilir. Sokağı ayırt edebiliyorsanız seçin. Kaldırım gözlemini kaydedin. Sokak veya taraf bilinmiyorsa boş bırakın. **Notu kaydet** onayından sonra **Rapora dön** ile güncel sayıları alın.
4. İlk kontrol için tek adaylı beş ve çok adaylı beş ayrı kameradan en az birer açı yeterlidir. Mevcut notlar da sayılır. Belirsiz bir not ilerlemeye dahildir. Hedefe ulaşmak doğru eşleşmenin doğrulandığı anlamına gelmez.
5. **Sayısal özeti indir (.json)** düğmesi `RobotReady-inceleme.json` dosyasını üretir. Raporu paylaşmak isterseniz bu dosya yeterlidir. Kamera listesi ve yerel veritabanı özel kalır.

**Seçim yöntemi** · Rapor yalnızca henüz notu olmayan, önizleme dosyası ve harita adayları bulunan kameraları önerir. Daha az incelenen gruptan başlayıp gruplar arasında geçiş yapar. Çok adaylılarda en yakın iki mesafe farkının küçük ve büyük olduğu durumlar dönüşümlü seçilir. Gösterilen mesafeler eşitse bu kamera sona bırakılır. Önerilen açı kamera sıra numarasına göre seçilir. Modelin tahminini kullanmaz. Bu örnekleme rastgele veya şehri temsil eden bir örnekleme değildir.

**Sokak uyumu** · Payda, birden fazla adayın olduğu, ilk iki mesafenin farklı göründüğü, sokak seçimi yapılmış ve kaldırım kararı belirsiz olmayan notlu açılardır. Pay, seçilen OSM çizgisinin en yakın çizgi olduğu açılardır. Aynı sokak ismi birden fazla çizgiye ait olabilir. Kullanıcının gördüğü aday sırası tercihi etkileyebilir. Sıfır karşılaştırmada oran hesaplanmaz.

**Kaldırım ipucu** · SegFormer'ın kayıtlı özetindeki kaldırım etiketi, aynı açının insan notuyla karşılaştırılır. Etiketin özet dışında kalması mümkündür. Yalnızca modelin veya yalnızca insanın işaretlediği açılar ayrıca sayılır. Görünmeyen kaldırım, kaldırımın olmadığı anlamına gelmez. Bağımsız saha etiketi, model doğruluğu ve geçiş onayı sağlanmaz.

### Sokak seçilmemiş açılar

İlk beşer kamerayı incelemiş olsanız da sokak karşılaştırması için yeterli seçim bulunmayabilir. Raporda `agreement: null` görünmesi karşılaştırılabilecek kayıt olmadığını gösterir.

1. Tam Studio paketini yeni klasöre çıkartın. Önceki denemeyi çalıştırdığınız Windows hesabında **Panorama-Incele.cmd** dosyasını açın. Önceki denemeyi seçin. Yerel kullanım izni sürüyorsa E ve Enter ile devam edin. Fotoğraflar tekrar analiz edilmez. İndirdiğiniz JSON dosyasını uygulamaya yüklemeniz gerekmez.
2. **İnceleme raporu** → **Sokak seçilmemiş açılar** bölümünden bir kayıt açın. Yalnızca birden fazla sokak adayı bulunan, kaldırımı görünüyor veya görünmüyor diye not edilmiş, sokak seçilmemiş ve küçük önizlemesi bulunan açılar açılabilir. Tek adaylı kameralarda ve belirsiz notlarda sokak seçmeniz gerekmez.
3. Üstteki açıyı karşılaştırmak için **Aynı kameranın diğer açılarına bak** bölümünü açabilirsiniz. Yönler aynı panoramadan gelir. Bu bölümdeki açılar notun hedefini değiştirmez. 0° kuzey kabul edilmez.
4. Bir adaya tıklayınca mor çizgi haritada vurgulanır. Adaylar alfabetik sıralanır ve kamera mesafeleri yazılmaz. Bir OSM çizgisini ayırt edebiliyorsanız **Sokak seçimini kaydet** ile aynı açıdaki mevcut nota ekleyin. Kaldırım kararı korunur. Taraf bilgisi üretilmez. Kayıt hâlâ kişisel bir gözlemdir. Yaya ağı, robot puanı ve rota değişmez.
5. Emin değilseniz **Kaydetmeden dön** düğmesini kullanın. Bu durumda kayıt listede kalır. Tüm sokakları seçmeniz gerekmez. Eşit gösterilen ilk iki mesafe oran hesabına alınmaz.

Paylaşılabilecek JSON yalnızca toplu sonuçları içerir. Liste yerel deneme dosyalarından yeniden oluşturulur. Fotoğraflar, kamera numaraları, sokak isimleri ve koordinatlar dışa aktarılmaz.

### Referans kümesi taslağı ve belirsizlik denetimi

Paralel sokaklar, kavşaklar ve karşı kaldırımlar gibi zor durumlarda otomatik eşleştirmenin çekinmesini ölçmek için `robotready.reference_eval` aracı kullanılır. Bu araç AI çalıştırmaz, yön bilgisi uydurmaz ve ardışık noktalardan kronolojik araç izi çıkarmaz.

1. Kayıtlı yüzlük denemedeki aktif insan notlarından (`street-notes-v1.sqlite`) Git ve kaynak klasörleri **dışında** özel bir taslak (`reference-set-v1`) çıkarmak için `backend` dizininden çalıştırın:

```sh
python -m robotready.reference_eval export-notes --trial "/yerel/surface-100-v1/<ozet>" --streets-dir "../web/dist/assets/atlas/streets" --output "/ozel/referans-taslak.json"
```

   Aktarılan kayıtlarda `panorama=true`, `heading=null`, `expected_action="abstain"` ve `expected_flags=[]` korunur. `reset` notları atlanır. Geçici kategorileri (`parallel_streets`, `intersection`, `opposite_sidewalk`, `single_street`) elle doğrulayın. Bu özel taslağı Git deposuna eklemeyin.

2. Dosya şemasını doğrulamak ve konumsuz değerlendirme özeti (`reference-eval-v1`) üretmek için:

```sh
python -m robotready.reference_eval validate --file "/ozel/referans-taslak.json"
python -m robotready.reference_eval evaluate --file "/ozel/referans-taslak.json" --region osm_city_eskisehir --streets-dir "../web/dist/assets/atlas/streets" --output "/paylasilabilir/referans-ozet.json" --fail-on-false-auto
```

   Çıktı yalnızca toplu sayaçları ve oranları içerir; `case_id`, koordinat, segment/OSM yolu kimliği, not metni, dosya adı ve yol bilgisi yazılmaz. Sentetik test (`synthetic_fixture`) ile insan doğrulamalı (`human_verified`) kayıtlar aynı dosyada karıştırılamaz. Hatalı otomatik atama veya yanlış kesim eşleşmesi oluşursa `--fail-on-false-auto` `2` çıkış kodu döndürür.

### Harici diske taşıma (`lake relocate`)

Arşiv veya harici disk yolu değiştiğinde tamamlanmış işleri ve insan incelemelerini kaybetmeden `index.sqlite` içindeki kaynak bağlantısını güncellemek için `backend` dizininden çalıştırın (öncesinde `backup` alın ve çalışan işçiyi kapatın):

```sh
python -m robotready.lake relocate --source "E:/YeniPanorama" --home "D:/Sonuc" --metadata "E:/YeniBelge"
```

- `relocate`, özel `store.lock` kilidini alır; yeni dizinlerin Git dışında, birbirinden ayrık ve güvenli olmasını denetler.
- Yeni `rights.json` belgesi `source_root` dışındaki tüm izin alanlarında eski kayıtla birebir eşleşmelidir. İşlem hattı, ağ, cihaz veya model sürümü (`pipeline_hash`) değiştiyse taşıma reddedilir; yeni model sürümü her zaman ayrı bir çalışma alanı ister.
- Dizindeki kayıtlı SHA-256 özetine sahip tüm dosyalar yeni konumda var olmalı ve özetleri eşleşmelidir. Kesinti sonrası kalan `running` satırları `pending` durumuna döner. Çıktı ve `events` kaydında mutlak yol veya dosya adı yazılmaz.

### Bölgesel OSM birleştirme ve topoloji denetimi (`network_audit`)

Gösterim amaçlı araç yolu çizgilerini otomatik yaya kenarına çevirmeden bölgesel OSM paketlerini denetlemek ve kayıpsız birleştirmek için `backend` dizininden çalıştırın:

```sh
python -m robotready.network_audit inspect --pack osm_city_eskisehir --strict-integrity
python -m robotready.network_audit merge --packs osm_city_eskisehir osm_city_eskisehir_kuzey osm_city_eskisehir_sazova --strict-integrity
python -m robotready.network_audit audit-file --file "../data/osm/sultanahmet_micro_osm.json" --dataset-id osm_istanbul_sultanahmet_micro --pedestrian-only --strict-integrity
```

- `--strict-integrity`, çift kesim kimliği, öz-döngü, sıfır/negatif uzunluk, eksik uç düğüm, çıplak araç yolu, `sidewalk=separate` yolu veya uyumlu işaretlenmiş merkez çizgisi bulunursa `2` çıkış kodu döndürür. Eksik düğümler üzerinden yapay köprü kurulmaz.

### Çok profilli rota karşılaştırması ve tek tip şehir doğrulaması (`city_verify` / `Sehir-Dogrula.cmd`)

- Harita görünümünde iki nokta seçip **Profilleri bu rotada karşılaştır** (`#compare-routes`) düğmesine bastığınızda aynı rota farklı robot profillerinde yeniden değerlendirilir; durum, mesafe, doğrulanmamış kesim sayısı/uzunluğu, darboğaz ve tahmini enerji görünür. **Karşılaştırmayı indir (.json)** (`#compare-routes-export`) düğmesi `RobotReady-rota-karsilastirma.json` (`route-compare-v1`, `routing_verified=false`) çıktısını indirir.
- Windows üzerinde tam Studio paketinden tek tıkla tüm paketlenmiş şehir kesitlerini üç aşamalı kapıdan geçirmek için **`Sehir-Dogrula.cmd`** dosyasını açın.
- Komut satırı eşdeğerleri (`backend` dizininden):

```sh
python -m robotready.city_verify --all-packs --strict
python -m robotready.city_verify --osm-file "../data/osm/sultanahmet_micro_osm.json" --dataset-id osm_istanbul_sultanahmet_micro --strict
```

  Her iki komut da (1) topoloji bütünlüğü (`display_lines_promoted=0`), (2) Türkiye düzlem zarfı içinde sentetik çekinme yoklamaları (`0` hatalı otomatik atama) ve (3) katı + keşif çok profilli rota karşılaştırmasını çalıştırır; `routing_verified=false` ve `ground_truth_for_city=false` sabit kalır.

### Windows'a dönüş kontrol listesi (sıralı adımlar)

Gerçek arşiv ve yerel kayıtlı notlarla çalışmaya döndüğünüzde aşağıdaki sırayı izleyin; **1.000 gerçek görüntüye** geçmeden önce yalnızca koordinatsız özetleri değerlendirin:

1. **`Arsiv-Sokak.cmd`** çalıştırın → haritada **OSM sokak adayları · 25 m → Konumsuz özeti indir** ile yalnızca toplam sayıları içeren `RobotReady-sokak-kapsami.json` çıktısını alın. *(Özel: yerel disk yolları ve harita görünümü paylaşılmaz.)*
2. **`Arsiv-Orneklem.cmd`** çalıştırın → **Yalnızca örneklem planı → Örneklem özetini indir (.json)** ile `RobotReady-orneklem-plani.json` (`sample-plan-v1`) özetini alın. *(AI kuyruğu açılmaz, mevcut 5/100 denemeler değişmez.)*
3. **`Orneklem-Denetle.cmd`** çalıştırın → 100'lük kontrol grubunu ayrı tutarak (`--exclude-control`) temsil, çeşitlilik ve (yalnızca geçerli `rights.json` ile istenirse `--inspect-headers`) dosya hata özetini (`sample-audit-v1`) inceleyin. *(Özel manifest ayrı ve kaynak klasörün dışındadır.)*
4. **`reference_eval export-notes` / `validate` / `evaluate`** komutlarını kayıtlı `street-notes-v1.sqlite` notları üzerinde çalıştırın → **Özel taslak** (`/ozel/referans-taslak.json`) Git ve kaynak dışında kalır; yalnızca konumsuz **`referans-ozet.json`** (`reference-eval-v1`) paylaşılabilir.
5. **`Sehir-Dogrula.cmd`** çalıştırın → paketlenen tüm şehir kesitlerinin üç aşamalı kapıdan (`GEÇTİ`, `exit 0`) geçtiğini doğrulayın. İsterseniz haritadaki `#compare-routes-export` ile **`RobotReady-rota-karsilastirma.json`** çıktısını inceleyin.


