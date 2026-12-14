# Proje 2.1 · Türkçe Wikipedia arama motoru

Türkçe Vikipedi için Boole ve BM25 araması yapan komut satırı ve masaüstü uygulaması. Kalıcı ters dizin 32 bit düz veya Gap + Variable Byte biçiminde kurulabilir. [Teknik rapor](TEKNIK-RAPOR.md) · [Teknik rapor PDF](https://github.com/eyyupahmet24-arch/proje-2-1/releases/latest/download/Arama21-Teknik-Proje-Raporu.pdf) · [Faz planı](FAZ-PLANI.md)

[Akademik teknik raporu PDF olarak aç](output/pdf/Arama21-Teknik-Proje-Raporu.pdf)

## Windows’ta tam sürümü kur

1. [Arama21-Kurulum.exe dosyasını indir](https://github.com/eyyupahmet24-arch/proje-2-1/releases/latest/download/Arama21-Kurulum.exe) ve Windows x64 üzerinde çalıştır. İndirme yaklaşık 890 MB.
2. Son ekrandaki **Arama 2.1’i aç** seçeneğini işaretli bırak ve **Bitir**’e bas. Sonraki açılışlarda Başlat menüsündeki **Arama 2.1** kısayolunu kullan.
3. Açılış ekranında 89 dizin parçasının yüklenmesini bekle. Sağ üstte **Yerel dizin · 709.174 belge** göründüğünde `Erzincan` gibi bir konu veya `güneş AND enerji` gibi bir Boole sorgusu ara.

Windows paketi Python çalışma zamanını ve 1 Kasım 2026 tarihli tam Türkçe Vikipedi dizinini içerir. Arama ve belge okuma ilk açılış dahil çevrimdışı çalışır. Kart görselleri bağlantı gerektirir. [Sürüm ve SHA-256 bilgisi](https://github.com/eyyupahmet24-arch/proje-2-1/releases/latest) · [Veri kaynağı ve lisanslar](DAGITIM-NOTLARI.md)

## Klon ve kurulum

Git, Python 3.11 veya üstü ve grafik masaüstü oturumu gerekir. İlk çalıştırmada bağımlılıklar internetten kurulur. API anahtarı gerekmez.

```powershell
git clone https://github.com/eyyupahmet24-arch/proje-2-1.git
cd proje-2-1
python scripts/start-desktop.py
```

Son komut sanal ortamı kurar, örnek arama dizinini hazırlar ve masaüstü penceresini otomatik açar. Daha sonra aynı komutla tekrar açabilirsin. Linux veya macOS üzerinde `python3 scripts/start-desktop.py` kullan. Teslim denemesi Windows x64 ve Python 3.12 ile yapıldı.

## Masaüstü demosu

Kaynak demo, **Güneş enerjisi**, **Güneş kolektörü** ve **Kömür** adlı üç örnek makaleyi açar. Uygulamanın sağ üstünde **Demo dizini · 3 belge** yazar.

| Örnek sorgu | Beklenen sonuç |
|---|---|
| `güneş AND enerji` | İki sonuç, Güneş enerjisi ve Güneş kolektörü |
| `kömür` | Bir sonuç, Kömür |
| `Erzincan` | Sıfır sonuç, örnek belgelerde geçmiyor |

**Adım adım gözlemleme** sekmesinde Boole işlemlerini, aday belge kimliklerini ve BM25 puan katkılarını inceleyebilirsin. Bir sonuç kartı belgeyi açar.

## Tam dizini kaynak kodla kullan

Windows paketini varsayılan konuma kurduysan klonladığın depodaki kaynak kodu paketin kendi verisiyle açabilirsin. PowerShell’de depo klasöründen çalıştır.

```powershell
python scripts/start-desktop.py --index "$env:LOCALAPPDATA/Programs/Arama21/_internal/data"
```

Windows paketi kurmadan kullanmak için [709.174 belgeli hazır arama dizinini indir](https://github.com/eyyupahmet24-arch/proje-2-1/releases/latest/download/Arama21-Turkce-Vikipedi-Dizini.zip). Bu ZIP aynı 89 parçalı arama dizinini içerir. Dosyayı depo klasörüne kaydet ve PowerShell’de şu komutları çalıştır.

```powershell
Expand-Archive -LiteralPath .\Arama21-Turkce-Vikipedi-Dizini.zip -DestinationPath .local/wiki-release
python scripts/start-desktop.py --index .local/wiki-release/full-index
```

Linux ve macOS’ta ZIP’i açtıktan sonra `python3 scripts/start-desktop.py --index <full-index-klasörü>` kullan. `--index` yolunu, içinde `collection.json` bulunan klasöre ver. Dizin hazır olduğu için veri aktarımı veya yeniden dizinleme gerekmez. Ham Vikipedi dökümünden aynı veri hattını yürütmek için [yerel aktarım adımlarına](#türkçe-wikipedia--yerel-aktarım) bak.

## Komut satırı ve testler

Masaüstü demosu açıldıktan sonra aşağıdaki komutları yeni bir PowerShell penceresinde depo klasöründen çalıştırabilirsin.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -X utf8 -m arama21 examples/uc-belge.jsonl "kedi AND NOT mama"
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

Örnek komut `D2` belgesini döndürür. Masaüstünü açmadan testleri çalıştırmak için önce `python -m venv .venv`, sonra `.\.venv\Scripts\python.exe -m pip install ".[wiki]"` çalıştır. Linux ve macOS’ta sanal ortamın Python yolu `.venv/bin/python` olur. Yalnızca JSONL komut satırı kullanımı için `pip install .` yeterlidir. JSONL dosyasında her satır bir belge içerir. Hem `title` hem `text` aranır. İngilizce analiz için `--language en`, gövdelemeyi kapatmak için `--no-stemming` kullanılır.

Aşağıdaki ayrıntılı örneklerde `python` komutunu sanal ortamın Python yolu ile çalıştırın veya sanal ortamı etkinleştirin.

Yeni Türkçe dizinlerde [il adları](https://www.icisleri.gov.tr/valilikler) kökleme sırasında korunur. `erzincan` ve `Erzincan’da` aynı `erzincan` dizin terimine dönüşür. Bu kuralın kullanımı dizin manifestinde kaydedilir. Önceden kurulmuş dizinler kendi çözümleyici ayarıyla açılır. Tam koleksiyonda kuralı etkinleştirmek için kaynak dökümünden yeni bir hedef dizin oluşturup uygulamayı `--index` ile o dizine yönlendirin.

Operatörler büyük harfle yazılır. Öncelik sırası `NOT > AND > OR`. Parantez önceliği değiştirir. `kedi mama` gibi çok terimli sorgularda operatör açıkça yazılır. Aranabilir bir terim bulunamazsa boş liste gelir. Terim durak kelimesi olduğu için dizinden çıkarılmışsa motor sorguyu açıklayıcı bir hatayla durdurur. Böylece örneğin `NOT` altında duran bir durak kelimesi sessizce tüm koleksiyona dönüşmez.

## Faz 2 · Dizin dosyalarını oluştur, denetle ve sorgula

```powershell
python -m arama21 build examples/uc-belge.jsonl .local/duz --codec u32
python -m arama21 build examples/uc-belge.jsonl .local/vb --codec vb
python -m arama21 inspect .local/duz --verify
python -m arama21 inspect .local/vb --verify
python -m arama21 search .local/duz "kedi AND NOT mama"
python -m arama21 search .local/vb "kedi AND NOT mama"
```

`build` tamamlanmış bir dizini tek adımda hedefe taşır ve var olan dizinin üzerine yazmaz. Tekrar kurmak için başka bir hedef adı kullan. `search` açılışta sürümü, dosya boyutlarını ve sözlük ofsetlerini kontrol eder. `inspect --verify` ayrıca SHA-256 değerlerini, bütün postings ve TF kayıtlarını, belge konumlarını ve belge uzunluklarını doğrular. `search` için kaynak JSONL dosyasına ihtiyaç yoktur.

| Dosya | İçerik |
|---|---|
| `manifest.json` | Biçim sürümü, kodlama, metin çözümleyici ayarları, kayıt sayıları, dosya boyutları ve SHA-256 özetleri. |
| `terms.jsonl` | Her terim için df ve iki ikili akışın bayt aralıkları. |
| `postings.bin` | 32 bit sürümde mutlak DocID. VB sürümünde ilk DocID ve ardışık farklar. |
| `frequencies.bin` | DocID sırasıyla aynı sırada pozitif terim frekansları. |
| `documents.jsonl` | Belgelerin özgün başlığı ve metni. |
| `documents.idx` | Belge başına metne erişim ofseti, kayıt boyutu ve ön işlemeden sonraki token sayısı. |

32 bit değerler little-endian yazılır. VB’de her baytın alt 7 biti veri, üst biti sayının son baytını işaretler. Örneğin `[81, 86, 90, 101]` listesinin farkları `[81, 5, 4, 11]`, VB çıktısı ise onaltılık `D1 85 84 8B` olur. Her terimin ilk DocID farkı sıfırdan başlar. TF değerlerine fark alma uygulanmaz. Boole araması sadece DocID akışını açar.

Üç belgeli örnekte DocID ve TF dosyaları toplamı **72 bayttan 18 bayta**, tüm dizin **1.019 bayttan 954 bayta** düştü. Toplam boyuta başlık ve metin, sözlük, belge tablosu ve manifest de dahil. Koleksiyon ölçeği ölçümleri aşağıda verilmiştir.

## Türkçe Wikipedia · Yerel aktarım

İlk gerçek veri deneyi, **1 Kasım 2026** tarihli Türkçe Wikipedia dökümünden dosya sırasıyla seçilen 10.000 makalede yürütüldü. Tam koleksiyonu kurmak için Windows üzerinde PowerShell 7 (`pwsh`), `curl.exe` ve birkaç GB boş disk alanı gerekir. Betik yaklaşık 1,39 GB dökümü indirir ve resmî SHA-256 özetini doğrular. Ana makale alanındaki sayfaları akışlı okur, yönlendirmeleri sayar ve makaleleri varsayılan olarak 8.000 belgeli parçalara ayırır. Tamamlanan parçalar, yinelenen kurulumda yeniden kullanılabilir. Koleksiyon sorguya, bütün parçalar tamamlandığında yazılan `collection.json` ile açılır.

```powershell
python -m pip install -e ".[wiki]"
pwsh -NoProfile -File scripts/import-trwiki.ps1 -Date 2026-11-01 -Python .\.venv\Scripts\python.exe
python -m arama21.wiki search .local/trwiki-2026-11-01/full-index "güneş AND enerji"
python -m arama21.wiki build-skips .local/trwiki-2026-11-01/full-index
python scripts/start-desktop.py --index .local/trwiki-2026-11-01/full-index
```

Betik ham dökümü Wikimedia’nın `.bz2` biçiminde tutar. Ters dizinde DocID farkları ve TF, Variable Byte ile kodlanır. Tam aktarımda temiz başlık ve metin belge başına ayrı Zstandard kaydı olarak saklanır. Sonuç açılırken `documents.idx` tablosu ilgili kaydın bayt aralığını verir. Bu sayede bir belge için arşivin tamamını açmak gerekmez. Küçük deneylerin JSONL biçimi de okunabilir. Wikimedia sayfa ve revizyon kimlikleri XML’de mevcutsa saklanır. Şablon genişletme uygulanmadığı için yalnızca genişletilmiş görünümdeki bazı içerikler temiz metinde temsil edilmeyebilir.

| İlk 10.000 makale · 4 parça | Düz u32 | Gap + VB |
|---|---:|---:|
| DocID ve TF toplamı (bayt) | 30.134.048 | 8.366.484 |
| Parça dosyalarının toplamı (bayt) | 118.716.946 | 96.150.742 |
| Sıcak sorgu p50 (ms) | 0,567 | 0,744 |
| Sıcak sorgu p95 (ms) | 1,942 | 2,726 |

Her iki biçim, **306 sorguda** saklanan metinleri tekrar okuyup Python küme işlemleriyle hesaplanan bağımsız sonuçların tamamıyla eşleşti. Zaman ölçümleri sorgu başına 10 sıcak tekrardan elde edilen medyanlar üzerinden hesaplandı. Belge başlığı getirme ve açılış süreleri dışarıda tutuldu. Bu tablo dosyanın ilk kısmına ait. Tam Wikipedia veya Lucene performansını temsil etmez. Ham deney çıktısı `.local/trwiki-2026-11-01/benchmark-10000.json` konumunda.

İlk 50.000 ve 100.000 makale için aynı 306 sorgu ayrıca doğrulandı. 50.000 makalede aynı depolama içeriği düz dizinde **343.347.700 bayt**, VB dizininde **275.668.235 bayt** tuttu. Aynı ölçümde VB’nin p50 ve p95 süreleri **3,492 ms ve 16,336 ms**, düz biçimin süreleri **2,691 ms ve 12,725 ms** oldu. 100.000 makalenin VB dizininde p50 **3,208 ms**, p95 **11,951 ms** ölçüldü. Ölçümlerin her biri kendi deney koşullarıyla birlikte değerlendirilir.

### Tam Türkçe Wikipedia dökümü

1 Kasım 2026 dökümünün tamamı SHA-256 denetiminden geçti. Ana makale alanındaki **709.174 makale** 89 parça olarak yaklaşık **58 dakikada** dizinlendi. Kapsam dışındaki 2.428.906 sayfa ve 337.878 yönlendirme dizine alınmadı. Dizin parçaları **1.219.227.781 bayt** tuttu. Başlık, metin ve kaynak kimliği kayıtları Zstandard ile **1.303.878.717 bayttan 627.299.551 bayta** düştü. Bu kayıtların sıkıştırılmamış boyutu Zstandard çerçeve başlıklarından toplandı.

89 parçanın tamamı dosya özeti ve kayıt yapısı denetiminden geçti. Saklanan metinleri baştan tarayan referans hesapla **306 sorgunun tamamında** aynı belge kimlikleri elde edildi. Beş sıcak tekrarlı aday bulma ölçümünde p50 **14,60 ms**, p95 **68,71 ms** oldu. Açılış, makale okuma ve sıralama bu süreye dahil edilmedi. Tam koleksiyonda ölçülen biçim Gap + VB idi. Koleksiyon manifesti `.local/trwiki-2026-11-01/full-index/collection.json`, ayrıntılı sorgu sonuçları ve süreler `.local/trwiki-2026-11-01/benchmark-full.json` konumunda.

### Faz 3 · Atlama ve Türkçe sorgu deneyi

Var olan bir VB dizinine `build-skips` komutuyla atlama tablosu eklenir. `search --skips` seçeneği, uygun `AND` ve `AND NOT` adımlarında atlama yapar. Vikipedi CLI'ında `--stats`, çözülen kimlik ve atlama sayaçlarını yazdırır.

~~~powershell
python -X utf8 -m arama21.wiki build-skips .local/trwiki-2026-11-01/full-index
python -X utf8 -m arama21.wiki search .local/trwiki-2026-11-01/full-index 'Türkiye AND fotovoltaik' --skips --stats --show 3
~~~

[Faz 3 deney raporu](FAZ-3-DENEY-RAPORU.md) disk okuma yolunu, 48 otomatik testin kapsamını ve Boole ile aday kalitesi deneylerinin tekrar çalıştırma komutlarını içerir.

### PowerShell’de aramayı dene

İsteğe bağlı model deneyi Windows ve yerel `llama.cpp` sunucusu gerektirir. [Model deneyi ve indirme kaynakları](FAZ-6A-MODEL-DENEYI.md) üzerinden Q4_K_M GGUF dosyasını ve Windows çalışma zamanını indirin. Standart ağırlığı `.local/faz-6a/Qwen3.5-4B-Q4_K_M.gguf`, Türkçe SFT ağırlığını `.local/faz-6a/Qwen3.5-4B-Turkish-SFT-Q4_K_M.gguf` olarak kaydedin. CPU arşivini `.local/faz-6a/llama-cpu/`, isteğe bağlı Vulkan arşivini `.local/faz-6a/llama-vulkan/` altında açın. Her klasörde `llama-server.exe` ve arşivdeki DLL’ler birlikte olmalıdır.

Tam dizinde atlama tablosunu ürettikten sonra standart model için `.\scripts\arama-qwen.ps1 -Python .\.venv\Scripts\python.exe -CpuOnly` çalıştırın. Türkçe SFT için `-TurkishSft`, Python düzeltmesini kapatmak için ayrıca `-NoPythonSupport` ekleyin. Ayrı Vercel AI Gateway deneyinde gereken ortam değişkeni [.env.example](.env.example) içinde listelenmiştir ve kabukta tanımlanır.

Başlatıcı ekran kartı katmanlarını boş belleğe göre ayarlar. Vulkan başlatılamazsa CPU sunucusunu dener. CPU yolunu doğrudan seçmek için `.\scripts\arama-qwen.ps1 -CpuOnly` kullanılabilir.

Standart Qwen oturumu, olumlu arama terimlerinin cümledeki dayanaklarını ve açık zorunlu koşulların kapsamını kontrol eder. Reddedilen planın nedeni ekranda gösterilir. Kurallı aramayı elle denemek için `:yorumla` kullanılır. Konu veya tür koşulu yürütülemiyorsa adaylar kısmi sonuç olarak gösterilir.

`Sorgu>` satırına kısa bir konu veya Türkçe arama isteği yazılabilir. Örneğin `küresel ısınma`, `Türkiye hariç küresel ısınma` ve `Küresel ısınma. Metninde kömür geçmesin.` İkinci örnekte coğrafi dışlama kısmi sonuç uyarısıyla gösterilir. Standart modelin ilk planı doğrulanamazsa aynı metin örneksiz kısa bir istemle bir kez daha denenir. Her iki plan da reddedilirse yalnızca metinde doğrudan tanınan tek dışlama ve iki sözcüklü bir konu birlikte bulunduğunda kısa sorgu doğrudan çalıştırılır.

Model ve tam dizin hazır olduğunda Türkçe cümleni `Sorgu>` satırına yaz. İki SFT modu da cümlenin tamamını aynı istemle modele verir. Python desteği, model planı reddedildiğinde metinde dayanağı olan sınırlı dışlama hatalarını düzeltir. Başarılı planın olumlu terimleri ve AND/OR grupları korunur. Konu dışlaması varsa uygulanamayan koşul olarak ekranda gösterilir. SFT planı çalıştırılamazsa konsol bunu bildirir. Kurallı yol için `:yorumla` kullanılabilir. Büyük harfli `AND`, `OR` veya `NOT` içeren ifadeler doğrudan Boole motorunda çalışır. Çıkış için `:çıkış` yaz.

İki destek modunun aynı yanıt üzerinden ölçülmesi için `scripts/test-faz-6a-model.ps1` betiğinde `-Prompt boolean -ComparePythonAssist` kullan. Deney günlüğünde modelin ham çıktısı ve iki aday kümesinin değerlendirmesi aynı sorgu kaydında yer alır. Doğal deneme örnekleri `examples/faz-6a-turkish-sft-dogal.json` dosyasında.

~~~powershell
.\scripts\arama.ps1
~~~

Oturum, tam Vikipedi dizinini bir kez açar. Her sorguda kullanılan ifadeyi, aday belge sayısını ve aday bulma süresini gösterir. Boole operatörlerini büyük harfle yaz. Düz metin girildiğinde işlenmiş sözcükler varsayılan olarak `AND` ile birleştirilir. Düz metindeki `olmayan` gibi sözcükler otomatik olumsuzluk operatörüne dönüşmez. Çıkmak için `:çıkış` yaz. Farklı bir dizin için `-Index`, atlamasız arama için `-NoSkips` kullan.

Faz 6A’nın kurallı sorgu denemesi için cümlenin başına `:yorumla` ekle. Örneğin `:yorumla Türkiye’deki memeli olmayan su canlıları`. Bu mod metinden bir Boole ifadesi çıkarır, aday sayısını gösterir ve mevcut dizinde uygulanamayan koşulları belirtir.

### Boole sorgusu nasıl yürütülür?

1. Sorgu bir kez ayrıştırılır. Parantezler ve `NOT > AND > OR` önceliği, işlenecek ifade ağacını belirler.
2. Terim sözlüğü, her kelimenin sıralı DocID listesinin dosyada nerede olduğunu ve kaç belgede geçtiğini gösterir.
3. `AND` listelerin kesişimini bulur. Liste uzunlukları `n` ve `m` olduğunda iki işaretçili kesişimin zaman karmaşıklığı `O(n+m)` olur. Birden fazla terimli `AND` sorgusunda kısa listeler önce denenir ve ara sonuç boşalınca kalan işlemler atlanır.
4. `OR` sıralı birleşim, `NOT` koleksiyona göre fark uygular. `A AND NOT B` doğrudan A’dan B’yi çıkarır. Bu durumda motor yalnızca A ve B listeleri üzerinde çalışır.

Buradaki gecikme ölçümleri aday DocID hesabını kapsar. Sıralama kalitesi, bellek kullanımı ve başka bir motorla hız karşılaştırması için ayrı deney gerekir.

## Faz 6B · BM25 ile sıralı arama

PowerShell oturumunda `:bm25 güneş AND enerji AND NOT kömür` Boole adaylarını puanlar. `:metin güneş enerjisi` işlenmiş sözcüklerden en az birini içeren belgeleri puanlar. `:bm25 NOT kömür` adayları DocID sırasıyla ve puansız gösterir. Sıralı komutlar ilk 10 sonucu, toplam aday sayısını, süreleri ve BM25 terim katkılarını gösterir.

```powershell
python -X utf8 -m arama21.wiki search .local/trwiki-2026-11-01/full-index "güneş AND enerji AND NOT kömür" --skips --rank boolean --show 5 --explain
python -X utf8 -m arama21.wiki search .local/trwiki-2026-11-01/full-index "güneş enerjisi" --rank text --show 5 --explain
```

Aynı `--rank` ve `--explain` seçenekleri `python -m arama21 memory` ve `python -m arama21 search` için de geçerlidir. Python API’sinde `from arama21 import rank` ile `rank(index, query, mode="text", limit=10, explain=True)` çağrısı kullanılabilir. Sonuç sınırı yalnızca gösterilen belgeleri etkiler. BM25 açıklamasında `avgdl` ortalama belge uzunluğu, `df` terimi içeren belge sayısı, `tf` belgedeki terim sayısıdır.

Cranfield deneyini tekrar çalıştırmak için arşivi indirin. Komut, arşivin SHA-256 değerini doğrular ve sorgu başına sonuçları JSON’a kaydeder. [Faz 6B planı ve ölçümleri](FAZ-PLANI.md#faz-6b--bm25-puanlama-ve-sonuç-listesi)

```powershell
New-Item -ItemType Directory -Force .local/faz-6b | Out-Null
curl.exe -fL "https://ir.dcs.gla.ac.uk/resources/test_collections/cran/cran.tar.gz" -o .local/faz-6b/cran.tar.gz
python -X utf8 -m arama21.cranfield_benchmark .local/faz-6b/cran.tar.gz .local/faz-6b/cranfield-sonuclar.json
```

## Faz 8 · Windows masaüstü uygulaması

Windows x64 paketleme betiği `dist/Arama21-Kurulum.exe` dosyasını üretir. Türkçe sihirbaz tam Vikipedi dizinini ve uygulamayı seçilen konuma bir kez kopyalar, Başlat menüsüne kısayol ekler. Açılış ekranı yüklenen dizin parçası sayısını gösterir. Python ve bağımlılıklar oluşturulan pakete dahildir. Arama ve belge okuma çevrimdışı çalışır.

Üstteki arama kutusu iki sekmeyi birlikte günceller. **Sonuç sınırı** 20, 50, 100 veya 200 kart seçer. Qt liste bileşeni görünür kartları çizer. Bir karta tıklayınca yerel makale açılır. Okuma penceresinden Vikipedi’deki kaynak revizyona da geçilebilir. Kart görselleri varsa güncel Vikipedi sayfasından yüklenir ve bağlantı gerektirir.

**Adım adım gözlemleme** sekmesi normalleştirme ve köklerden nihai sorguya geçişi gösterir. Dizin parçası seçilince gerçek küme işlemleri, giriş ve çıkış boyutları, DocID örnekleri ve varsa atlama noktaları görünür. Eşleşen tüm DocID’ler 100’lük sayfalarda okunabilir. BM25 bölümünde görünen bir belge seçilerek formüle giren değerler ve terim katkıları ayrı ayrı incelenebilir. Sonuç kartları adımların altında görünür.

Otomatik modda `güneş enerjisi` gibi girdiler işlenmiş terimlerin birleşimiyle aranır. `güneş AND enerji` gibi büyük harfli operatörler içeren girdiler Boole sorgusu olarak işlenir. **Türkçe yorumla** seçeneği cümleleri mevcut kurallarla Boole ifadesine dönüştürür.

Paketi yeniden oluşturmak için Windows x64 üzerinde Python, PyInstaller, Inno Setup 6 ve proje bağımlılıkları gerekir. `-Compiler` ile Inno Setup derleyicisinin konumu, `-Index` ile atlama işaretçili bir VB dizini seçilebilir. [Inno Setup](https://jrsoftware.org/inno-setup/downloads)

```powershell
python -m pip install -e '.[wiki,desktop]' PyInstaller==6.22.3 PySide6-Essentials==6.12.1 Pillow==12.3.0 lxml==6.2.1
./scripts/build-windows.ps1 -Python (Get-Command python).Source -Index .local/trwiki-2026-11-01/full-index
```

Hazır yerel dizinle kaynak koddan açmak için `python -m arama21.desktop` çalıştırın. Görselleri kapatmak için `--no-images` ekleyin.
