# RobotReady yerel arşiv başlangıcı

1. Önce kurulum için ana README dosyasını izleyin. Kaynak klasöründeki görsellere ve konumlarına erişim, analiz ve türev görsel üretme haklarını ayrı ayrı doğrulayın. Gerçek arşivin tamamını kullanmayın. İlk aşama en fazla 100 örnektir.
2. Windows örneğinde D:/Ornek görüntü klasörü, D:/Belge izinler ve konum kayıtları, D:/Sonuc özel işlem dizinidir. Üçünü de Git ve web klasörleri dışında tutun. D:/Ornek içeriği değişmez.
3. D:/Belge/rights.json içinde source, source_root, license, authorization, local_processing, previews ve inference alanlarını kullanın. source_root örnekte D:/Ornek olmalı. Belge gerçek izinleri yansıtmalı. Önizleme ve model izni ayrı ayrı etkinleştirilir. [Veri sözleşmesine bakın](FOUNDATION.md).
4. Konumları D:/Belge/coordinates.csv içine path,lon,lat,accuracy_m,heading,captured başlıklarıyla koyabilirsiniz. path alanı görüntü klasörüne göre göreli yol, lon boylam, lat enlem olmalı. Bilinmeyen değerleri boş bırakın. Koordinat dosyası yoksa araç desteklenen EXIF konumlarını arar.

Etkin Python ortamında backend dizininden PowerShell ile ilk deneme

    $env:ROBOTREADY_LAKE = "D:/Sonuc"
    $ayar = @("--source", "D:/Ornek", "--metadata", "D:/Belge", "--limit", "100")
    python -m robotready.lake discover @ayar

İzinler eksikse işlem burada durmalı. Çıktıda rights boşsa veya izin kapsamı belirsizse analiz yapmayın. İzin kontrolünden sonra

    python -m robotready.lake scan @ayar
    python -m robotready.lake run @ayar
    python -m robotready.lake status @ayar
    $env:ROBOTREADY_LOCAL_PREVIEW = "1"
    python -m robotready.local

**Eskişehir pilotunu aç → Yerel kamera noktaları → Görüntüleri incele** yolunu izleyin. Kişisel arşiv açıkken tünel veya genel demo kullanmayın. Fotoğraflarda yüz ve plakalar bulanıklaştırılmaz. Şüpheli eşleşmelerde adayları kontrol edin. Kamera konumu nesnenin konumunu veya kaldırımın ölçüsünü göstermez.

Öntanımlı işlem modeli çalıştırmaz. Gerçek çıkarım için gerekli izin ve ağırlıklar hazır olduğunda ayrı sonuç dizininde ayarlara --mode apache ekleyin. Bu seçenek nesne algılama ve göreli derinlik içindir. Ticari olmayan araştırmada --mode research ayrıca SegFormer çalıştırır. Sazova için tüm işlemlerde --region osm_city_eskisehir_sazova kullanın ve haritada bölgeyi değiştirin. Bu sürüm bölgeler arası rota üretmez.
