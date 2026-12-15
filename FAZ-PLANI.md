# Proje 2.1 · Faz planı ve kabul testleri

**Hedef.** Türkçe Wikipedia’nın ana makale alanındaki güncel metinlerini otomatik içe aktar. Kendi Python motorunda sıkıştırılmış ters dizin kur. Aynı sorguda düz, VB ve VB + Skip sürümlerinin aynı belge kümesini verdiğini ve farklı miktarda iş yaptığını göster.

**Sıra.** Her faz bir öncekinin doğrulanmış çıktısını kullanır. Faz başında belirtilen testler ve çıkış koşulu o fazın teslimini belirler.

Gerçekleştirilen deneyler, sonuçlar, uygulama kararları ve açık kapsam [teknik raporda](TEKNIK-RAPOR.md#fazlar-ve-teslim-durumu) birlikte yer alır.

| Faz | Durum | Çıkışta elde edilecek çıktı |
|---|---|---|
| 0 · Fizibilite | Tamamlandı | Wikimedia aktarımı doğrulandı. 1.500 makalede VB ve atlama pilotu çalıştı. |
| 1 · Temel motor | Tamamlandı | TR/EN metin analizi, bellek içi dizin, Boole sorguları, örnek koleksiyon ve testler. |
| 2 · Kalıcı sıkıştırılmış dizin | Tamamlandı | 32 bit ve Gap + VB dosyaları, yeni süreçten yeniden açma ve bütünlük kontrolleri. |
| 3 · Sıkıştırılmış akışta atlama | Doğrulandı | √P işaretçileri, sıkıştırılmış tamponda atlama, üç sürümde sonuç eşitliği. |
| 4 · Wikimedia otomasyonu ve ölçek | Yerel aktarım doğrulandı | 709.174 makale diske aktarıldı. 89 parça ve 306 sorgu doğrulandı. Zamanlanmış bulut yayını bekliyor. |
| 5 · Ölçüm ve analiz | İlk deney tamamlandı | 333 Boole sorgusu ve 10 Türkçe aday senaryosu ölçüldü. Alternatif atlama aralıkları, ham CSV, Zipf ve Heaps grafikleri bekliyor. |
| 6A · Türkçe metinden Boole sorgusu | Yerel model karşılaştırması tamamlandı | 1.000 uzun sorguda Python, Qwen ve Gemma ölçüldü. Konu dışlaması ve bağımsız doğal sorgu doğrulaması açık. |
| 6B · BM25 puanlama ve sonuç listesi | Tamamlandı | BM25 ve 225 sorguluk Cranfield deneyi. Türkçe etiketli sıralama ölçümü açık. |
| 7 · Web demo ve teslim | GitHub teslimi doğrulandı | Kaynak, rapor ve tek komutla başlayan temiz klon demosu hazır. Web yayını açık. |
| 8 · Masaüstü demo | Doğrulandı | GitHub Releases üzerinden tam Windows kurulumu, sorgu izi ve BM25 açıklaması. |

## Faz 1 · Temel motor

- **Uygulama.** Unicode ve Türkçe harf normalizasyonu, Regex tokenizasyonu, durak sözcükleri, TR/EN Snowball, dinamik dizin, iki işaretçili kesişim, birleşim ve fark.
- **Kabul testi.** Üç belgede bilinen arama sonuçları, parantez ve operatör önceliği, boş koleksiyon, olmayan terim, yeni belge ekleme, tekrar eden sözcük ve hatalı sorgu testleri geçer.
- **Bağımsız kontrol.** Sabit tohumla üretilen 200 Boole sorgusu ve 250 liste çifti Python kümeleriyle doğrulanır.
- **Çıkış kanıtı.** Test komutu başarılı ve CLI örnek koleksiyonda beklenen DocID’leri gösterir.

## Faz 2 · Kalıcı dizin ve sıkıştırma

- **Uygulama.** Sürümlü ikili dosya biçimi. Sözlükte terim, df, postings başlama konumu ve uzunluğu. Aynı veri için 32 bit sabit genişlik ve Gap + VB. Belge deposu, belge uzunlukları ve BM25 için ayrı TF akışı. VB’de bayt başına 7 veri biti kullanılır ve en yüksek bit tamsayının son baytında 1 olur.
- **Kabul testi.** 0, 127, 128, 16.383, 16.384 ve desteklenen en büyük tam sayı VB kodlanıp birebir geri okunur. Kesik VB akışı, geçersiz artış, tutarsız ofset ve sürüm uyuşmazlığı açıklanabilir hataya dönüşür. Pozitif ve artan DocID doğrulanır. Boş ve tek kayıtlı liste çalışır.
- **Çıkış kanıtı.** Dizini kapatıp yeni bir Python sürecinde aç. Sabit ve rastgele sorgularda bellek içi motor ile iki disk sürümünün sonuçları %100 eşit olmalı. Dosya boyutları toplam ve bileşen bazında kaydedilir.
- **Sonuç.** 23 otomatik test geçti. 303 sabit ve sabit tohumlu sorgu üç depolama biçiminde Python kümeleriyle eşleşti. Her iki disk biçimi ayrı süreçlerde sorgulandı ve doğrulandı. Örnek disk boyutları README’de kayıtlı.

## Faz 3 · √P atlama işaretçileri

- **Uygulama.** P liste uzunluğu olmak üzere atlama aralığı `⌊√P⌋`. `P ≥ 16` olan listelerde mutlak DocID ve normal okumaya devam edilecek bayt ofseti saklanır. Liste konumu atlama sırasından elde edilir. İmleç hedefi aşmadan ileri taşınır. OR birleşim, NOT koleksiyon farkı olarak çalışır. Uygun AND NOT koşullarında atlamalı filtreleme kullanılır.
- **Kabul testi.** Hedef atlama ucuna eşitken eşleşme korunur. Hedef bir önceki veya bir sonraki DocID iken imleç doğru konumda kalır. Son atlama, tek kayıt, örtüşmeyen, tümü örtüşen ve dengesiz listeler test edilir.
- **Çıkış kanıtı.** Düz, VB ve VB + Skip sürümleri sabit sorgularda ve sabit tohumla üretilen en az 1.000 liste çiftinde aynı DocID’leri verir. Dengesiz bir örnek, atlamanın gerçekten daha az VB kaydı çözdüğünü sayaçla kanıtlar. Süre kazanımı Faz 5’te ölçülür.
- **Sonuç.** 1.000 liste çifti, 1.000 üretimli iç içe sorgu ve iki ölçekli gerçek koleksiyon deneyi tamamlandı. Tam koleksiyonda VB ve VB + Skip, 333 sorguda aynı DocID’leri verdi. [Faz 3 deney raporu](FAZ-3-DENEY-RAPORU.md)

## Faz 4 · Otomatik veri alma ve tam Türkçe dizin

- **Yerel sonuç.** 10.000 ve 50.000 makalede düz ve VB dizinleri 306 sorguda bağımsız metin taramasıyla eşleşti. 1 Kasım 2026 dökümündeki 709.174 ana makalenin yerel VB dizini de 306 sorguda aynı denetimi geçti. Aktarım `scripts/import-trwiki.ps1` ile tekrar çalıştırılabilir. Kurulum süresi, kayıt sayıları ve dosya boyutları yerel koleksiyon manifesti ile deney raporunda kayıtlıdır.
- **Uygulama.** Wikimedia tamamlanma listesi SHA-256 ile dosya keşfi ve doğrulama. Geçici dosyaya indirme ve imkân varsa kaldığı yerden sürdürme. Akışlı XML ve wikitext işleme. Ana makale alanı, başlık, sayfa ve revizyon kimliği ile kaynak bağlantısı. RAM bütçeli SPIMI parçaları, çok yönlü birleştirme, sürümlü yayın.
- **Ölçek sırası.** Aynı aktarım hattını 10.000, 100.000 ve tam Türkçe koleksiyonda çalıştır. Sabit Wikimedia döküm tarihi, işlenen belge sayısı ve atlanan sayfaların nedenleri manifestte tutulur.
- **Kabul testi.** Eksik SHA-256 listesi kurulumu başlatmaz. Hatalı dosya yayınlanmaz. Kesilen indirme veya dizin kurma yeniden denenebilir. Aynı sürüm tekrar çalışınca çift DocID üretmez. Yeni sürüm başarısız olursa eski dizinle sorgu çalışmaya devam eder. Başarıyla geçişte bir sorgu tek bir sürüme bağlanır.
- **Çıkış kanıtı.** Tam kurulumda tepe RSS, geçici disk zirvesi, işleme süresi, belge sayısı ve aktif dizin sürümü kaydedilir. 100.000 belge ölçümünden sonra tam kurulum makinesi seçilir. Bulut sağlayıcısı ve harcama bütçesi henüz seçilmedi.

## Faz 5 · Bilimsel deney

- **Karşılaştırmalar.** A = 32 bit düz, B = Gap + VB, C = Gap + VB + √P Skip. Aynı veri, ön işleme ve sorgular. İkinci deneyde √P/2 ve 2√P aralıklarını ölç. Aynı bilgi alanlarını saklayan dosyaları kıyasla.
- **Sorgular.** En az 300 sabit sorgu. Beş grupta en az 60’ar örnek. Gruplar, uzun × kısa AND, uzun × uzun AND, az örtüşen AND, OR ve NOT içeren karma sorgular. Grupları ölçüm öncesinde sabitle ve tamamını raporla.
- **Ölçüm.** Her sürümde sorgu başına en az 1 ısınma ve 10 ölçümlü tekrar. Aynı makine, karıştırılmış çalışma sırası, arayüz ve ayrıntılı sorgu izi kapalı. İş yükü gecikmesi için p50/p95, A–B ve B–C için sorgu başına eşleştirilmiş süre farkları. Güven aralığı gerekiyorsa sorgu bazında eşleştirilmiş bootstrap. Soğuk başlangıç ayrıca raporlanır.
- **Sistem metrikleri.** Dizin kurulum süresi, kurulum ve aramada tepe RSS, kalıcı disk, bayt/posting, çözülen DocID ve atlama sayısı. Makale deposu, sözlük, TF ve atlama tablosu boyutları ayrıca gösterilir.
- **Zipf ve Heaps.** Döküm ve ön işleme ayarını sabitle. Önce/sonra log-log grafikleri. Zipf için koleksiyon terim frekansı ve sıra, Heaps için birikimli token ve benzersiz terim sayısı. Uydurulan katsayıları, kullanılan aralığı ve uyumun bozulduğu bölgeleri göster.
- **Çıkış kanıtı.** Eşleşen DocID dizileri bütün sürümlerde birebir aynı. Kaynak sürümü, test sorguları, deney ayarları, ham CSV, grafik üretim adımları ve sonuçlar tek paket içinde. Cranfield ders deneyinde ve BM25 değerlendirmesinde kullanılır. Reuters ikinci bir performans koleksiyonu olabilir.

## Faz 6A · Türkçe metinden Boole sorgusu

- **Uygulama.** Orijinal cümleden alternatifleri, gerekli terim gruplarını, açık sözcük dışlamalarını ve belge özelliklerine ilişkin koşulları çıkar. Bu adımı kökleme ve durak sözcük temizliğinden önce çalıştır. Planı doğrulayıp mevcut Boole motoruna ver. PowerShell’de üretilen ifade, aday sayısı ve uygulanamayan koşullar gösterilir.
- **Karşılaştırma.** Python kuralları temel sürüm. Zemberek ve Stanza sözcük biçimi ve kapsam için ayrı yardımcılar. Qwen3.5-4B ve Gemma 4 E4B aynı Türkçe girdiler, aynı çıktı şeması ve aynı motorla karşılaştırılır. Kural, model ve geri dönüş sonuçları ayrı kaydedilir.
- **Kabul testi.** `veya`, `ve`, `hariç`, `olmayan`, “sadece … değil” ve “metninde … geçmeyen” örnekleri sınanır. Başlık, tür veya konum gibi bir koşulun uygulanması için ilgili alan verisi gerekiyorsa eksiklik gösterilir. Açık Boole kullanan kullanıcıların sorgusu olduğu gibi yürütülür.
- **Çıkış kanıtı.** Birbirinden ayrılmış geliştirme ve test girdileri, beklenen sorgu/koşullar, bulunan belge sayıları, yanlış dışlamalar, geçersiz model çıktıları ve gecikme kaydı. Seçilen yorumlayıcı ve sınırlamaları belgelendiğinde Faz 6B başlar.
- **Deney sonucu.** Aynı 1.000 uzun girdi ve 709.174 makale üzerinde Qwen 732, Gemma 533 tam aday eşleşmesi verdi. Kayıtlı yanıtlara ek model çağrısı olmadan doğrulanmış dışlama düzeltmesi uygulandığında Gemma 739'a çıktı. [Model deney raporu](FAZ-6A-MODEL-DENEYI.md)
- **Doğruluk araştırması.** Qwen’in konu dışlaması hataları kayıttan yeniden değerlendirildi. Türkçe kapsam doğrulaması, 9B karşılaştırması ve yeni doğal sorgu testi için deney sırası belgelendi. [Doğruluk araştırması](FAZ-6A-DOGRULUK-ARASTIRMASI.md)

## Faz 6B · BM25 puanlama ve sonuç listesi

- **Uygulama.** Açık Boole sorgusunun uygun belgelerini BM25 ile sırala. Serbest metin modunda sorgu terimlerinden en az birini içeren belgeleri aday al. Aday bulma süresi ve puanlama süresi ayrı ölçülür.
- **Kabul testi.** Bilinen TF, df ve belge uzunluğu değerleriyle elle hesaplanan BM25 puanları doğrulanır. Eşit puanlarda deterministik DocID sırası kullanılır. Olumsuz koşullar aday süzer. Salt NOT sorgusu Boole sonucu olarak gösterilir. Sıkıştırılmış ve düz dizin aynı sırayı üretir.
- **Çıkış kanıtı.** Cranfield sorgularında MAP ve nDCG@10. İlgililik etiketlerinin dönüşümü ve sonuç bağları belgelenir. Türkçe Wikipedia sıralaması için ölçülen kalite ancak ayrı bir etiketli sorgu setiyle raporlanır.

### Uygulama adımları

1. **Dizin verileri.** Mevcut TF akışlarını ve `documents.idx` tablosundaki işlenmiş token sayılarını oku. Diski açtıktan sonraki ilk puanlı sorguda uzunlukları belleğe al. Küresel `N` ve `df` için parça değerlerini topla. `avgdl`, küresel token toplamının `N` değerine bölümüdür. Sıfır tokenlı belgeler de `N` içindedir.
2. **Aday seçimi.** Açık Boole ifadesini mevcut ayrıştırıcı ve varsa atlama işaretçileriyle yürüt. Serbest metinde çözümleyiciden çıkan tekil terimleri `OR` ile birleştir. İç içe `NOT` düğümlerinde işaret her düzeyde çevrilir. Bir terim en az bir pozitif konumda geçiyorsa belgeye en fazla bir kez katkı verir. Yalnız negatif terimleri olan ifadeler puansız Boole sonucu ve artan DocID sırası döndürür.
3. **Sıralama.** [Araştırmadaki BM25 formülünü](FAZ-6-ARASTIRMA.md#4-mevcut-dizinden-bm25-ve-sonuç-listesi) pozitif IDF, `k1=1.2` ve `b=0.75` ile uygula. Bütün parçaları aynı küresel ağırlıklarla puanla. İlk K için sınırlı bir öncelik kuyruğu kullan. Eşit skorlarda küçük DocID öne gelir. Aday sayısını sınırdan bağımsız hesapla.
4. **Sonuç listesi.** CLI’da `--rank boolean` ve `--rank text`, PowerShell’de `:bm25` ve `:metin` komutlarını sun. Toplam aday sayısını, gösterilen sonucu ve iki süreyi yaz. Gösterilecek belgelerden başlık, kısa önizleme ve mevcut kaynak revizyonunu oku. Puan açıklamasında uzunluk düzeltmesini ve eşleşen her terimin TF, küresel df, IDF ve skor katkısını göster.
5. **Doğrulama.** Elle hesaplanan skoru, boş dizini, eşit skoru, iç içe olumsuzluğu ve eski dizinleri test et. Bellek, tek disk dizini ve parçalı dizinde aynı veriyle ilk K eşitliğini sınayarak biçim farklarını denetle. Cranfield’da üç kolun bütün sorgularını değerlendir, sorgu başına sonuçları kaydet ve mevcut Türkçe Vikipedi dizininde komutları dene.

### Cranfield sonucu

Dondurulan Glasgow arşivi 1.400 İngilizce belge, 225 sorgu ve 1.837 ilgililik etiketi içerir. Başlık ve özetler İngilizce Snowball köklemesi ve durak sözcük listesiyle VB dizinine yazıldı. Qrels sorgu kimliği dosyadaki bir tabanlı sıradan eşlendi, özgün `.I` değeri ayrıca kaydedildi. `-1` etiketi ve etiketsiz belgeler 0 kabul edildi. MAP, 1–4 değerlerini ilgili sayar ve tüm sonucu kullanır. nDCG@10 kazancı `2^derece - 1` ile hesaplanır. Eşit BM25 puanı artan DocID ile çözülür. [Glasgow koleksiyonu](https://ir.dcs.gla.ac.uk/resources/test_collections/cran/) · [Cranfield şeması ve etiket dağılımı](https://ir-datasets.com/cranfield.html)

| Aday seçimi ve sırası | MAP | nDCG@10 | Adayı olmayan sorgu | Ortalama aday |
|---|---:|---:|---:|---:|
| Tüm terimler zorunlu, DocID sırası | 0,01062 | 0,01129 | 216 | 0,09 |
| Aynı AND adayları, BM25 sırası | 0,01007 | 0,01134 | 216 | 0,09 |
| Terim birleşimi, BM25 sırası | 0,30569 | 0,30167 | 0 | 976,94 |

Terim birleşimi ve BM25 kolunda aday bulma p50/p95 değeri 2,05/4,21 ms, sıralama p50/p95 değeri 2,48/4,09 ms ölçüldü. Bu tek yerel koşu, 1.400 belgede tam sıralama yapar ve süreler dizinin açılışını ve sorgunun tokenizasyonunu kapsamaz. Yerel sorgu kayıtları `.local/faz-6b/cranfield-sonuclar.json` dosyasına üretilir. [Cranfield deney komutu](README.md#faz-6b--bm25-ile-sıralı-arama)

### Türkçe Vikipedi doğrulaması

709.174 belgeli ve 89 parçalı VB dizininde `:bm25 güneş AND enerji AND NOT kömür` 1.216, `:metin güneş enerjisi` 12.125 aday döndürdü. İlk sorgunun sonuçlarında revizyon URL’si ve yalnızca `güneş` ile `enerji` puan katkısı yer aldı. `:bm25 NOT kömür` 706.926 adayı puansız Boole sonucu olarak döndürdü. 10.000 belgeli ayrı Vikipedi dizininin düz ve VB biçimlerinde dört sorgunun aday sayısı ve ilk 25 sonucu, BM25 puanları ve açıklamalarıyla birlikte eşleşti. Bu koşular Türkçe dizinde yürütme doğruluğunu sınar. Sıralama kalitesi için derecelendirilmiş Türkçe ilgililik verisi gerekir. [PowerShell komutları](README.md#faz-6b--bm25-ile-sıralı-arama)

## Faz 7 · Web demo ve teknik teslim

- **Uygulama.** Sonuç başlığı, kısa metin, kaynak ve dizin tarihi. Sorgu Laboratuvarı, üç dizin sürümünde sonuç eşitliğini, atlama anındaki DocID’leri ve uygun sorgularda BM25 terim katkılarını gösterir.
- **Kabul testi.** Ağ bağlantısı olmadan hazır yerel dizinden sorgu çalışır. Boş sonuç, hatalı sorgu ve çok sonuç üreten sorgu arayüzde doğru görünür. Web ve CLI aynı dizin sürümünde aynı Boole adaylarını bulur. Başarısız yeni kurulum simülasyonunda mevcut sürüm açılır kalır.
- **Çıkış kanıtı.** Python kaynak kodu, kurulum adımları, örnek dizin, deney dosyaları, akademik formatta rapor ve uçtan uca çalışan canlı demo. Rapor, istenen kuramı, mimariyi, deneyleri, bulguları ve sınırlamaları içerir.

## Faz 8 · Masaüstünde arama ve sorgu gözlemi

- **Arama.** Aynı yerel dizinde serbest metni, açık Boole sorgularını ve kurallarla yorumlanan Türkçe sorguları çalıştır. İlk 20, 50, 100 veya 200 sonucu başlık, özet, kaynak bilgisi ve varsa görselle kart olarak göster. Karttan yerel belgeyi ve kaynak revizyonu aç.
- **Adım adım gözlemleme.** Sorgu dönüşümünü, gerçek küme işlemlerini, örnek ara DocID’leri, atlama noktalarını ve sıralama kuralını göster. Eşleşen bütün koleksiyon DocID’lerini sayfala. Seçilen kart için BM25 puanını, uzunluk düzeltmesini ve terim katkılarını sayısal değerleriyle göster.
- **Windows kurulumu.** Türkçe kurulum sihirbazında dosya kopyalama ilerlemesini göster. İlk çalıştırma dahil her açılışta yerel dizin parçalarının yükleme ilerlemesini bildir.
- **Kaynaktan açılış.** `python scripts/start-desktop.py` bağımlılıkları kurar, 709.174 belgeli dizini GitHub’dan indirip doğrular ve masaüstü penceresini açar. `--demo` üç örnek belgeyi açar ve `güneş AND enerji` sorgusu iki sonuç verir. [Kurulum ve örnek sorgular](README.md#klon-ve-kurulum)
- **Kabul testi.** İki sekmede aynı belgeler aynı sırada gelir. Boş ve hatalı sorgular görünür bir mesaj üretir. Salt `NOT` sorgusunda puansız DocID sırası kullanılır. Yerel metinler bağlantı olmadan açılır ve mevcut görseller arka planda yüklenir.

## Açık kapsam kararları

- **Sabit.** Projenin çekirdeği Gap + VB, √P Skip, Boole araması ve ölçümlerdir. Türkçe Wikipedia tam sürüm hedefi ve Cranfield/Reuters karşılaştırma hattı korunur.
- **Sonraki karar.** İngilizce Wikipedia’nın tamamı ve ikinci postings kodlayıcısı ek deneylerdir. Nihai makine ve bulut maliyeti 100.000 belge ölçümüyle belirlenir.
