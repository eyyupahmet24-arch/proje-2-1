# Proje 2.1 · Atlama işaretçileri ve Türkçe sorgu deneyleri

## 1. Koleksiyon nasıl parçalandı?

Wikimedia’nın 1 Kasım 2026 tarihli sıkıştırılmış XML dökümü SHA-256 ile doğrulandı. XML akışında ana makale alanındaki yönlendirme olmayan sayfalar alındı. 709.174 makale, dosyada okunma sırasına göre 88 adet 8.000 belgeli gruba ve 5.174 belgeli son gruba yerleştirildi. Parçalama ölçütü belge sayısı ve kaynak sırasıydı. Makalenin konusu, başlığı, terim dağılımı ve sorgulara alakası bu kararı etkilemedi.

Örneğin koleksiyonun 8.000. makalesi ilk parçanın yerel 8.000 numaralı belgesidir. 8.001. makale ikinci parçadaki yerel 1 numaralı belgedir. İkinci parçadaki bütün kimliklere aramada 8.000 eklenir. Asıl Wikimedia sayfa ve revizyon kimlikleri ayrıca saklanır.

### Dizin kurulum sırası

1. Bzip2 arşivi ve XML akış halinde açılır. İşlenen XML düğümleri serbest bırakılır. En fazla sınırlı sayıda 8.000 belgeli grup aynı anda hazırlanır ve işlenir.
2. Viki işaretleri, kaynak etiketleri ve medya bağlantıları temizlenir. Şablonlar genişletilmez. Başlık ve temiz metin, Türkçe harf dönüşümü, sözcüklere ayırma, durak sözcük eleme ve Snowball köklemesinden geçer.
3. Başlık ve metindeki işlenmiş sözcükler sayılır. Her parçada her terim için artan yerel DocID listesi, belge başına TF ve toplam belge frekansı yazılır.
4. DocID’ler fark dizisine çevrilir. Örneğin `[81, 86, 90, 101]`, `[81, 5, 4, 11]` olur. Bu örneğin dört farkı VB ile 4 bayt, dört düz 32 bit DocID 16 bayt tutar. TF değerleri ayrıca VB ile yazılır.
5. Her başlık ve metin kaydı, kaynak kimlikleriyle birlikte ayrı bir Zstandard çerçevesine yazılır. Belge tablosu çerçevenin konumunu, bayt boyutunu ve işlenmiş token sayısını tutar.
6. Parça dosyaları geçici konumda hazırlanıp tamamlandığında yayımlanır. Koleksiyon manifesti tüm parçalar hazır olduğunda yazılır.

| Dosya | İçerik | Hangi aşamada okunur? |
|---|---|---|
| `terms.jsonl` | Terim, parça içi df ve DocID/TF listelerinin bayt konumları | Dizin açılırken belleğe alınır |
| `postings.bin` | Terimlerin belge kimliği akışları | Boole sorgusunda gereken listeler |
| `frequencies.bin` | Belge başına terim frekansları | TF gerektiğinde ve bütünlük denetiminde |
| `documents.idx` | Belge konumu, sıkıştırılmış kayıt boyutu, token sayısı | Belge veya uzunluğu istendiğinde |
| `documents.zst` | Bağımsız çerçevelerde temiz makale kayıtları | Belge içeriği veya başlığı istendiğinde |
| `skips.bin` | Seçili listeler için atlama konumları | Atlama etkinleştirildiğinde |

Parça dosyaları atlama tabloları eklenmeden önce **1.219.227.781 bayt** tuttu. Bunun **391.648.474 baytı** terim sözlüklerine aitti. Sözlük, parça başına tutulduğu için bir terim birden fazla sözlükte yer alabilir. Makale kayıtlarının sıkıştırılmamış boyutu **1.303.878.717 bayt**, Zstandard boyutu **627.299.551 bayt**. Metin kayıtlarındaki azalma **%51,89**. 50.000 belgeli önceki eş biçim deneyinde DocID ve TF toplamı düz biçimde **92.687.320 bayt**, VB ile **26.410.808 bayt** idi. Bu iki ölçüm farklı bileşenleri ölçer.

### `güneş AND enerji` sorgusunun disk yolu

1. Motor sorguyu bir kez ayrıştırır ve iki terimi dizinle aynı şekilde normalleştirir.
2. Her parçanın bellek içindeki sözlüğüne bakar. Bir `AND` teriminin df değeri sıfırsa, önce o terim işlenir ve parça için boş sonuç alınır.
3. İki terim de varsa en küçük df'li liste önce açılır. Sözlükteki konum ve boyut bilgisi, `postings.bin` içinde yalnızca gerekli bayt aralığını okumayı sağlar. İki liste üzerinde kesişim hesaplanır.
4. Her parçada bulunan yerel kimlikler koleksiyon kimliklerine çevrilir ve sonuçlar birleştirilir.
5. Sonuç başlığı veya makale açıldığında belge tablosundan konum bulunur ve o belgenin çerçevesi açılır. Sorgu sırasında başlık ve metin dosyaları aday seçimi için taranmaz.

Motor her parçanın bellekteki sözlüğünden sözcüğün bulunup bulunmadığını ayrı ayrı kontrol eder. Açılış sırasında sözlükleri belleğe alır. Sorgu sırasında gerekli akışları okuyup gereken kayıtları çözer.

## 2. Atlama işaretçileri

Bir parçadaki gönderim listesinin uzunluğu `P` ise atlama aralığı `⌊√P⌋`. Örneğin 100 kayıtlı listede her 10. kayıt bir atlama noktasıdır. Her noktada mutlak DocID ve o kaydın hemen sonrasındaki bayt konumu saklanır. Konum, `10, 20, 30, …` sırasından bilinir. DocID'nin mutlak yazılması, önceki farkları açmadan o noktadan sonraki farkların hesaplanmasını sağlar.

Daha kısa listede aranan kimlik 540 olsun. Uzun listede atlama noktaları 500 ve 560 ise 500’e atlanır. 560 hedefin ötesinde olduğu için atlanmaz. Aranan kimlik tam 500 ise atlama noktasındaki kimlik doğrudan eşleşir. Aynı işlem `AND NOT` ifadesinde ilgili adayı elemek için kullanılır.

Uygulamada `P ≥ 16` olan listeler için tablo yazılır. Bir `AND` işleminin aday listesi, bakılan sağ listenin en çok yarısı büyüklüğündeyse atlamalı yol seçilir. Eşikler uygulama tercihidir. Sağ listenin sıkıştırılmış bayt aralığı diskte tek okumayla alınır ve işaretçi atlanan bölümdeki VB kayıtlarını çözmez. Sayaçlar VB'den çözülen kimlikleri ve atlamayla geçilen kayıtları ayrı ayrı sayar. `OR` birleşimi ve tek başına `NOT` normal liste okuyucusunu kullanır.

Atlama tabloları mevcut VB dizinlerine ek dosya olarak yazıldı. Tablonun özet değeri yanında kaynak sözlük ve gönderim akışının özetleriyle oluşturulan bir bağ bulunuyor. Tam doğrulama, her atlama kaydını sıkıştırılmış akıştan yeniden hesaplayarak da karşılaştırıyor.

## 3. Önceki sonuçlar ve yeni otomatik testler

| Aşama | Sonuç |
|---|---|
| Faz 1–2 ve ilk Vikipedi aktarımı | 30 otomatik test başarılı. Alt örneklerde düz ve sıkıştırılmış dizinler bağımsız referansla eşleşti. |
| İlk tam Vikipedi koşusu | 709.174 belge, 89 parça, 306 sorguda tam DocID eşitliği. Beş sıcak tekrarla VB p50 **14,60 ms**, p95 **68,71 ms**. |
| Bu çalışma | 48 otomatik test başarılı. 30 eski test ve 18 yeni test. |

18 yeni testin dağılımı aşağıda. Rastgele örnekler sabit tohumla yeniden üretilebilir.

| Grup | Test | Kapsam |
|---|---:|---|
| VB atlama akışı | 4 | Çok baytlı farkın atlama ofseti, işaretçiden hemen önce/eşit/hemen sonra, liste sonu, boş ve örtüşen/örtüşmeyen adaylar, 1.000 liste çiftinde kesişim ve fark. |
| Disk yürütme | 9 | Dengesiz AND’de daha az çözüm, AND NOT sınırı, OR birleştirmesi, eksik terimde sıfır çözüm, 1.000 üretimli iç içe sorguda üç disk biçiminin bağımsız küme sonucu, bozuk sözdizimi, eksik/uyumsuz ek dosya, bozuk veya akışla uyuşmayan atlama, yeniden üretim ve kaynak bağlantısı. |
| Parçalı dizin | 1 | Parçalar arası kimlikler, çapraz OR, NOT ve belge erişimi. |
| Türkçe aday deneyi | 4 | Bitişik ifade ve sözcük sırası, genişletmenin kapsama etkisi, başlığın metinden ayrı sınanması, senaryo sözdizimi ve bağımsız iç içe NOT referansı. |

333 sorguluk gerçek koleksiyon deneyi eski 306 ifadeye 27 yeni sabit sorgu ekler. Yeni grup iç içe ifadeler, çift ve iç içe NOT, dengesiz AND, Türkçe karakter/ek varyantları ve sınır durumlarını kapsar. Örneğin `(deprem AND (marmara OR izmit)) OR (gölcük AND 1999)` ifadesinin beklenen sonucu, sorgu çözümleyicisini çağırmadan önceden yazılmış küme işlemleriyle hesaplanır. Küme girdileri, kaydedilen makalelerin başlığı ve metninin yeniden okunmasıyla üretilir. Aynı terim çözümleyici hem dizin hem metin taramasında kullanılır.

Hız deneyinde bir başlangıç doğrulaması ve sorgu başına 10 süreli sıcak tekrar kullanıldı. Her tekrarın biçim sırası sabit tohumla karıştırıldı. p50 ve p95, sorgu başına medyanların dağılımından hesaplandı. Açılış, başlık ve makale okuma, sayaç toplama ve alakalılık sıralaması süre dışında bırakıldı.

## 4. Atlama deneyinin sonuçları

50.000 belgeli deneyde üç biçimin, tam koleksiyonda iki VB biçiminin döndürdüğü **333 sonuç listesi** bağımsız metin taramasıyla birebir eşleşti. Tam koleksiyonda 89 bölümün hem temel dosyaları hem atlama kayıtları doğrulandı.

| Koleksiyon ve biçim | Dizin parçası baytları | Çözülen DocID | p50 ms | p95 ms |
|---|---:|---:|---:|---:|
| 50.000 · Düz 32 bit | 343.347.700 | 2.184.063 | 1,513 | 5,897 |
| 50.000 · Gap + VB | 275.668.235 | 2.184.063 | 2,095 | 8,064 |
| 50.000 · Gap + VB + Skip | 282.320.539 | 2.030.517 | 1,671 | 8,045 |
| 709.174 · Gap + VB | 1.219.227.781 | 14.818.462 | 14,134 | 69,235 |
| 709.174 · Gap + VB + Skip | 1.266.752.261 | 13.333.454 | 10,612 | 70,406 |

Tam dizinde atlama tabloları **47.524.480 bayt** ekledi. Bu, tüm parça dosyalarının boyutunu **%3,90** artırdı. 82.873 sıçramada 1.350.142 kayıt atlandı. Sorgular boyunca çözülen toplam DocID sayısı **%10,02** azaldı. Erken biten liste sonları da toplam çözme farkına katkı verdi. Ortanca sorgu gecikmesi **%24,92** düştü. p95 **%1,69** arttı. Aynı makinede tek sıcak deney koşusu kullanıldı. Küçük gecikme farklarının oturumlar arası kararlılığı ölçülmedi.

| Sorgu grubu · tam dizin | VB p50 ms | VB + Skip p50 ms |
|---|---:|---:|
| Dengesiz AND | 4,240 | 0,515 |
| AND | 9,944 | 6,458 |
| AND NOT | 8,143 | 7,594 |
| OR | 8,763 | 8,907 |
| Parantezli temel sorgular | 24,611 | 24,970 |
| Tek veya iç içe NOT grubu | 196,755 | 196,577 |

Tek başına NOT çok büyük bir sonuç üretebilir. Örneğin `NOT (kuantum OR fotovoltaik)` **707.764 DocID** döndürdü. Bu örnekte 1.422 kayıt çözmek yeterliydi, fakat tamamlayıcı sonucu üretmenin de maliyeti var.

| Sorgu · tam dizin | Aday | VB çözüm | VB + Skip çözüm | Atlama |
|---|---:|---:|---:|---:|
| `Türkiye AND fotovoltaik` | 24 | 44.265 | 1.902 | 109 |
| `tarih AND kübit` | 10 | 20.624 | 300 | 14 |
| `güneş AND enerji` | 1.367 | 19.257 | 18.873 | 74 |
| `güneş AND (enerji OR enerjisi)` | 1.494 | 21.219 | 21.219 | 0 |

İlk tam koleksiyon koşusu 306 sorgu ve beş tekrar kullanmıştı. Önceki p50 ve p95 değerleri tarihsel sonuç olarak bölüm 3’te verildi. Atlama etkisi yukarıdaki eş koşullu 333 sorguluk karşılaştırmadan hesaplandı.

## 5. Gerçekçi Türkçe sorgu niyetleri ve aday kalitesi

10 senaryo elle yazıldı. Her senaryo doğal dilde bir bilgi ihtiyacını, onu temsil eden dar ve geniş iki Boole ifadesini, gözlenecek kalıpları ve beklenen birkaç makale başlığını içeriyor. Örneğin “1999 depreminde İzmit ve Düzce'de ne oldu, bunlar ayrı depremler miydi?” için dar ifade iki şehrin aynı belgede geçmesini şart koşuyor. Geniş ifade yer adlarını bir `OR` grubu olarak kullanarak her depremin kendi makalesine aday olma imkânı veriyor.

| Bilgi ihtiyacı | Dar aday | Geniş aday | Dar → geniş bulunan hedef |
|---|---:|---:|---:|
| Güneş panelinin elektrik üretmesi | 512 | 991 | 5 → 5 / 5 |
| 1999 İzmit ve Düzce depremleri | 10 | 326 | 1 → 2 / 2 |
| Kuantum bilgisayar ve kübit | 7 | 483 | 1 → 1 / 1 |
| Sera gazı ve küresel ısınma | 93 | 2.202 | 1 → 2 / 2 |
| Darwin ve doğal seçilim | 154 | 2.008 | 3 → 3 / 3 |
| İstanbul’un fethi | 96 | 3.254 | 2 → 2 / 2 |
| Mozart’ın iki operası | 20 | 505 | 1 → 3 / 3 |
| Wright kardeşlerin uçuşu | 43 | 442 | 0 → 1 / 1 |
| Mars’ın iki uydusu | 28 | 584 | 3 → 3 / 3 |
| Ev kedisi davranış ve beslenme | 48 | 556 | 0 → 2 / 2 |
| **Toplam** | **1.011** | **11.351** | **17 → 24 / 24** |

Başlığı birebir aranan listede 24 hedef makale bulundu. Sekiz başlık yazımı dökümde aynen bulunamadı ve paydaya alınmadı. Örneğin `İstanbul'un fethi` yazımı bulunmazken `İstanbul'un Fethi` bulundu. Gerçek kullanıcı oturumları yerine elle yazılmış ve aynı başlıklarla değerlendirilmiş bir pilot kullanıldı. Belge düzeyinde kapsamlı ilgililik etiketleri ve ayrı bir test kümesi sonraki kalite ölçümünün girdileri.

Genişletme, örnek hedef kapsamını **17/24’ten 24/24’e** çıkardı ve aday toplamını **11,23 katına** taşıdı. Kuantum senaryosunda 7 aday 483'e çıkarken dökümdeki tek birebir hedef her iki sorguda da bulundu. Mozart senaryosunda ise iki ek hedef makale bulundu. Bu karşılaştırma genişletme kazancının sorguya bağlı olduğunu gösteriyor.

İfade denetimi sözcükleri köklemeden, Unicode ve Türkçe harf normalizasyonundan sonra bitişik ve sırayla aradı. Başlık ile gövde ayrı denetlendi. Örneğin güneş senaryosunda başlığında seçili ifade geçen aday sayısı her iki biçimde **13**, başlık veya gövdesinde geçen aday sayısı **160 ve 254**. Bu mekanizma deney sırasında aday metinlerini okur. Arama motorunun Boole sözdiziminde tırnaklı ifade operatörü henüz bulunmuyor.

Bu aşamada ölçülen kalite göstergesi **eldeki hedef başlıkların aday kümesinde bulunması**. BM25 aşamasında aynı aday kümesi üzerinde belge kimliği sırası ve BM25 sırası karşılaştırılabilir. Precision@10 ve nDCG@10 için önceden sabitlenmiş, dereceli ilgililik etiketleri gerekir.

## 6. Tekrar çalıştırma

Komutlar proje kökünde, `wiki` bağımlılıkları kurulmuş bir Python ortamında çalıştırılır.

~~~powershell
python -X utf8 -m unittest discover -s tests -v
python -X utf8 -m arama21.wiki build-skips .local/trwiki-2026-11-01/full-index
python -X utf8 -m arama21.wiki search .local/trwiki-2026-11-01/full-index 'Türkiye AND fotovoltaik' --skips --stats --show 3
python -X utf8 -m arama21.wiki_benchmark .local/trwiki-2026-11-01/validation-50000 .local/trwiki-2026-11-01/benchmark-skips-50000.json --codec u32 vb vb-skip --extended --repeats 10 --workers 4
python -X utf8 -m arama21.wiki_benchmark .local/trwiki-2026-11-01/full-index .local/trwiki-2026-11-01/benchmark-skips-full.json --codec vb vb-skip --extended --repeats 10 --workers 4
python -X utf8 -m arama21.candidate_benchmark .local/trwiki-2026-11-01/full-index examples/turkce-sorgu-senaryolari.json .local/trwiki-2026-11-01/benchmark-candidates-full.json
~~~

Ham çıktılar `.local/trwiki-2026-11-01/` altında `benchmark-skips-50000.json`, `benchmark-skips-full.json`, `benchmark-candidates-full.json` ve `test-faz-3.log` dosyalarında. Boole JSON dosyaları 333 sorgunun tamamında aday sayısını, çözülen ve atlanan DocID sayaçlarını ve on ham gecikme ölçümünü içerir. Aday JSON dosyası 20 Boole ifadesinin metnini, 10 kullanıcı senaryosunu, eklenen ve çıkarılan aday sayılarını, hedef başlıkları ve tam ifade gözlemlerini içerir.
