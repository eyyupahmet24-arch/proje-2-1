# Proje 2.1 · Teknik proje raporu

**Türkçe Vikipedi için sıkıştırılmış ters dizin ve arama motoru**

| Öğrenci numarası | Ad ve soyad |
|---|---|
| 2409111047 | Eyyüp Ahmet Karakaya |

15 Aralık 2026

[Teslime hazır akademik rapor (PDF)](output/pdf/Arama21-Teknik-Proje-Raporu.pdf) · [GitHub deposu](https://github.com/eyyupahmet24-arch/proje-2-1) · [Kurulum ve demo](README.md)

## Özet

Bu çalışmada 709.174 Türkçe Vikipedi makalesini 89 parçaya dizinleyen yerel bir bilgi erişim sistemi geliştirildi. Sistem, belge kimliği farklarını Variable Byte ile kodlayan kalıcı ters dizini, Boole yürütmeyi ve BM25 sıralamasını birleştirir. 333 sorguluk deneyde biçimler bağımsız metin taramasıyla aynı adayları verdi. Atlama işaretçileri sıcak sorgu ortancasını 14,134 ms’den 10,612 ms’ye düşürürken p95’i 69,235 ms’den 70,406 ms’ye çıkardı. Tam dizindeki 146,7 milyon işlenmiş tokenden 3,66 milyon benzersiz terim elde edildi. 1.000 uzun Türkçe sorgunun ilk model koşusunda Qwen3.5-4B 732, Gemma 4 E4B 533 tam eşleşme verdi. 225 Cranfield sorgusunda terim birleşimi ve BM25, 0,30569 MAP ve 0,30167 nDCG@10 elde etti. Masaüstü uygulaması belge sonuçlarını, Boole adımlarını ve BM25 puan katkılarını gösterir.

**Anahtar sözcükler.** Bilgi erişimi, ters dizin, Variable Byte, atlama işaretçisi, BM25, Zipf, Heaps.

## Amaç, kapsam ve araştırma soruları

Arama 2.1, Türkçe Vikipedi makalelerini yerel bir ters dizinde arayan bilgi erişim sistemidir. Projenin çekirdeğini metin ön işleme, Gap + Variable Byte (VB) sıkıştırması, atlama işaretçili Boole yürütme ve BM25 sıralaması oluşturur. Komut satırı ve masaüstü uygulaması aynı dizini kullanır. Masaüstü arayüzünde aday sayısı, küme işlemlerinin ara sonuçları ve BM25 terim katkıları incelenebilir.

Çalışma dört soruya odaklanır. Sıkıştırma ve atlama aynı DocID kümesini korurken disk, bellek ve sorgu süresini nasıl etkiler? Dizin terimlerinin frekans dağılımı ile sözlük büyümesi Zipf ve Heaps modellerine ne ölçüde uyar? Türkçe bir istek hangi koşullarda yürütülebilir bir Boole planına dönüşür? Terimlerin birleşimi ile toplanan adayları BM25 ile sıralamak, etiketli koleksiyonda ne kazandırır?

## Deney tasarımı ve ölçütler

| Değerlendirme | Başarı ölçütü | Denetim veya karşılaştırma |
|---|---|---|
| Boole yürütme | Sıralı DocID dizilerinin birebir eşitliği | Küçük örneklerde Python kümeleri, ölçek deneyinde kayıtlı metinlerin ters dizinden bağımsız taranması |
| Sıkıştırma ve atlama | Disk baytı, çözülen DocID, sıcak p50/p95 ve bellek profili | Aynı belgelere ve sorgulara u32, Gap + VB ve VB + Skip uygulanması |
| Dil istatistikleri | Frekans-sıra eğimi, sözlük büyüme üssü ve log ölçekte R² | Aynı belgelerde normalleştirilmiş yüzey biçimleri ve dizin terimleri. Tam dizinde kayıtlı TF ve belge uzunlukları |
| Türkçe aday kapsamı | Küçük hedef başlık listelerindeki bulunan belge oranı | Aynı ihtiyaç için dar ve geniş sorgu |
| Sorgu yorumlama | Beklenen DocID kümesine tam eşleşme, Jaccard, plan reddi ve yorumlama süresi | Aynı hedefler üzerinde kurallar, yerel modeller ve eşleştirilmiş alt kümelerde diğer modeller |
| Belge sıralaması | MAP, nDCG@10 ve adaysız sorgu sayısı | Cranfield ilgililik etiketleri ve üç aday toplama/sıralama kolu |

Doküman boyutu ve DocID sayısı ayrı ölçülür. Bir terimin koleksiyon sıklığı toplam TF, belge frekansı ise o terimin görüldüğü belge sayısıdır. Sorgu süresinde p50 ortancayı, p95 gözlemlerin %95’inin altında kaldığı eşiği gösterir. Her tablonun örneklem ve süre kapsamı ilgili fazda belirtilir. Otomatik test sayıları art arda alınan geliştirme anlık görüntüleridir. Üretilen sorgu ve liste çifti sayıları, tek bir testin içinde tekrarlanan örnekleri de içerir.

## Algoritma ve mimari

| Bileşen | Uygulama |
|---|---|
| Veri aktarımı | XML akışlı okunur. Ana makale alanı seçilir, yönlendirmeler dışarıda bırakılır ve Viki işaretlemesi temizlenir. Koleksiyon, yeniden açılabilen dizin parçalarına bölünür. [Aktarım](arama21/wiki.py) |
| Metin çözümleme | Başlık ve gövde tokenları dil ayarına göre normalleştirilir, durak sözcükler ayıklanır ve Snowball gövdeleme uygulanır. Yeni Türkçe dizinler il adlarını koruyan ayarı manifestte saklar. [Çözümleyici](arama21/text.py) |
| Ters dizin | Terim sözlüğü belge frekanslarını ve disk ofsetlerini tutar. Sıralı DocID listeleri düz 32 bit veya DocID farkları üzerinden Variable Byte ile kodlanır. Ayrı TF akışı ve belge uzunlukları sıralamaya girdi sağlar. [Disk yapısı](arama21/storage.py). [Kodlayıcı](arama21/codec.py) |
| Boole yürütme | Ayrıştırıcı parantezleri ve `NOT > AND > OR` önceliğini uygular. Doğrusal `AND` kesişimi iki sıralı listeyi tarayarak O(n+m) zamanda çalışır. Uygun kesişim ve fark işlemleri VB atlama tablolarını kullanabilir. [Ayrıştırıcı](arama21/query.py). [Küme işlemleri](arama21/postings.py) |
| BM25 sıralama | Boole adayları veya işlenmiş sorgu terimlerinin birleşimi puanlanır. Varsayılan k₁=1,2 ve b=0,75 kullanılır. IDF, ln(1 + (N − df + 0,5)/(df + 0,5)) ile hesaplanır. Parçalı dizinde N, df ve ortalama belge uzunluğu koleksiyon ölçeğindedir. [Sıralayıcı](arama21/ranking.py) |

### Dizin kurulumu ve sorgu yolu

Wikimedia XML → ana makale seçimi ve wikitext temizleme → başlık ve gövde çözümleme → parça ters dizinleri → koleksiyon manifesti. Bir Boole sorgusunda çözümleyici terimleri dizin biçimine getirir, ayrıştırıcı mantık ağacını kurar ve her parça yerel DocID listesini üretir. Motor parça taban ofsetlerini ekleyerek koleksiyon kimliklerine geçer. Sıralama istendiğinde adaylar BM25 ile puanlanır. Belge metni yalnız görüntülenmesi gerektiğinde Zstd kaydından açılır.

Örnek olarak [81, 86, 90, 101] listesi [81, 5, 4, 11] farklarına dönüşür. Dört değer birer VB baytına sığar ve ham u32 ile gereken 16 bayt, bu örnekte dört bayta iner. Bu örnek yalnız DocID akışını gösterir. Gerçek dizin tabloları sözlük, frekans ve belge deposunu da kapsar. Kesişimde iki imleçten küçük DocID’yi gösteren ilerler. Eşitlikte DocID sonuca eklenir ve iki imleç de ilerler. [Manning, Raghavan ve Schütze, böl. 2 ve 5](https://nlp.stanford.edu/IR-book/)

BM25(d, q) = Σ IDF(t) × TF(t,d) × (k₁ + 1) / [TF(t,d) + k₁ × (1 − b + b × |d| / avgdl)]

Toplam, sorgunun olumlu ve benzersiz terimleri üzerinden alınır. |d| işlenmiş belge uzunluğu, avgdl koleksiyon ortalamasıdır. k₁ terim tekrarının katkısını doyuma ulaştırır. b uzunluk normalizasyonunun ağırlığıdır. Başlık ve gövde aynı TF akışını besler. En yüksek k puan sınırlı bir yığında tutulur. Puanı olmayan salt olumsuz sorgular artan DocID ile gösterilir. [Robertson ve Zaragoza, 2009](https://doi.org/10.1561/1500000019)

## Fazlar ve teslim durumu

| Faz | Doğrulanmış çıktı | Açık kapsam |
|---|---|---|
| [0 · Fizibilite](#faz-0--fizibilite) | Gerçek dökümden 1.500 makalelik kodlama ve atlama pilotu | İngilizce Vikipedi ölçek deneyi |
| [1 · Temel motor](#faz-1--temel-boole-motoru) | Türkçe ve İngilizce çözümleyici, Boole motoru ve bağımsız küme testleri | |
| [2 · Kalıcı dizin](#faz-2--kalıcı-dizin-ve-sıkıştırma) | Düz ve sıkıştırılmış dizin, süreçler arası sorgu ve bütünlük denetimi | |
| [3 · Atlama](#faz-3--atlama-işaretçileri) | Eşdeğer sonuçlar ve çözülen DocID sayaçları | |
| [4 · Wikimedia aktarımı](#faz-4--wikimedia-aktarımı-ve-ölçek) | 709.174 belge ve 89 parçalık yerel dizin | Zamanlanmış bulut yayını ve sürüm geçişi deneyi |
| [5 · Ölçüm ve analiz](#faz-5--performans-ve-aday-kapsamı) | 333 Boole sorgusu, 10 aday senaryosu, Zipf/Heaps ve bellek profili | Alternatif atlama aralıkları ve soğuk sorgu ölçümü |
| [6A · Türkçe sorgu](#faz-6a--türkçe-metinden-boole-sorgusu) | Kurallar, yerel modeller, kısmi bulut deneyi ve konsol doğrulaması | Bağımsız doğal sorgu ölçümü ve anlamsal konu filtresi |
| [6B · BM25](#faz-6b--bm25-sıralaması) | Sıralayıcı, Cranfield ve Vikipedi uygulama doğrulaması | Etiketli Türkçe sıralama değerlendirmesi |
| [7 · Teknik teslim](#faz-7--teknik-teslim-ve-web-planı) | Herkese açık GitHub deposu, tek komutlu kaynak demosu ve otomatik testler | Planlanan web demosu |
| [8 · Masaüstü demo](#faz-8--masaüstü-uygulaması-ve-kurulum) | GitHub Releases üzerinden Windows kurulumu, sorgu gözlemi ve arayüz testleri | |

Sonuçlar proje sohbetlerinde kaydedilen denemeler, faz raporları, yerel ölçüm dosyaları ve kaynak koduyla karşılaştırıldı. İlk yerel ve bulut model deneyleri tarihsel kayıtlar üzerinden aktarıldı. Zipf, Heaps, çalışma kümesi, otomatik testler ve Cranfield tekrar koşusu 15 Aralık 2026’da ölçüldü.

## Faz 0 · Fizibilite

**Yöntem.** 1 Kasım 2026 Wikimedia aktarımının ilk 8 MiB’ı aralık isteğiyle alındı. Dosya sırasındaki 1.500 ana makale işlendi. 521 başka ad alanı sayfası ve 80 yönlendirme atlandı. Temizleme ve çözümleme sonrasında 1.527.757 token, 98.379 farklı terim ve 787.169 benzersiz terim–belge kaydı oluştu. Bir terimin aynı belgedeki tekrarları TF olarak saklandı.

| Ölçüm | Düz / başlangıç | Sıkıştırılmış / atlamalı |
|---|---:|---:|
| DocID akışı | 3.148.676 bayt | 922.100 bayt |
| DocID ve TF | 6.297.352 bayt | 1.709.346 bayt |
| Temiz başlık ve metin | 13.424.884 bayt | 4.979.129 bayt, Zstd seviye 3 ve 256 KiB hedef blok |
| Uzun × kısa AND, 40 sorguda çözülen DocID | 11.438 | 1.355 |
| Uzun × uzun AND, 40 sorguda çözülen DocID | 36.550 | 33.366 |

80 kesişim Python küme referansıyla eşleşti. Veri akışları geri açılarak özgün kayıtlarla karşılaştırıldı. 64 ve 256 KiB hedefli Zstd bloklarında 1, 3 ve 6 seviyeleri sınandı. 256 KiB blokta seviye 6, 4.611.309 bayta indi ve seviye 3’ün yaklaşık 2,5 katı sıkıştırma süresi aldı. İlk örnek dosyanın başından geldiği için bu oranlar fizibilite ölçümü olarak kullanıldı.

| Zstd hedef blok | Seviye 1, bayt / ms | Seviye 3, bayt / ms | Seviye 6, bayt / ms |
|---|---:|---:|---:|
| 64 KiB | 5.658.494 / 48,7 | 5.310.532 / 65,5 | 5.057.927 / 184,5 |
| 256 KiB | 5.296.313 / 45,3 | 4.979.129 / 61,9 | 4.611.309 / 156,6 |

**Karar.** İlk tam koleksiyon, 1,39 GB kaynak dosyalı Türkçe Vikipedi oldu. Yaklaşık 46,74 GB kaynaklı İngilizce Vikipedi sonraki ölçek seçeneği olarak kaldı. Ham kaynak bzip2, arama akışları Gap + VB, görüntülenecek belge kayıtları Zstd ile saklanacak şekilde tasarlandı. Pilot bloklu Zstd denedi. Faz 4’te belge açmayı kolaylaştırmak için belge başına bağımsız çerçeve uygulandı. Arama ve sıralama için projenin kendi motoru kullanıldı. [Wikimedia dışa aktarımları](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports)

## Faz 1 · Temel Boole motoru

**Uygulama.** Türkçe harfler ve kesme işareti normalleştirildi, Regex ile token üretildi, durak sözcükleri ayıklandı ve dil ayarına göre Snowball gövdeleme uygulandı. Bellekte terimden sıralı belge listesine erişim kuruldu. Ayrıştırıcı parantezleri ve `NOT > AND > OR` önceliğini uygular. İki işaretçili kesişim ve birleşim sıralı listeleri tarar. `A AND NOT B` doğrudan A’dan B’yi çıkarır.

**Deney ve sonuç.** İlk 12 otomatik testte üç belgeli örneğin beklenen sonuçları, öncelik ve parantezler, boş koleksiyon, bulunmayan terim, hatalı sözdizimi, yeni belge ekleme ve tekrar eden terimler sınandı. Sabit tohumla üretilen 200 Boole sorgusu ve 250 liste çifti Python küme işlemleriyle karşılaştırıldı. CLI’da `kedi AND NOT mama` tek sonuç olarak D2’yi verdi.

**Karar.** İlk motor açık Boole sözdizimini temel aldı. Aynı çözümleyici belge ve sorguya uygulandı. Bellekteki davranış, daha sonraki disk dizinleri için karşılaştırma noktası oldu. [Motor testleri](tests/test_engine.py). [Faz planı](FAZ-PLANI.md#faz-1--temel-motor)

## Faz 2 · Kalıcı dizin ve sıkıştırma

**Uygulama.** Sürümlü manifest, sözlük ofsetleri, DocID ve TF dosyaları ile belge uzunluğu/konum tablosu ayrı tutuldu. Düz biçim mutlak DocID’yi 32 bit little-endian yazar. Sıkıştırılmış biçim ilk DocID’yi ve ardışık DocID farklarını VB ile kodlar. VB’de bayt başına yedi veri biti vardır ve en yüksek bit tam sayının son baytını işaretler. TF değerleri kendi akışında saklanır.

**Deney ve sonuç.** 23 otomatik test geçti. Bellek, u32 ve VB sürümleri 303 sorguda bağımsız Python küme sonucuyla eşleşti. Dizinin başka bir Python sürecinden kaynak JSONL bulunmadan açılması denendi. Testler boş ve tek kayıtlı dizinleri, VB sınır değerlerini, kesik akışı, bozuk ofsetleri, geçersiz DocID sırasını, biçim sürümü ve sıfır TF denetimini kapsadı. Üç belgeli örnekte DocID ve TF dosyaları 72 bayttan 18 bayta, toplam dizin 1.019 bayttan 954 bayta indi.

**Karar.** u32 ölçüm tabanı ve çalışan disk biçimi olarak korundu. Disk alanı için Gap + VB kullanıldı. TF ayrımı Boole yolunda yalnız DocID okumasına, Faz 6B’de ise aynı dizinden puan üretimine imkân verdi. Manifest ve kayıt doğrulaması ayrı komutla çalıştırılabilir. [Disk testleri](tests/test_storage.py). [Dizin dosyalarının yapısı](README.md#faz-2--dizin-dosyalarını-oluştur-denetle-ve-sorgula)

## Faz 3 · Atlama işaretçileri

**Uygulama.** Uzunluğu P olan ve en az 16 kayıt içeren listelerde her ⌊√P⌋ kayıtta mutlak DocID ve izleyen farkın bayt ofseti tutuldu. Böylece imleç hedefi aşmadan ileri gider ve aradaki farkları çözmeden devam edebilir. Dengesiz AND’de kısa aday listesi sağ listenin en çok yarısıysa atlamalı yol seçilir. Uygun AND NOT işlemleri de bu yolu kullanır. OR ve tek başına NOT normal akışı kullanır. `skips.bin`, kaynak sözlük ve postings özetlerine bağlı ayrı bir dosyadır.

**Deney ve sonuç.** 48 otomatik test geçti. 30 önceki teste 18 yeni test eklendi. 1.000 liste çifti ve 1.000 üretilmiş iç içe ifade bağımsız küme işlemleriyle karşılaştırıldı. Atlama ucunun hemen önü, eşitlik, hemen sonrası, çok baytlı farklar, dengesiz listeler ve hatalı atlama dosyaları sınandı. 50.000 belgede u32, VB ve VB + Skip, tam koleksiyonda VB ve VB + Skip, 333 sorguda bağımsız metin taramasıyla aynı DocID’leri verdi. Tam koleksiyonun 89 parçasında atlama kayıtları doğrulandı.

**Karar.** Atlama VB’ye isteğe bağlı ek dosya olarak uygulandı. Hangi sorgularda işlem kazancı sağladığı, süre, çözülen DocID ve atlama sayaçlarıyla birlikte değerlendirildi. Kullanılan iş yükündeki süre ve disk etkisi Faz 5’te verilmiştir. [Atlama yöntemi ve ayrıntılı testler](FAZ-3-DENEY-RAPORU.md)

## Faz 4 · Wikimedia aktarımı ve ölçek

**Uygulama.** Betik resmî SHA-256 listesinden dökümü keşfeder, geçici dosyaya indirir ve doğrular. İndirme gerektiğinde bayt aralıklarından devam eder. Bzip2 içindeki XML akışlı okunur. Ana makale alanı seçilir ve wikitext temizlenir. Başlık, gövde, sayfa ve revizyon kimlikleri saklanır. Tam koleksiyon 88 adet 8.000 belgeli ve bir adet 5.174 belgeli parçaya ayrıldı. Parçalar konuya göre değil, döküm sırasına göre oluştu. Her tamamlanmış parça kendi sözlüğüyle açılır, motor parça sonuçlarını koleksiyon DocID’leriyle birleştirir. Koleksiyon manifesti tüm parçalar tamamlanınca yazılır.

**Ölçek deneyi.** İlk yükte altı elle belirlenmiş ve 300 üretilmiş ifade kullanıldı. Dağılım bir tek terim, 76 AND, 76 OR, 76 AND NOT, 76 parantezli ve bir tek başına NOT sorgusuydu. Kaydedilen metinler, postings’e başvurmadan ve aynı çözümleyiciyle yeniden tarandı. Boole sonuçları Python küme işlemleriyle hesaplandı. Çalıştırılan biçimler 306 sorguda referansla birebir eşleşti.

| Koleksiyon ve biçim | Parça | Toplam parça baytı | Sıcak tekrar | p50 / p95 (ms) |
|---|---:|---:|---:|---:|
| 10.000, u32 | 4 | 118.716.946 | 10 | 0,567 / 1,942 |
| 10.000, VB | 4 | 96.150.742 | 10 | 0,744 / 2,726 |
| 10.000, VB + Zstd belge deposu | 4 | 55.310.792 | 3 | 0,686 / 2,360 |
| 10.000, VB + Zstd, ayrı doğrulama koşusu | 4 | 55.310.792 | 2 | 0,718 / 2,230 |
| 50.000, u32 | 7 | 343.347.700 | 10 | 2,691 / 12,725 |
| 50.000, VB | 7 | 275.668.235 | 10 | 3,492 / 16,336 |
| 100.000, VB | 13 | 427.159.042 | 5 | 3,208 / 11,951 |
| 709.174, VB + Zstd belge deposu | 89 | 1.219.227.781 | 5 | 14,603 / 68,710 |

Tam döküm 1.388.213.316 bayt olarak doğrulandı ve yaklaşık 58 dakikada dizinlendi. 2.428.906 kapsam dışı sayfa ve 337.878 yönlendirme ayrıldı. Dizin 80.520.550 terim–belge kaydı içerdi. Belge kayıtları Zstd ile 1.303.878.717 bayttan 627.299.551 bayta indi. 89 parça bütünlük denetimini geçti. İlk aktarım döneminde 30 otomatik test geçti. Tam dizin ayrı bir Python sürecinde açıldı. Örnek `güneş AND enerji` 1.367, `enerji AND NOT rüzgar` 8.052 ve `(güneş OR rüzgar) AND enerji` 1.579 aday verdi.

**Karar.** Tam yerel dizin için VB gönderim akışı ve belge başına erişilebilir Zstd kaydı seçildi. Farklı tekrar sayısı ve parça düzeni olan koşular kendi deney ayarlarıyla yorumlandı. Yerel aktarım doğrulandı. Zamanlanmış bulut görevi, çok yönlü küresel birleştirme, kesintisiz servis geçişi ve tepe kaynak ölçümleri plan kapsamındadır. Şablon genişletme yapılmadığı için oluşturulan bazı Viki içerikleri temiz metinde temsil edilmeyebilir. [Aktarımı yeniden çalıştırma](README.md#türkçe-wikipedia--yerel-aktarım). [Ölçek deneyi kodu](arama21/wiki_benchmark.py)

## Faz 5 · Performans ve aday kapsamı

### Sıkıştırma ve atlama karşılaştırması

Önceki 306 ifadeye 27 iç içe Boole, çift NOT, dengesiz liste, Türkçe yazım ve sınır örneği eklendi. Doğrulama ardından her sorgu 10 sıcak kez çalıştırıldı ve biçim sırası sabit tohumla karıştırıldı. p50 ve p95, sorgu başına ölçüm medyanlarının dağılımından hesaplandı. Dosya açılışı, makale okuma, sayaç toplama ve sıralama sürelerin dışındaydı.

| Koleksiyon ve biçim | Parça dosyaları (bayt) | Çözülen DocID | p50 / p95 (ms) |
|---|---:|---:|---:|
| 50.000, u32 | 343.347.700 | 2.184.063 | 1,513 / 5,897 |
| 50.000, VB | 275.668.235 | 2.184.063 | 2,095 / 8,064 |
| 50.000, VB + Skip | 282.320.539 | 2.030.517 | 1,671 / 8,045 |
| 709.174, VB | 1.219.227.781 | 14.818.462 | 14,134 / 69,235 |
| 709.174, VB + Skip | 1.266.752.261 | 13.333.454 | 10,612 / 70,406 |

**Şekil 1.** 50.000 Türkçe Vikipedi makalesinde dizin biçimlerine göre disk alanı. [Grafiği PDF’de aç](output/pdf/Arama21-Teknik-Proje-Raporu.pdf#page=9)

**Şekil 2.** 709.174 belgede 333 sorgunun sıcak aday bulma süreleri. [Grafiği PDF’de aç](output/pdf/Arama21-Teknik-Proje-Raporu.pdf#page=9)

Tam koleksiyonda 47.524.480 baytlık atlama tablosu toplam boyutu %3,90 artırdı. 82.873 atlama 1.350.142 kaydı geçti. Toplam çözülen DocID %10,02 azaldı, p50 %24,92 düştü ve p95 %1,69 arttı. Dengesiz AND ailesinde ortanca süre 4,240 ms’den 0,515 ms’ye indi. OR ailesinde 8,763 ms ve 8,907 ms ölçüldü. `Türkiye AND fotovoltaik` aynı 24 adayı 44.265 yerine 1.902 DocID çözerek buldu. `NOT (kuantum OR fotovoltaik)` için 1.422 kayıt çözülse de 707.764 aday üretmek gerekti.

| Tam dizinde sorgu ailesi | VB p50 (ms) | VB + Skip p50 (ms) |
|---|---:|---:|
| Dengesiz AND | 4,240 | 0,515 |
| AND | 9,944 | 6,458 |
| AND NOT | 8,143 | 7,594 |
| OR | 8,763 | 8,907 |
| Parantezli temel sorgular | 24,611 | 24,970 |
| Tek veya iç içe NOT | 196,755 | 196,577 |

**Karar.** Atlamanın en belirgin katkısı dengesiz kesişimlerde görüldü. U32 küçük ölçekli hız tabanı, VB + Skip sıkıştırılmış dizin seçeneği olarak kaldı. Tek sıcak koşudan genel p95 iyileşmesi çıkarılamaz. Tam koleksiyonda u32 karşılığı, alternatif √P/2 ve 2√P aralıkları, soğuk sorgular ve güven aralıkları için tamamlanmış deney kaydı bulunmadı. Lucene hız karşılaştırması ve Reuters değerlendirmesi de bu sonuçların kapsamında değildir. [Sorgu aileleri, sayaçlar ve tekrar komutları](FAZ-3-DENEY-RAPORU.md#4-atlama-deneyinin-sonuçları)

### Türkçe aday kapsamı

Her elle yazılmış bilgi ihtiyacı için dar ve geniş bir Boole ifadesi yürütüldü. Hedef makaleler başlığa göre arandı. Dökümde başlığı birebir bulunmayan sekiz yazım değerlendirme paydasından çıkarıldı. Başlık ve gövdedeki bitişik, sıralı ifade eşleşmesi adaylar üzerinde ayrıca denetlendi.

| Senaryo | Dar aday | Geniş aday | Bulunan hedefler, dar → geniş |
|---|---:|---:|---:|
| Güneş paneli | 512 | 991 | 5 → 5 / 5 |
| 1999 İzmit ve Düzce depremleri | 10 | 326 | 1 → 2 / 2 |
| Kuantum bilgisayar ve kübit | 7 | 483 | 1 → 1 / 1 |
| Sera gazı ve küresel ısınma | 93 | 2.202 | 1 → 2 / 2 |
| Darwin ve doğal seçilim | 154 | 2.008 | 3 → 3 / 3 |
| İstanbul’un fethi | 96 | 3.254 | 2 → 2 / 2 |
| Mozart’ın iki operası | 20 | 505 | 1 → 3 / 3 |
| Wright kardeşler | 43 | 442 | 0 → 1 / 1 |
| Mars’ın iki uydusu | 28 | 584 | 3 → 3 / 3 |
| Ev kedisi davranış ve beslenme | 48 | 556 | 0 → 2 / 2 |
| **Toplam** | **1.011** | **11.351** | **17 → 24 / 24** |

Ayrı keşif denemesinde `güneş AND enerji` için 1.367 aday arasındaki **Güneş enerjisi** makalesi DocID sırasıyla 277. sıradaydı. `panel` zorunlu eklendiğinde 181 aday kaldı ve **Güneş enerjisi santrali** elendi. `fotovoltaik` zorunlu eklendiğinde 79 adaydan ilk üçü İtalya, Optik ve Galyum oldu. `güneş AND enerjisi`, ilk sorguda bulunmayan 127 aday getirdi. Bu örnekler aday sayısının, aday kapsamının ve sıralamanın ayrı ölçülmesini gerektirdi.

**Karar.** Sırf aday sayısını küçültmek için ortak AND zorunlulukları eklenmedi. Geniş sorgu bazı hedefleri geri kazandı, fakat toplam aday havuzunu 11,23 katına çıkardı. Bu bulgu serbest metinde geniş aday toplama ve ayrı BM25 sıralamasını destekledi. Pilot, sınırlı sayıda hedef başlık kapsamasını ölçtü. Üst sıraların alakalılığı için dereceli ve bağımsız ilgililik etiketleri gerekir. [Senaryolar](examples/turkce-sorgu-senaryolari.json). [Aday kapsamı deneyi](FAZ-3-DENEY-RAPORU.md#5-gerçekçi-türkçe-sorgu-niyetleri-ve-aday-kalitesi)

### Zipf ve Heaps deneyleri

1 Kasım 2026 Türkçe Vikipedi dökümünden kurulan il adı korumalı dizin kullanıldı. Tam dizinde her terimin toplam TF değeri, 89 parçanın frekans akışından toplandı. Her parçadaki TF toplamı, belge uzunluğu tablosundaki işlenmiş token toplamıyla karşılaştırıldı. İlk 8.000 makalede aynı başlık ve gövde ayrıca iki kez çözümlendi. Birinci koşul Türkçe küçük harf, NFC, kesme işareti normalizasyonu ve Regex tokenizasyonunu kullandı. İkinci koşul buna durak sözcük temizliği, Snowball ve il adı korumasını ekledi. Örneklemin ikinci koşuldaki terim frekansları ilk parçanın dizin kayıtlarıyla birebir eşleşti.

**Zipf.** Terimler toplam geçiş sayısına göre sıralandı. Klasik biçimde f(r) ≈ C/r, log-log ölçekte eğim −1’dir. Raporlanan eğim ve R², her seride 100–10.000 arasındaki 9.901 sıraya en küçük kareler doğrusu uydurularak hesaplandı. Grafik başı ve uzun kuyruğu da gösterir. Tek geçişli terimler kuyrukta f = 1 platosunu oluşturur. [Zipf yasası ve koleksiyon sıklığı](https://nlp.stanford.edu/IR-book/html/htmledition/zipfs-law-modeling-the-distribution-of-terms-1.html)

**Şekil 3.** Terim sırası ve koleksiyon sıklığı. [Grafiği PDF’de aç](output/pdf/Arama21-Teknik-Proje-Raporu.pdf#page=11)

**Heaps.** T işlenmiş toplam tokenı, M o ana dek görülen benzersiz terim sayısını gösterir. M ≈ k × Tᵇ bağıntısı log-log ölçekte uyduruldu. Tam dizinde her parça sonu bir gözlem verdi (89 nokta). İlk 8.000 belgede her 250 belge sonunda 32 gözlem alındı. Artımlı sayım döküm sırasını izledi. [Heaps yasası ve sözlük büyümesi](https://nlp.stanford.edu/IR-book/html/htmledition/heaps-law-estimating-the-number-of-terms-1.html)

**Şekil 4.** Birikimli token ve benzersiz terim sayısı. [Grafiği PDF’de aç](output/pdf/Arama21-Teknik-Proje-Raporu.pdf#page=11)

| Koleksiyon ve işlem | Token | Benzersiz terim | Zipf eğimi / R² | Heaps b / R² |
|---|---:|---:|---:|---:|
| 8.000, yüzey biçimleri | 7.218.435 | 467.054 | −0,966 / 0,9968 | 0,666 / 0,9979 |
| 8.000, dizin çözümleyicisi | 6.654.730 | 262.918 | −1,142 / 0,9904 | 0,649 / 0,9991 |
| 709.174, dizin çözümleyicisi | 146.720.209 | 3.656.224 | −1,112 / 0,9957 | 0,893 / 0,9986 |

İlk 8.000 belgede dizin çözümleyicisi token sayısını yaklaşık %7,81, sözlük büyüklüğünü %43,71 azalttı. Tam dizindeki 3.656.224 terimin 2.409.499’u bir kez geçti. Tam koleksiyonun Zipf eğimi orta aralıkta −1’e yakın ve biraz daha diktir. Heaps üssünün birin altında olması, gözlenen aralıkta token sayısının sözlükten daha hızlı arttığını gösterir. Tam koleksiyon ve ilk parça farklı aralıkları ve belge bileşimlerini içerir. Yüksek R² seçilen aralıkta betimleyici uyumu gösterir. Bu değerler başka Türkçe koleksiyonlara genellenemez.

### Bellek profili ve disk kazancı

Aynı 50.000 belge üzerinde u32, VB ve VB + Skip üçer kez ayrı Python 3.12 süreçlerinde açıldı. Çalıştırma sırası her tekrarda döndürüldü. Windows GetProcessMemoryInfo ile indeks açıldıktan sonraki çalışma kümesi ve üç sabit Boole sorgusu sonundaki süreç tepe çalışma kümesi ölçüldü. Sorgular “güneş AND enerji”, “Türkiye AND fotovoltaik” ve “NOT (kuantum OR fotovoltaik)” idi. Her biçimde sırasıyla 345, 8 ve 49.746 aday sayıldı. Aşağıdaki değerler üç koşunun ortancasıdır. Arayüz, sıralama ve ayrı işletim sistemi dosya önbelleği bu süreç ölçümüne dahil değildir.

| Biçim | Parça disk alanı (MiB) | Açılış sonrası çalışma kümesi (MiB) | Tepe çalışma kümesi (MiB) |
|---|---:|---:|---:|
| u32 | 327,44 | 309,36 | 311,56 |
| VB | 262,90 | 308,19 | 310,36 |
| VB + Skip | 269,24 | 332,75 | 335,23 |

Süreçlerin dizin açılışından önceki çalışma kümesi yaklaşık 26 MiB idi. VB, u32’ye göre diskte 64,54 MiB (%19,71) tasarruf sağladı. Açılmış süreçte u32 ve VB yaklaşık aynı bellek büyüklüğündeydi. Bu, sözlüğün bellekte tutulması ve posting akışlarının gerektiğinde diskten okunmasıyla tutarlıdır. Belleğe alınan atlama tablolarıyla VB + Skip’in açılış çalışma kümesi VB’ye göre 24,56 MiB yükseldi. Ölçümler Windows üzerinde, üç sorgulu süreç profiline aittir.

## Faz 6A · Türkçe metinden Boole sorgusu

### Kurallı pilot ve araç araştırması

Doğal cümlede bağlaçlar ve dışlama ifadeleri, kökleme ve durak sözcüğü temizliği öncesinde işlenir. Kurallı yorumlayıcı, alternatifleri, zorunlu terimleri ve açık sözcük dışlamalarını Boole motoruna geçirir. Tür, konu veya coğrafya koşulu mevcut dizinle uygulanamadığında bunu kullanıcıya bildirir. Açık Boole ifadeleri doğrudan motora gider.

11 elle belirlenmiş pilot sorgu tam koleksiyonda referans adayları verdi. Ayrı gösterimde `Güneş veya rüzgâr enerjisi` 659, `Metninde biyoloji sözcüğü geçmeyen fizik makaleleri` 5.640 aday verdi. `Türkiyedeki memeli olmayan su canlıları` örneğinde 1.328 aday geldi ve tür koşulu açıkça uygulanamadı olarak gösterildi. Bu aşamada 61 otomatik test geçti. Pilot geliştirme sırasında kullanıldı.

Zemberek ve Zeyrek biçimbilim, Stanza olumsuzluğun cümledeki bağı, AutoBool alan odaklı Boole üretimi, Turkish-Gemma-4B-T1-Scout Türkçe arama aracı çağrısı, Wikidata ise belgeye bağlı tür ve konu koşulları için incelendi. Bunlar yöntem ve uyumluluk araştırmasıydı. Yerel karşılaştırma için Qwen3.5-4B ve Gemma 4 E4B seçildi. Python çözümleyicisi ve Boole motoru her deney kolunda korundu. [Faz 6 araştırması ve kurallı pilot](FAZ-6-ARASTIRMA.md#9-faz-6a-ilk-uygulama-ve-test-kaydı)

### İstem seçimi ve 1.000 uzun sorguluk yerel karşılaştırma

İlk 16 geliştirme sorgusunun ardından kısa Boole ifadesi ve iki filtre alanı ana yerel deney için seçildi. Bu biçim Qwen pilotunda en fazla tam eşleşmeyi ve en az çıktı tokenını verdi.

| Model ve istem | Tam eşleşme | Reddedilen | Toplam çıktı tokenı |
|---|---:|---:|---:|
| Qwen, kısa alan adlı JSON | 1/16 | 4 | 585 |
| Qwen, Türkçe örnekli iç içe plan | 4/16 | 3 | 419 |
| Qwen, kısa Boole ve iki filtre alanı | 12/16 | 3 | 339 |
| Qwen, dışlamayı kuralla ayıran birleşik yol | 7/16 | 6 | 490 |
| Gemma, dışlamayı kuralla ayıran birleşik yol | 11/16 | 3 | 711 |

Testte 100 farklı hedef Boole sorgusunun onar uzun ifade biçimi, dört eşit sorgu ailesine dağıtıldı. Modeller Q4_K_M GGUF olarak doğrulandı ve `llama.cpp` b13032 ile aynı Vikipedi dizininde çalıştırıldı. Ayarlar sıcaklık 0, tohum 21, 80 çıktı tokenı tavanı, düşünme kapalı, dört eşzamanlı istek ve istek yuvası başına 768 bağlam tokenıydı. Deneme bilgisayarında i5-12450H, yaklaşık 24 GiB RAM ve 4 GiB VRAM’li RTX 2050 kullanıldı. Tam eşleşme, beklenen aday DocID kümesini üretmeyi ve varsa uygulanamayan koşulu göstermeyi gerektiriyordu. Jaccard, bulunan ve beklenen aday kümelerinin kesişiminin birleşime oranıdır.

| Yöntem | Tam eşleşme | Plan reddi | Ort. Jaccard | Yorumlama p50 / p95 | Ort. çıktı tokenı |
|---|---:|---:|---:|---:|---:|
| Python kuralları | 0/1.000 | 0 | 0,0016 | 0,258 / 0,383 ms | 0 |
| Qwen3.5-4B | 732/1.000 | 248 | 0,7330 | 2,828 / 3,620 sn | 20,95 |
| Gemma 4 E4B | 533/1.000 | 455 | 0,5372 | 5,283 / 11,053 sn | 39,27 |

| Sorgu ailesi | Python | Qwen | Gemma |
|---|---:|---:|---:|
| Ortak koşul ve alternatif | 0/250 | 235/250 | 248/250 |
| İki ayrı aday dalı | 0/250 | 250/250 | 248/250 |
| Açık metin dışlaması | 0/250 | 247/250 | 34/250 |
| Konu dışlaması | 0/250 | 0/250 | 3/250 |

**Şekil 5.** 1.000 uzun Türkçe girdide ilk koşunun tam eşleşme oranı. [Grafiği PDF’de aç](output/pdf/Arama21-Teknik-Proje-Raporu.pdf#page=14)

Qwen ve Gemma 20.952 ve 39.272 çıktı tokenı üretti. İki modelde de 80 token tavanında kesilen yanıt olmadı. Qwen konu dışlaması dışındaki 750 sorgunun 732’sinde eşleşti. İlk kurallı pilotun başarısı bu zor ve sentetik uzun sorgulara genellenmedi. Yerel model aşamasında 71 otomatik test geçti. [Veri, donanım, ayarlar ve deney komutları](FAZ-6A-MODEL-DENEYI.md)

### Kayıtlı yanıtlarla hata analizi

- **Açık sözcük dışlaması düzeltmesi.** Girdide dayanağı bulunan dışlamalar önceki ham yanıtlarla yeniden doğrulandı. Gemma 533’ten 739’a çıktı, Qwen 732’de kaldı. Ek model çağrısı yapılmadı.
- **Konu dışlaması tanısı.** Ayrı koşuda, tam bir konu koşulunu yanlışlıkla sözcük dışlaması olarak yazan planlarda yalnız alan değiştirildi. Qwen’de uygun 214 yanıtın 169’u tam eşleşti, 44’ü farklı aday buldu ve biri geçersiz kaldı. Aynı eski örneklemde Qwen 732’den 901’e, Gemma 533’ten 672’ye çıktı. Çözüm, konu dışlamasını uygulanamayan koşul olarak bildiriyordu. Sayılar geriye dönük hata analizi ve mevcut aday kümesi ölçümüdür.
- **Yedek arama ve kabul hataları.** Eski otomatik Python yedek yolu, reddedilen 248 Qwen planının 247’sinde sıfır sonuç üretti. Canlı denemelerde gereksiz sözcükleri zorunlu tutma, `enerji` koşulunu düşürme ve `İstanbul OR İzmir` ifadesine ulaşım tarihi şartını taşımama gözlendi. Daha güçlü doğrulama, 1.000 kayıt üzerindeki önceki 732 doğru eşleşmeyi korudu ve kabul edilmesine rağmen adayları yanlış olan 20 planın tamamını reddetti. [Doğruluk araştırması](FAZ-6A-DOGRULUK-ARASTIRMASI.md)

### Qwen4 bulut ve Türkçe SFT deneyleri

Qwen4-35B-A3B, Vercel AI Gateway üzerinden karşılaştırıldı. İlk tek sorguda ek açıklama 80 token tavanında kesildi. Yalnız `q`, `x` ve `u` alanlarından oluşan tek satır JSON isteyen istem, dört geliştirme örneğinde 20–26 token kullandı ve üç geçerli plan verdi. HTTP 429 sonrası tamamlanan girdileri atlayarak devam etme ve kota beklemesini ayrı ölçme eklendi. Bu aşamada 74 otomatik test geçti. Planlanan 1.000 girdinin 635’i tamamlandı ve çalışma proje kararıyla durduruldu.

| Aynı sorgu kimlikleri | Yerel Qwen3.5-4B | Yerel Gemma 4 E4B | Qwen4 Gateway |
|---|---:|---:|---:|
| İlk 85, tam eşleşme | 63/85 | 54/85 | 64/85 |
| İlk 85, dönüşüm p50 | 2,81 sn | 5,14 sn | 1,36 sn |
| İlk 85, çıktı tokenı | 1.796 | 3.367 | 2.064 |
| Tamamlanan 635, tam eşleşme | 473/635 | | 466/635 |
| 635 içindeki 150 konu dışlaması | 0/150 | | 61/150 |

Qwen4 kaydında fazladan JSON alanı bulunan 76 yanıtın yalnız ek alanları ayıklandı. 54 yeni tam eşleşmeyle sonuç 520/635 oldu. On plan farklı aday üretti, 12’si hâlâ reddedildi. Bu geriye dönük bir tanıydı. Yerel ve bulut koşullarında istem ve sunucu da değişti. Gateway süresine ağ gecikmesi dahildir ve kota beklemesi ayrıdır. [İlk 85 sorgu ve Gateway yöntemi](FAZ-6A-MODEL-DENEYI.md#qwen4-vercel-ai-gateway-karşılaştırması)

Türkçe SFT modeliyle 100 farklı sentetik hedef ve sekiz doğal sorgu işlendi. Her çağrının ham yanıtına Python desteği kapalı ve açık olarak iki değerlendirme uygulandı. Böylece model çıktısı sabit tutuldu ve toplam 108 çağrı yapıldı. Bu aşamada 79 otomatik test geçti.

| SFT ölçütü | Desteksiz | Python destekli |
|---|---:|---:|
| Tam aday eşleşmesi | 50/108 | 69/108 |
| Reddedilen plan | 38 | 17 |
| Ortalama Jaccard | 0,507 | 0,692 |
| Ortak koşul ve alternatif | 7/25 | 7/25 |
| İki ayrı aday dalı | 22/25 | 22/25 |
| Açık sözcük dışlaması | 19/25 | 19/25 |
| Konu dışlamasını bildirerek tam aday eşleşmesi | 0/25 | 19/25 |
| Doğal sorgu | 2/8 | 2/8 |

Python desteği 21 konu koşulunu doğru alana taşıdı, bunların 19’u beklenen adayları verdi. Önceki standart Qwen koşusu, aynı seçili 100 sentetik örnekte 72 tam eşleşme vermişti. SFT desteksiz 48, destekli 67 verdi. Standart Qwen’in ortak koşul grubundaki 24/25 sonucu ile SFT’nin 7/25 sonucu, varsayılan modeli koruma kararını destekledi. Bu kıyas geçmişteki koşuyu kullanır. Sekiz doğal sorgu genel Türkçe performansı için küçük bir örneklemdir. [Eşleştirilmiş SFT deneyi](FAZ-6A-MODEL-DENEYI.md#türkçe-sft--python-desteği-karşılaştırması)

### Yerel varsayılan modelin seçim gerekçesi

| Seçenek | Karara dayanak | Kullanım |
|---|---|---|
| Python kuralları | Gecikme yaklaşık 0,26 ms p50. Zor, uzun sentetik sette 0/1.000 tam eşleşme ve 713 boş aday sonucu | Kurallı yorumlama ve deterministik doğrulama. Masaüstünde isteğe bağlı yorumlama |
| Qwen3.5-4B Q4_K_M | 732/1.000 tam eşleşme, 2,828 sn p50, 20,95 ortalama çıktı tokenı. Kısa plan biçiminde ve 4 GiB VRAM’li sistemde çalıştı | İsteğe bağlı yerel model konsolunda varsayılan |
| Gemma 4 E4B Q4_K_M | Ham karşılaştırmada 533/1.000 ve 5,283 sn p50. Sözcük dışlaması düzeltmesiyle kayıt üstünde 739/1.000. Ortak koşul ailesinde güçlü, VRAM için kısmi GPU aktarımı gerekti | Yerel karşılaştırma |
| Qwen4-35B-A3B, Gateway | İlk 85 girdide 64/85 ve 1,36 sn p50. Eşleştirilmiş 635 girdide 466/635. Ağ ve kota bağımlılığı, deney kısmi | Bulut karşılaştırması |
| Qwen3.5-4B Türkçe SFT | Aynı 100 sentetik kimlikte SFT 48/100, Python destekli SFT 67/100, tarihsel standart Qwen 72/100. Sekiz doğal girdide iki SFT modu da 2/8 | İsteğe bağlı iki konsol modu |

Standart Qwen kararı yerel kullanım, ham plan başarısı, işlem süresi ve çıktı uzunluğuna dayanır. Gemma bazı sorgu ailelerinde daha iyi çıktı verdi. Kayıtlı yanıtlarda sözcük filtresinin yerini düzelten işlem Gemma’yı yedi sorgu öne taşıdı ve şema uyumunun ölçüme etkisini gösterdi. Bu düzeltmenin canlı ortamda bağımsız doğal sorgular üzerindeki başarısı ölçüm bekliyor. Qwen4’ün konu koşulunu daha sık tanıması ve ilk alt örneklemdeki düşük gecikmesi bulut yolunu incelemeye değer kıldı. Varsayılan dağıtımın yerel ve anahtarsız çalışması ile 635 sorguluk ham sonuç, yerel modelin korunmasını destekledi.

Modelin görevi Türkçe isteği arama planına çevirmektir. Örneğin “metninde kömür geçmeyen güneş enerjisi makaleleri” ifadesinde sözcük koşulu Boole farkı olarak yürütülebilir. “Kömür konulu makaleler hariç” için bir belgenin konusunu belirleyen ayrı veri gerekir. Uygulama bu durumda desteklenmeyen koşulu bildirir. Python katmanı JSON alanlarını, izinli Boole sözdizimini ve girdideki zorunlu terim ve dışlamaları denetler. Dizin taraması ve BM25 puanı kendi algoritmalarıyla hesaplanır. Standart masaüstü kurulumu model ağırlığı gerektirmez.

Yerel model koşusunda 515 girdi iki modelde de, 217 girdi yalnız Qwen’de ve 18 girdi yalnız Gemma’da tam eşleşti. Kalan 250 girdi iki modelde de tam eşleşmedi. Jaccard ortalamasına reddedilen planlar sıfır katkı yaptı. Aynı 100 hedefin yüzeyde farklı onar biçiminin kullanılması nedeniyle 1.000 gözlem 1.000 bağımsız niyeti temsil etmez. [Deney protokolü ve ağırlık özetleri](FAZ-6A-MODEL-DENEYI.md)

### Konsol kararları ve Türkçe il adları

Standart Qwen3.5-4B yerel konsolun varsayılanı kaldı. SFT iki modda denenebilir. Python, planın olumlu terimlerini cümledeki dayanaklarına, açık zorunlu koşullara ve bağlaç ilişkilerine göre doğrular. Eski istem örneğinin `küresel ısınma` isteğine yanlışlıkla kopyalandığı görüldü. İlk geçersiz plan için örneksiz ikinci çağrı eklendi. İkinci çağrı da başarısız olduğunda yalnız açıkça ayrılabilen iki sözcüklü konu ve tek dışlama için sınırlı bir arama yapılır. Canlı denemede iki Türkiye dışlama yazımı 481 kısmi adaya, açık `kömür` sözcük dışlaması 423 adaya ulaştı. Düzeltme aşamalarında 85 ve 89 otomatik test geçti. GPU başlatma hatası benzetiminde CPU’ya dönüş ve gerçek arama sınandı.

Snowball’un `Erzincan` ve kesmeyle ek almış biçimlerini `erzinca` terimine çevirmesi yeniden üretildi. 81 il adını koruyan kural eklendi ve ayar yeni dizin manifestine yazıldı. Eski dizinler kendi çözümleyici ayarıyla açılır. 10.000 belgeli pilotta `erzincan`, `Erzincan'ın` ve `erzincan AND deprem` sorgularında il adı korundu ve **Erzincan (il)** ilk sırada geldi. Ardından 709.174 belgelik dizin yeni ayarla yeniden kuruldu ve Windows paketine alındı. Tam koleksiyonda il adı korunsa da il maddesi ilk sıraya çıkmadı. Bu aşamada 99 otomatik test geçti.

Qwen3.5-9B, modele dayalı kapsam çıkarımı ve Wikidata taksonomi doğrulaması araştırma seçenekleri olarak kaldı. SFT ve Qwen4’ün konu koşulunu tanıması, belge düzeyinde bir konu filtresinin uygulanması anlamına gelmez. Bağımsız doğal sorgu setinde güncel ikinci çağrı ve yedek arama yolunun toplu ölçümü açıktır. [Konsol kullanımı](README.md#powershellde-aramayı-dene). [Model doğrulayıcısı](arama21/intent_model.py). [İl adı ve ön işleme testleri](tests/test_engine.py)

## Faz 6B · BM25 sıralaması

**Yöntem.** Üç Cranfield kolunda aynı 1.400 İngilizce belge, 225 sorgu ve 1.837 ilgililik kaydı kullanıldı. Qrels kimlikleri bir tabanlı dosya sırasıyla eşlendi ve özgün sorgu kimliği kaydedildi. `-1` ve etiketsiz belgeler sıfır, 1–4 değerleri MAP için ilgili sayıldı. Ortalama kesinlik (AP), ilgili belgelerin bulunduğu konumlardaki kesinliklerin, ilgili belge toplamına bölünmüş toplamıdır. MAP, sorguların AP ortalamasıdır. nDCG@10 ilk on sıradaki 2^derece − 1 kazancını log₂(sıra + 1) ile indirger ve ideal sıralamadaki değere böler. [Cranfield veri şeması](https://ir-datasets.com/cranfield.html) BM25 koleksiyon genelindeki belge sayısını, df ve ortalama uzunluğu kullanır. Olumsuz terimler uygunluk filtresidir. Eşit puanlarda küçük DocID öne gelir.

| Cranfield kolu | MAP | nDCG@10 | Adayı olmayan sorgu | Ortalama aday |
|---|---:|---:|---:|---:|
| Bütün terimler zorunlu, DocID sıralı | 0,01062 | 0,01129 | 216 | 0,09 |
| Aynı AND adayları, BM25 | 0,01007 | 0,01134 | 216 | 0,09 |
| Terim birleşimi, BM25 | 0,30569 | 0,30167 | 0 | 976,94 |

**Şekil 6.** 225 Cranfield sorgusunda aday seçimi ve sıralama sonuçları. [Grafiği PDF’de aç](output/pdf/Arama21-Teknik-Proje-Raporu.pdf#page=17)

İlk koşuda son kolun aday bulma p50/p95 değerleri 2,05/4,21 ms, sıralama değerleri 2,48/4,09 ms oldu. 15 Aralık doğrulamasında MAP ve nDCG@10 üç kolda yeniden aynı çıktı. Son kolun aday bulma p50/p95 değerleri 1,89/4,63 ms, sıralama değerleri 2,42/4,02 ms ölçüldü. Bu süreler açılışı ve tokenizasyonu kapsamaz. 96 otomatik test geçti. Elle hesaplanmış TF, df ve belge uzunluğu puanları, iç içe NOT, eşit puan, sıfır aday ve parçalar arasında aynı istatistiklerle sıralama denendi. 10.000 Vikipedi makalesinde dört sorgunun aday sayısı ve ilk 25 sonucu, puan ve terim katkıları dahil, düz ve VB biçimlerinde eşleşti. Tam koleksiyonda `güneş AND enerji AND NOT kömür` 1.216, serbest `güneş enerjisi` 12.125 ve `NOT kömür` 706.926 aday verdi. Son sorgu puansız DocID sırasıyla gösterildi.

**Karar.** Açık Boole sorgusunda kullanıcı koşulları aday kümesini belirlemeye devam eder. Serbest metinde işlenmiş terimlerin birleşimi kullanılır. Puanı olumsuz filtre terimleri değiştirmez. Arayüzde aday sayısı gösterim sınırından bağımsız hesaplanır. Cranfield’da daha geniş aday seçimi, aynı dar kümeye BM25 uygulamaktan daha belirgin fark yarattı. İngilizce Cranfield sonucu Türkçe Vikipedi sıralama kalitesine genellenmedi. [Cranfield yöntemi](FAZ-PLANI.md#cranfield-sonucu). [BM25 testleri](tests/test_ranking.py). [Deneyi yeniden çalıştırma](README.md#faz-6b--bm25-ile-sıralı-arama)

### Türkçe sıralamada gözlenen sınır

15 Aralık’ta il adı korumalı, 89 parçalı sürümde yapılan aramada serbest “güneş enerjisi” sorgusu 12.125 aday üretti. **Maria Telkes** ilk, **Güneş enerjisi** altıncı sırada yer aldı. Başlık ve gövdeyi tek akışta puanlayan mevcut modelde tam başlık eşleşmesi bağımsız bir sinyal değildir. Bu tek örnek, genel sıralama doğruluğu yerine somut bir hata incelemesidir. Başlık ve pasaj katkılarının BM25 adayları üzerinde kontrollü biçimde sınanması bir sonraki deney olarak tasarlandı.

## Faz 7 · Teknik teslim ve web planı

İlk faz planı web araması, sorgu laboratuvarı ve canlı teslim öngörüyordu. Web yayını, web ve CLI arasında aday eşitliği ve başarısız sürüm geçişi senaryoları plan aşamasında kaldı. Sorgu gözlemi ve demo, Faz 8’de yerel masaüstü uygulamasıyla gerçekleştirildi.

Teknik teslim için kaynak kod, `pyproject.toml`, README, örnek veri, teknik rapor ve otomatik testler herkese açık depoya kondu. Tam yerel dizin Windows sürüm varlığına eklendi. Ham döküm, model ağırlıkları, önbellek ve ortam ayarları kaynak depoya eklenmedi.

Windows x64 ve Python 3.12 ile yeni sanal ortamda bağımlılıklar kuruldu, `pip check` geçti, 99 otomatik test başarılı oldu ve örnek CLI sorgusu D2’yi döndürdü. Güncel başlatıcı olan `python scripts/start-desktop.py`, yayımlanan 709.174 belgeli dizini indirip doğrular, ardından Qt penceresini açar. `--demo` üç örnek belgeyi açar. Bu dizinde `güneş AND enerji` iki, `kömür` bir, `Erzincan` sıfır sonuç verir. [Klonlama, kurulum ve demo](README.md#klon-ve-kurulum)

### Değerlendirici için çalıştırma adımları

GitHub deposu herkese açıktır. Windows’ta Git, Python 3.11 veya üstü ve grafik masaüstü oturumu ile PowerShell’de aşağıdaki komutlar kullanılır.

```text
git clone https://github.com/eyyupahmet24-arch/proje-2-1.git
cd proje-2-1
python scripts/start-desktop.py
```

Başlatıcı sanal ortamı ve bağımlılıkları hazırlar. İlk çalıştırmada yaklaşık 880 MB dizin arşivini doğrulanabilir bayt aralıklarıyla indirir, arşiv özetini doğrular ve açar. İlk açılış için ağ bağlantısı ve yaklaşık 3 GB boş disk gerekir. Sonraki çalıştırmalar yerel dizini yeniden kullanır. Windows x64 kurulum paketi, Python çalışma zamanını ve tam dizini birlikte içerir. [Güncel README](README.md#klon-ve-kurulum). [Windows kurulum dosyası](https://github.com/eyyupahmet24-arch/proje-2-1/releases/download/v2.1.0/Arama21-Kurulum.exe)

**Tam koleksiyon kontrolü.** Pencerede “Yerel dizin · 709.174 belge” görüldüğünde “güneş AND enerji” sorgusu 1.367 aday verir. Sonuç görünümü seçilen kart sınırına göre bir alt küme gösterir. Gözlem sekmesinde aynı sorgunun adımları ve BM25 katkıları açılabilir. Üç belgeli örnekte aynı sorgu iki sonuç verir. Hazır dizinle arama ve belge okuma çevrimdışı, kart görsellerinin alınması çevrimiçi çalışır.

**Yayın doğrulaması.** Windows kurulumunun yerel kopyası ve temiz kaynak klonuyla sorgu doğrulandı. İlk temiz kaynak çalıştırmasında büyük arşivin tek bağlantı üzerinden aktarımı takıldı. Başlatıcının doğrulanan bayt aralığı indirmesiyle yapılan temiz Windows koşusunda tam veriyle arama geçti. Kaynak başlatıcıdaki görsel ayarı güncellendi. Kart görseli için gerçek Wikimedia önizlemesi Linux maddesinde denendi. [Temiz Windows koşusu](https://github.com/eyyupahmet24-arch/proje-2-1/actions/runs/49502636105). [Son kaynak değişikliği](https://github.com/eyyupahmet24-arch/proje-2-1/commit/20f2e8a61359360b24d3e870e3c148a9567f364b)

## Faz 8 · Masaüstü uygulaması ve kurulum

**Uygulama.** Arama ve **Adım adım gözlemleme** sekmeleri aynı sorgu sonucunu kullanır. Otomatik mod serbest metni terim birleşimiyle, açık Boole ifadelerini ayrıştırıcıyla, Türkçe yorumlama modunu Python kurallarıyla işler. Qt liste bileşeni görünür kartları çizer. Kullanıcı 20, 50, 100 veya 200 kart seçebilir. Gözlem ekranı ilk metinden normalleştirilmiş terimlere ve Boole ifadesine geçişi, seçilen parçadaki gerçek küme işlemlerini, örnek ara DocID’leri, atlama noktalarını ve BM25 formül girdilerini gösterir. Tam aday kimlikleri sayfalanabilir. Belge metni yerel depodan açılır. Vikipedi kart görselleri varsa ağ üzerinden arka planda yüklenir.

| Deneme | Sonuç |
|---|---|
| İlk masaüstü ve taşınabilir Windows paketi | 96 otomatik test geçti. Tam dizinle `güneş AND enerji` 1.367 eşleşme döndürdü. Taşınabilir paket yaklaşık 901 MB idi. |
| Yenilenen Qt arayüzü ve kurulum | 97 otomatik test geçti. Kaynaktan ve paketlenmiş uygulamadan açılış ve sorgu doğrulandı. Aynı 1.367 aday 20, 50, 100 ve 200 kart sınırıyla görüntülendi. İki sekmenin sayısı, aday DocID’leri ve sıralayıcı çıktısı karşılaştırıldı. Kurulu sürüm 200 kartı gösterdi. |
| İl adı kuralı sonrası tam dizin ve paket | 709.174 belgeyle açılış ve arama geçti. Donanımda kurulu sürümün kontrol kaydı 1.367 eşleşme ve 200 kart gösterdi. Güncellenmiş Windows kurulum dosyası yaklaşık 888 MB idi. |
| Ön gösterim ve temiz klon | İlk kurulum dosyasının ZIP içindeki kopyası orijinaliyle birebir doğrulandı. GitHub teslimindeki küçük Qt demosu bağımsız sanal ortamda çalıştı. |

Qt denemesinde karttan belge açma, görsel yükleme, son DocID sayfasına geçme ve 200. sonucun BM25 açıklamasını açma da kontrol edildi. `NOT kömür` artan koleksiyon DocID sırası gösterdi. Bulunmayan terim boş liste, eksik `güneş AND` ifadesi görünür bir hata üretti.

**Karar.** Windows x64 kurulumunda Python bağımlılıkları ve il adı korumalı 709.174 belgeli yerel dizin tek pakete alındı. Inno Setup kopyalama ilerlemesini, uygulama açılışı yüklenen 89 dizin parçasının ilerlemesini gösterir. Kurulumun son ekranındaki açılış seçeneği varsayılan olarak işaretlidir. Kaynaktan açılan 3 belgeli demo, veri kapsamını pencerenin üst kısmında bildirir. [Windows kurulumu](README.md#windowsta-tam-sürümü-kur). [Paketleme adımları](README.md#faz-8--windows-masaüstü-uygulaması). [Qt arayüzü](arama21/desktop.py). [Sorgu izi](arama21/query_trace.py)

## Yeniden üretim ve teslim doğrulaması

Rapor, Windows ve Python 3.12.10 ile doğrulanan kaynak sürümünü esas alır. 15 Aralık 2026’da 102 otomatik testin tamamı geçti. Doğrudan tam dizin kontrolünde 89 parça ve 709.174 belge açıldı. “güneş AND enerji” 1.367, “Erzincan” 2.369 ve “Türkiye AND fotovoltaik” 24 aday verdi. Kaynak eşlemesi 20f2e8a commit’ine yapılmıştır. [Testler ve deney modülleri](https://github.com/eyyupahmet24-arch/proje-2-1/tree/20f2e8a61359360b24d3e870e3c148a9567f364b)

| Deney | Tekrar yolu |
|---|---|
| Otomatik test paketi | python -X utf8 -m unittest discover -s tests -v |
| Cranfield | Glasgow arşivini cran.tar.gz adıyla kaydedip python -X utf8 -m arama21.cranfield_benchmark cran.tar.gz cranfield-sonuclar.json çalıştırılır. |
| Boole ölçeği ve atlama | Aynı döküm tarihinden ve aynı parça düzeninden u32, VB ve VB + Skip hazırlanır. Bağımsız metin taraması etkin, genişletilmiş 333 sorgu ve 10 tekrar ile çalıştırılır. [Komutlar](FAZ-3-DENEY-RAPORU.md#6-tekrar-çalıştırma) |
| Türkçe model deneyi | Doğrulanmış GGUF ağırlıkları ile llama.cpp sunucusu ve 1.000 girdilik test kümesi hazırlanır. İstem, token tavanı, eşzamanlılık, istemci ve model sürümü sabit tutulur. [Komutlar](FAZ-6A-MODEL-DENEYI.md#yeniden-çalıştırma-ve-ham-sonuçlar) |
| Zipf ve Heaps | collection.json sırasındaki dizin parçaları okunur. terms.jsonl kaydındaki TF ofseti ve uzunluğuyla VB frekansları çözülür, terim bazında toplanır. Faz 5’teki örnekleme ve regresyon aralığı uygulanır. |
| Bellek | Her biçim için üç yeni Python sürecinde, 50.000 belgelik aynı SegmentedIndex açılır. Belirtilen üç sorgu çalıştırılır ve PROCESS_MEMORY_COUNTERS yapısındaki WorkingSetSize ile PeakWorkingSetSize kaydedilir. |

### Veri ve yapılandırma kimlikleri

Vikipedi kaynağı trwiki-2026-11-01-p6p4800006.xml.bz2, 1.388.213.316 bayttır. Kaynak dosyanın SHA-256 özeti aşağıdadır. Dizin dosyalarının kendi özetleri parça manifestlerinde yer alır.

```text
8de706dd19ba95a44959d17cdbb5bb72aedd13351fa8c847fe9ebf91b8dbc168
```

Faz 4’ün yaklaşık 58 dakikası ilk tam dizine aittir. İl adı korumalı sonraki dizin, yerel koleksiyon manifestine göre yaklaşık 68 dakikada oluşturuldu. Faz 5 tarihsel sorgu süreleri ilk dizinin koşusundan gelir. Yeni Zipf ve Heaps sonuçları ile güncel sorgu kontrolleri il adı korumalı dizine aittir. İki sürümde döküm ve belge sayısı aynıdır.

İki yerel modelin 1.000 girdilik karşılaştırması aynı istem şablonu ve aynı test dosyasıyla yürütüldü. Test dosyasının SHA-256 özeti aşağıdadır. Model ve ağırlık özetleri faz deney dosyasında yer alır.

```text
247767420babbc13f3f4d4297d25859e3993d1a0a2c402c91fe402f189168b24
```


## Tartışma, sınırlılıklar ve sonuç

Boole testleri liste kodlaması ve atlama seçimi değiştiğinde aynı aday kimliklerinin üretildiğini gösterdi. Atlamanın getirisi eşit dağılmadı. Tam dizinde ortanca hızlandı, p95 bir miktar yükseldi ve disk alanı arttı. Sıkıştırma daha az disk alanı sağladı. Bellek profili, uygulamanın belleğe aldığı sözlük ve atlama tablolarının da toplam çalışma kümesini belirlediğini gösterir. Bu nedenle disk kazancı doğrudan aynı oranda RAM kazancı olarak okunamaz.

Aday kapsamı, sorgu planının doğruluğu ve sıralama kalitesi farklı deneyler gerektirdi. Geniş Boole adayları elle seçilen hedeflerin daha fazlasını içerdi. Cranfield’da terim birleşimi çok daha az adaysız sorgu üretti. Protokolde birleşim + DocID kolu bulunmadığı için geniş adaylar üzerindeki BM25 katkısı ayrı bir etki olarak tahmin edilemez. Türkçe Vikipedi’de etiketli, bağımsız bir test kümesi oluşturulmadı. Konuyu taşıyan bir başlığın mevcut BM25’te alt sırada kalabilmesi, Türkçe ilk sayfa kalitesinin ayrıca ölçülmesini gerektirir.

Model karşılaştırması sabit dizinde sorgu dönüştürme performansını gösterdi. Bir dil modelinin desteklenmeyen bir konu koşulunu tanıması, koleksiyonda bu koşulu uygulayacak belge verisini sağlamaz. Kayıtlı yanıtların yeniden işlenmesi hata kaynağını anlamaya yaradı. Bu koşuların sonuçları yeni girdilerle yapılan bağımsız model ölçümü olarak yorumlanamaz.

Çalışma, 709.174 Türkçe makalelik yerel bir dizin ve yeniden üretilebilir Boole ve BM25 deneyleriyle teslim edildi. Masaüstü arama, sonuç inceleme ve sorgu gözlemi aynı çekirdeği kullanır. Tam u32 karşılaştırması, alternatif atlama aralıkları, soğuk sorgu dağılımı, zamanlanmış bulut güncellemesi ve bağımsız Türkçe sıralama değerlendirmesi ölçüm kapsamı dışında kaldı.

## Kaynakça

Manning, Christopher D., Prabhakar Raghavan ve Hinrich Schütze. 2008. *Introduction to Information Retrieval*. Cambridge University Press. Böl. 2, 5 ve 8. [Çevrimiçi kitap](https://nlp.stanford.edu/IR-book/)

Robertson, Stephen ve Hugo Zaragoza. 2009. “The Probabilistic Relevance Framework: BM25 and Beyond.” *Foundations and Trends in Information Retrieval* 3 (4), 333–389. [DOI](https://doi.org/10.1561/1500000019)

Wikimedia. *MediaWiki Content File Exports*. Türkçe Vikipedi, 1 Kasım 2026 aktarımı. [Aktarım belgeleri](https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports)

University of Glasgow, Information Retrieval Group. *Cranfield Test Collection*. [Koleksiyon arşivi](https://ir.dcs.gla.ac.uk/resources/test_collections/cran/). [ir_datasets veri ve etiket şeması](https://ir-datasets.com/cranfield.html)

Karakaya, Eyyüp Ahmet. 2026. *Arama 2.1 kaynak kodu ve deney kayıtları*. [Proje deposu](https://github.com/eyyupahmet24-arch/proje-2-1). [Faz planı](FAZ-PLANI.md). [Atlama deney raporu](FAZ-3-DENEY-RAPORU.md). [Türkçe model deneyi](FAZ-6A-MODEL-DENEYI.md). [Doğruluk araştırması](FAZ-6A-DOGRULUK-ARASTIRMASI.md). [Dağıtım ve lisans notları](DAGITIM-NOTLARI.md)
