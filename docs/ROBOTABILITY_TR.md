# RobotReady için üç araştırma projesinden çıkarımlar

## Yarışmada gösterilecek soru

Aynı kaldırımda, yalnızca robot profili değiştiğinde hangi kesimlerin kararı değişiyor? Kararı vermek için hangi ölçüm eksik? Bu iki soruyu aynı coğrafi kapsamda yanıtlamak, haritadaki renklerin nedenini görünür kılar. Türkiye’de ilk olma veya rakiplerde bu özelliklerin bulunmadığı yönünde bir iddiamız yok.

## Cornell Tech · Robotability

[CHI 2025 makalesi](https://doi.org/10.1145/3706598.3714009) · [Harita](https://robotability.cornell.edu/map) · [Araştırma deposu](https://github.com/IRL-CT/robotability-nyc/tree/981cb2125d2497bfd64e55cc0096fa8d4e639b0a) · [Web uygulamasının hesap kodu](https://github.com/IRL-CT/robotability/blob/2cee2cd76b10773165bcfac301441e529095318c/pipeline/cluster/score_core.py)

İki ayrı kaynak var. İlk depodaki survey_processing/calculate_weights_ahp.py anketlerden ağırlık çıkarıyor ve tutarlılık ihlallerini kontrol ediyor. README, 2023 sonunda New York'ta çekilmiş sekiz milyon araç kamerası görüntüsünden yaya dağılımı çıkarıldığını belirtiyor. Web uygulamasının incelenen sürümünde pedestrian_density girdisi belediyenin beş seviyeli yaya talebi haritasından geliyor. Aynı çalışmanın farklı sürümlerini karşılaştırırken veri tarihini ve girdi tanımını kaydetmek gerekiyor.

Uygulama 19 göstergeyi yön, normalleştirilmiş değer ve ağırlık çarpımlarının toplamıyla puanlıyor. Kesim puanı nokta puanlarının ortalaması. Kodda yüzey durumu için ortalama doldurma, kaldırım rampası sayısı için sıfır doldurma ve bazı eksikleri toplamda atlama bulunuyor. Bunlar fiziksel eşiklere uygulanırsa dar bir geçiş gözden kaçabilir. Türkiye için New York ağırlıklarını aktarmadık. İlave bir araştırma endeksi ileride ayrı, sürümlü ve kalibre edilmiş bir senaryo olarak karşılaştırılabilir.

[Araştırma lisansı](https://github.com/IRL-CT/robotability-nyc/blob/981cb2125d2497bfd64e55cc0096fa8d4e639b0a/License.txt) MIT izin metni içeriyor. Web deposundaki [MIT dosyası](https://github.com/IRL-CT/robotability/blob/2cee2cd76b10773165bcfac301441e529095318c/LICENSE) farklı bir telif sahibi belirtiyor. Depo lisanslarını harita ve görüntü kaynaklarına genelleme. RobotReady'de üçüncü taraf kodu kopyalanmadı.

## UW Makeability Lab · RampNet

[Makale](https://arxiv.org/abs/2508.09415) · [Kod ve değerlendirme düzeltmesi](https://github.com/ProjectSidewalk/RampNet/tree/861a4d0bf280c9e0b6052cbd9333e3e091a7c3ef) · [Eşleme](https://github.com/ProjectSidewalk/RampNet/blob/861a4d0bf280c9e0b6052cbd9333e3e091a7c3ef/rampnet/metrics.py) · [Model](https://huggingface.co/projectsidewalk/rampnet-model) · [Veri kartı](https://huggingface.co/datasets/projectsidewalk/rampnet-dataset)

Araştırmacılar kamu rampa konumlarından 210 binden fazla panoramada otomatik etiket üretiyor. Bu etiketleri elle doğrulanmış referans veriyle ayırmak önemli. Depodaki Temmuz 2026 düzeltmesinde bir tahminin iki rampaya doğru sayılabildiği ve tekrarlı tahminlerin yanlış pozitiflere eklenmediği açıklanıyor. Güncel greedy_match her tahmini en fazla bir sahipsiz etikete atıyor ve yatay çevrim seçeneği sunuyor.

Önerilen deney, izinli 100 Eskişehir panoramasında ayrı insan etiketleriyle başlar. Çift rampalı köşeler, kaldırım olmayan yerler, örtülü alanlar ve görüntünün sağ-sol birleşim çizgisi örneklenir. Altı perspektifin örtüşen bulgularını panorama koordinatına geri taşı. Aynı tahmini iki kez doğru sayma. Kamera merkezine göre açıyı kuzey yönüyle karıştırma. Mahalle veya sokak gruplarını ayırarak eşik ayarı ile son testi bağımsız yürüt. Hassasiyet, duyarlılık, yinelenen tespit ve belirsiz örnek sayılarını raporla. Görülen rampa, doğrulanmış rampa eğimi veya basamak yüksekliği sağlamaz.

Kod MIT. Hugging Face model ve veri kartlarında MIT etiketi görüldü. Google görüntülerinin işlenmesi veya yeniden dağıtımı için ayrıca yetki gerekir. Bu aşamada Street View görüntüsü, eğitim verisi ve model ağırlığı indirilmedi.

## NYU VIDA · Tile2Net

[Çalışma](https://www.sciencedirect.com/science/article/pii/S0198971523000133) · [Kaynak ve kurulum](https://github.com/VIDA-NYU/tile2net/tree/c737a4e8c8b907ee3c80739673c67140ce95483d) · [PedNet](https://github.com/VIDA-NYU/tile2net/blob/c737a4e8c8b907ee3c80739673c67140ce95483d/src/tile2net/raster/pednet.py)

Havadan çekilmiş coğrafi referanslı karoları sınıflandırıyor. PedNet sınıflandırılmış poligonlardan kaldırım ve geçit çizgileri oluşturuyor. Girdi için Türkiye’de kullanım hakkı açık, yeterli çözünürlükte ortofoto gerekir. Araç panoramalarını doğrudan bu modele vermek uygun olmaz. Depo CUDA uyumlu PyTorch ve coğrafi veri bağımlılıkları istiyor. BSD-3-Clause kod lisansı var. [Birinci](https://doi.org/10.6084/m9.figshare.33315570.v1) ve [ikinci](https://doi.org/10.6084/m9.figshare.33315558.v1) ağırlık kayıtlarının Figshare v1 API yanıtlarında lisans alanı boştu. Toplam dosya boyutu yaklaşık 889 MB. Kullanım koşulları doğrulanmadan entegrasyon yapılmadı.

İleride küçük bir ortofoto alanında aday geometrileri OSM'den ayrı tut. İnsan referansına göre kesintisizlik, yanlış yol birleştirme ve geçit uçlarının doğruluğunu değerlendir. İncelenmemiş adayları katı rota grafiğine ekleme.

## RobotReady uygulaması ve ölçüm

Pilotu açıp **Robotları karşılaştır** düğmesine basın. Karşılaştırma açıldığı andaki görünüm veya seçili dikdörtgen sabit kalır. Mevcut alan analizi gibi kesim kutusunun merkezi içerideyse kesimin tamamı sayılır. Gizlenmiş katmanlar da hesaba katılır. Yeni alan için paneli yeniden açın. A mevcut profil, B seçilen ikinci profildir. Aynı kesim kimlikleriyle iki deterministik değerlendirme eşleştirilir. Harita A renklerini korur. Durumu veya rengi değişen kesimler mavi kesik çizgiyle vurgulanır. Sıralama uzunluğa göredir. Fotoğraf ve model çıkarımı çağrılmaz. Fark uzunluğu, değişen kayıtların uzunluk toplamıdır ve kullanılabilir güzergâh uzunluğu değildir.

Merkez pilotunun tümü için /v1/map/network çıktılarıyla karşılaştırma yapıldı.

| Gösterge | Dar robot | Geniş robot |
|---|---:|---:|
| İki yan payıyla gerekli genişlik | 75 cm | 110 cm |
| Azami eğim | %8 | %5 |
| Azami basamak | 3 cm | 2 cm |
| Uyumsuz kesim | 61 | 61 |
| Yetersiz kanıt | 2.778 | 2.778 |
| Net genişlik kontrolü belirsiz | 2.839 | 2.839 |
| Bağlantı kontrolü belirsiz | 0 | 2.839 |

Dar profil bağlantı gerektirmediği için son satır sıfırdır. Bu sonuç kapsama ölçümü değildir. Eğim ve basamak da her iki profilde 2.839 kesimde belirsiz. Her iki profil varsayımsal. Aynı etiketler iki robotun eşit hareket kabiliyetini göstermez. Demo için kayıtlı zeminlerden birini dışlayan özel bir senaryo profili oluşturun. Yeniden karşılaştırın, değişen kesimi seçin ve bunun varsayımsal politika değişimi olduğunu açıklayın. İlk saha verisi önceliği net genişlik, eğim ve basamak için bağımsız ölçümlerdir.
