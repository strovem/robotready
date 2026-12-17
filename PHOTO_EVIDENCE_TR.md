# Eskişehir fotoğraf incelemesi

## Kullanım

1. **Eskişehir pilotunu aç → Fotoğraf arşivi** ile dokuz kamera noktasını görüntüleyin. Arşiv özetleri çevrimdışı çalışır. Bir kaydı seçtiğinizde 25 m arama çemberi ve en yakın on ağ kesimi görünür.
2. [Kaynak ve lisans listesi](web/src/atlas/commons/CREDITS.md) ile birlikte orijinal Wikimedia küçük görselleri pakete dahildir. İnternet bağlantısı gerekmez. Fotoğrafı Commons’ta açmak için kaynak bağlantısına tıklayın.
3. Kendi izinli görseliniz için **Görüntü** panelinden fotoğraf seçin. Yerel sunucuda GPS araması için düğmeye basın. Yakın kesimler arasından fotoğrafta gördüğünüz yolu elle belirleyin. GPS yoksa haritada bir kesime tıklayıp **Kesime fotoğraf ekle** ile başlayın.
4. Kurulu gerçek modeli seçip analizi çalıştırın. Uygun görürseniz özeti kesime oturum notu olarak ekleyin. Aynı kesime yeni not eski notun yerini alır. Notu silmek için **Notu kaldır** düğmesini kullanın. Sayfa yenilendiğinde tüm yerel notlar kaybolur.

Yükleme sınırı 5 MiB. Ham görüntüler ve GPS verileri veritabanına kaydedilmez. HTTP dosya işleme kitaplığı yüklemeyi geçici diske alabilir. Kişisel fotoğrafları yalnızca güvendiğiniz yerel sunucuya gönderin. Genel demoda özel dosya yüklenemez.

## Kaynaklar ve ölçüm sınırları

[Wikimedia Commons](https://commons.wikimedia.org/) konum aramasından 2012, 2015 ve 2024 tarihli dokuz örnek seçildi. Üç fotoğraf Dosseman, beş fotoğraf Zeynel Cebeci tarafından [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) ile, bir fotoğraf Handebahartol tarafından [CC0](https://creativecommons.org/publicdomain/zero/1.0/) ile paylaşılmıştır. [Kaynak kaydı](data/manifests/eskisehir_photos.json) dosya sayfa numaralarını, tarihleri, yazarları, lisansları, kamera koordinatlarını, 960 piksel önizleme adreslerini ve özet değerleri içerir. Kaynak sayfası https://commons.wikimedia.org/?curid= adresinin sonuna sayfa numarası eklenerek açılır.

Yakınlık için SQLite RTree üzerinde bir çevreleyen dikdörtgen sorgulanır. Adaylar kamera noktasından her doğru parçasına yerel düzlemdeki yaklaşık en kısa mesafeye göre sıralanır. Kamera açısı, görüş alanı, GPS hatası ve görüş engelleri bilinmiyor. 25 metre bir arama tercihidir. Konumsal hata sınırı değildir. Örneğin Köprübaşı 06 kaydında 15 kesim bu alana girer. Hiçbir kayıt kendiliğinden bir kesime bağlanmaz.

[YOLOS-Tiny](https://huggingface.co/Xenova/yolos-tiny) gerçek nesne algılayıcısı çalıştırıldı. Dokuz fotoğrafın sekizinde en az bir algılama döndü. Sayılar nesne kutuları olup tekil kişi, güncel engel veya doğruluk ölçümü olarak kullanılamaz. Model sürümü, zaman, sınıf ve güven her [arşiv sonucunda](data/osm/atlas/osm_city_eskisehir.photos.json) yer alır. Yaya ağı © OpenStreetMap katkıcıları, [ODbL 1.0](https://www.openstreetmap.org/copyright). Fotoğraf tahminleri net genişlik, eğim, basamak veya rota uygunluğu üretmez.

## Yeniden üretim

Depo kökünde backend ortamını ve YOLOS ağırlıklarını hazırlayın. Paketlenmiş görselleri kullanın. Aşağıdaki komutlar Linux ortamında çalışır.

```bash
(cd backend && python -m robotready.providers.vision.setup_model --detector)
export PYTHONPATH=backend
python scripts/photo_archive.py web/src/atlas/commons
```

Üretici betik dosya özetini kontrol eder. Değişmiş dosyayı otomatik kabul etmez. Ağ paketi değişirse en yakın kesimler yeniden hesaplanmalıdır. Fotoğraf testleri güncel geometri ile arşiv eşleşmelerini karşılaştırır.
