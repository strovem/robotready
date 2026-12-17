# Eskişehir'de robot geçişi için harita kaynakları

## Önce nereyi incelemeli?

| OSM kaydı | Ölçüm için aday uzunluk | Haritadaki kanıt |
|---|---:|---|
| [Kaldırım halkası](https://www.openstreetmap.org/way/944661606) | 937,4 m | Ayrı kaldırım çizgisi, parke taşı |
| [Porsuk Bulvarı](https://www.openstreetmap.org/way/137806687) | 696,2 m | Yaya yolu, asfalt, bisiklet kullanımına açık |
| [Ortak yol halkası](https://www.openstreetmap.org/way/944661609) | 662,9 m | Beton, yaya ve bisiklet alanları ayrılmamış |

Uzunluklar haritalanmış çizgiden hesaplandı. Bir halka turunun uzunluğu iki nokta arasındaki en kısa mesafe değildir. OSM kayıtları zamanla değişebilir. Sonuçlar paketlenmiş anlık görüntüye aittir.

**Eskişehir pilotunu aç → İnceleme adaylarını keşfet** ile profilinize göre en uzun on kesintisiz parçayı bulun. Mor kesikli çizgiler 448 kesim ve 7,65 km tutuyor. Bunlar yetersiz kanıt sınıfının alt kümesidir. Harita alanı seçimi Analiz panelindeki toplamları değiştirir. Aday listesi pilotun genelini kapsar.

Adaylar yalnızca yaya erişimi açık, kaplaması asfalt, beton, parke taşı veya genel sert kaplama olarak kayıtlı, profilce engellenmemiş yaya ve patika çizgileri ile açık yaya izni olan bisiklet yollarından seçilir. İşaretli bariyer, bordür, geçit ve kötü yüzey durumları elenir. Bitişik kenarlar sadece aynı OSM yolu içinde birleştirilir. Fiziksel açıklık, eğim, basamak, engel yokluğu, işletme izni veya anlık durum doğrulanmış sayılmaz. Bu sıralama bir başarı olasılığı değildir.

## İncelenen uygulamalar

- [AccessMap, University of Washington](https://tcat.cs.washington.edu/accessmap/) eğim, rampa, geçiş ve hareket tercihlerine göre rota oluşturuyor. OpenSidewalks yaklaşımından yaya çizgilerini araç yollarından ayrı tutma ve kullanıcı profiline göre filtreleme fikrini aldık.
- [Project Sidewalk](https://makeabilitylab.cs.washington.edu/project/sidewalk/) çevrimiçi harita görüntüleri, insan etiketleri ve bilgisayarlı görüyü birleştiriyor. Eskişehir için bu servisten doğrulanmış değerlendirme alınmadı. Görüntü lisansı olmadan Street View verisi kopyalanmadı.
- [Starship](https://www.starship.xyz/our-robots/) kaldırımlarda ve yol geçişlerinde kamera, radar ve ultrasonik algılama kullanıyor. Kullanılan ticari haritanın sağlayıcısını bu sayfadan doğrulayamadık. Statik verinin anlık engelleri yakalayamayacağını dikkate aldık.
- [Overture Transportation](https://docs.overturemaps.org/guides/transportation/) segment ve bağlantı noktalarıyla çalışıyor. Ana kaynak OSM, ek kaynaklar arasında TomTom da var. Aynı OSM çizgisini ikinci bağımsız ölçüm olarak saymamak için kaynak eşleştirilmeden birleştirmedik.
- [Odunpazarı Kent Rehberi](https://odunpazari.bel.tr/projeler/dijital-projeler/kent-rehberi-haritasi) ve [Odunpazarı Belediyesi Hamamyolu projesi](https://odunpazari.bel.tr/projeler/yesil-bir-odunpazari-icin-projeler/hamamyolu-park-ve-meydan-duzenlemesi-projesi) yerel inceleme kaynaklarıdır. Hamamyolu düzenlemesi belgelenmiş. Bazı OSM çizgilerinde Hamam Yolu Caddesi konut yolu olarak kayıtlı. Ad benzerliği kesim eşleşmesini kanıtlamaz. Yeniden kullanılabilir kaldırım sınırları ve ölçüm lisansı doğrulanamadığından belediye haritası kopyalanmadı.

## İkinci coğrafi veri katmanı

[Copernicus GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) ayrı bir yüzey yüksekliği haritasıdır. Yaklaşık 30 m çözünürlüklü hücreler çatıları ve bitki örtüsünü içerebilir. Bu nedenle robot uyum puanını değiştirmez. Veri ve lisans [kaynak kaydında](data/manifests/eskisehir_dsm.json) bulunur. Kaynaktaki GeoTIFF ile depo kökünde GDAL kullanarak `bash scripts/map_elevation.sh DOSYA.tif` komutu katmanı yeniden üretir.

produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

Yaya ağı © OpenStreetMap katkıcıları, [ODbL 1.0](https://www.openstreetmap.org/copyright). [İçe aktarma ve yeniden üretim](MAP_FIRST.md).
