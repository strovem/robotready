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
