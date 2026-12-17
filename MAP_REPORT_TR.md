# RobotReady harita sürümü uygulama raporu

Bu rapor 89bde67 sürümüne aittir. Yeni ağ kapsamı ve bulgular için [harita araştırmasına](MAP_SOURCES_TR.md) bakın.

## Kapsam

Çalışma 0586a30 birleşik v0.5 dalından ayrılan feature/map-first-studio üzerinde yapıldı. Ana dal değiştirilmedi. Yerel web sunucusu, tarayıcı ve paket davranışı test kapsamındadır. Buluttaki canlı kurulum ve fiziksel robot doğrulaması bu sonuçlara dahil değildir.

## İşlem günlüğü

| İşlem | Amaç ve sonuç |
|---|---|
| Başlangıç denetimi | Mevcut API, robot profilleri, modeller, kanıt, harita ve ağ kodu incelendi. Değişiklik öncesi 163 Python testi ve dört web testi geçti. |
| Türkiye verisi | Geofabrik OSM dosyasının MD5 özeti yayıncı ile karşılaştırıldı. Natural Earth arazi görseli ve vektörleri yerel genel görünüm için hazırlandı. 81 il ve 908 ilçe odak kaydı eklendi. İlçe eşleştirmesi yaklaşık, liste eksik olabilir. |
| Eskişehir paketi | Ulusal dosyayı uygulama belleğine almamak için şehir merkezinin bir bölümü ayrıldı. 30,495–30,547 doğu ve 39,754–39,795 kuzey aralığındaki tam yollar kullanıldı. Sınırı geçen yollar kesildiğinde yapay bağlantı oluşmasın diye dışarıda bırakıldı. |
| Veri servisleri | İki şehirlik veri önbelleği ve mevcut SQLite RTree ile istek üzerine yükleme eklendi. Rota ile harita aynı veri kümesini ve karar motorunu kullanıyor. Bağlamdaki yol çizgileri otomatik kaldırım sayılmıyor. |
| Harita | Leaflet ve yerel varlıklarla Türkiye görünümü, il ve ilçe odağı, pilot sokak ve adres araması, yakınlaştırma, iki köşeyle alan seçimi, açık ve koyu tema eklendi. |
| Robot ve kanıt | Hipotetik profil düzenleyicisine yükseklik eklendi. Profil değişince kararlar yeniden hesaplanıyor. Yükseklik ve dönüş için çevresel açıklık bilinmiyor. Seçili yolun veri kaynağı ve eksikleri sağ panelde inceleniyor. |
| Alan analizi | Görünüm veya seçilen dikdörtgendeki kesim merkezleri sayılıyor. Renk katmanını kapatmak paydaları değiştirmiyor. Seçim rotayı sınırlandırmıyor. |
| Rota | Harita tıklaması en yakın görünür ağ düğümüne en çok 80 m içinde bağlanıyor. Alternatifler, dışlanma gerekçeleri, belirsiz mesafe ve isteğe bağlı enerji senaryosu gösteriliyor. |
| Görüntü ve laboratuvar | Model katmanları yardımcı panele alındı. Tam v0.5 araştırma paneli /studio adresinde korundu. Görüntü tahminleri doğrulanmış fiziksel ölçüm olarak yazılmıyor. |
| Güvenlik düzeltmesi | 40 basamaklı taş kaplı merdiven artık merdiven olarak değerlendirilir. Malzeme bilgisi korunur. Özel, müşteri veya izin gerektiren düğümlere bağlı kesimler yetkisiz senaryoda dışlanır. Kısıtlar aynı yolun uzaktaki kesimlerine yayılmaz. |
| Dağıtım | Windows başlatıcı eski derlemede harita yoksa yeniden derler. ZIP doğrulayıcı harita, laboratuvar, gerçek pilot ağı ve 8765 doluyken yedek portu denetler. |

## Ölçülen pilot sonuçları

Ağ toplamı 40,889 km ve 2.711 kesimdir. Her iki hazır robot profili için 61 uyumsuz, 2.650 kanıtı yetersiz kesim bulunur. 36 kesimde erişim kısıtı ve 29 kesimde yüzey uyumsuzluğu vardır. Dört kesimde her iki neden birden geçerlidir. Sert kontroller karar verebilen kesimlerde engel saptadı. Ağırlıklı puan için gerekli sayısal ölçütlerin ortalama kapsamı sıfırdır. Bu sayı OSM geometrisinin doğruluğunu veya il genelinin hazırlığını ölçmez.

Örnek koridor OSM_N_6602157166 ile OSM_N_8745779184 arasındadır. Dar robotun katı modunda rota yoktur. Keşif için 40 Wh/km yalnızca hesap örneğidir. Batarya tüketimi ölçülmedi.

| Aday | Uzunluk | Doğrulanmamış uzunluk | Tahmini enerji |
|---|---:|---:|---:|
| 1 | 354,81 m | 354,81 m | 14,19 Wh |
| 2 | 377,12 m | 377,12 m | 15,08 Wh |
| 3 | 389,61 m | 389,61 m | 15,58 Wh |

Bu üç aday operasyonel geçiş önerisi değildir. Veri yetersiz olduğunda puana dayalı darboğaz sıralaması üretilemez. Öncelikli eksikler net genişlik, eğim, basamak ve fiziksel engel ölçümleridir.

## Tekrarlama

[Kurulum ve deneme adımları](README.md) ile [veri kaynakları, ODbL ve paket üretimi](MAP_FIRST.md) belgelerine bakın. Üçüncü taraf harita API anahtarı gerekmez. Çevrimdışı paket modeli içermez. Daha geniş ölçek için tek paket başına 5.000 kesim sınırının ötesinde bölgesel parçalama ve parçalar arası rota bağlantısı gereklidir.

## Son test turu

166 backend testi ve dört web testi geçti. İki bağımlılık kullanımdan kaldırma uyarısı alındı. Chromium ile masaüstü ve mobil görünümde harita ve laboratuvar akışları gerçek modeller kurulu ortamda ve ağırlıklar bulunmayan ortamda tekrarlandı. Tıklamayla uç seçimleri, katı mod, üç keşif seçeneği, enerji, profil etkisi, alan analizi, arama ve segment inceleme doğrulandı. Windows üzerinde yerel bir oturum testi yapılmadı.
