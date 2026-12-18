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
