# Faz 6A · Uzun Türkçe sorgularda yerel model deneyi

## Deneyin amacı

Mevcut Python kurallarını, Qwen3.5-4B ve Gemma 4 E4B ile aynı Türkçe cümleler üzerinde karşılaştırıyoruz. Her cümle için üretilen Boole sorgusunu **709.174 makalelik yerel Vikipedi dizininde** çalıştırıyoruz. Başarı, yazılan operatörlerin görünüşü yerine döndürülen **belge kimliklerinin küme olarak eşitliği** ve uygulanamayan konu koşulunun doğru işaretlenmesi ile ölçülüyor. Bu ölçüm BM25 sıralamasının, gerçek kullanıcı memnuniyetinin veya tüm ilgili makalelerin kapsanmasının ölçümü değildir.

## Veri

- Kaynak · Türkçe Vikipedi, 1 Kasım 2026, 89 parça ve 709.174 ana makale.
- Test · 25 konu grubu, 4 mantıksal yapı ve yapı/konu başına 10 metin çerçevesi. Toplam **1.000 farklı girdi, 100 ayrı Boole hedefi**.
- Girdi uzunluğu · Boşlukla ayrılmış 21–37 sözcük, ortalama 29,3. Cümleler arama isteğine ek olarak hazırlık, bağlam ve kullanıcı yönergesi içeriyor.
- Geliştirme · Farklı 5 konu grubu. 80 girdi üretildi. Ayar denemelerinde aynı ilk 16 girdi kullanıldı.
- Mantıksal yapılar · Ortak koşullu alternatif, iki ayrı aday dalı, açık sözcük dışlaması ve konu dışlaması. Her yapı testte 250 kez yer alıyor.
- Referans · Her yapı için şablona elle belirlenen Boole ifade kuralı uygulanır. İfadeler dizinde çalıştırılır ve beklenen DocID kümeleri alınır. Testteki 1.000 referans kümesinin tamamı doludur.

Bu test sentetiktir. On farklı cümlede aynı hedef ifadenin bulunması, sözcük çevresi ve yönerge değişikliklerinin etkisini ölçer. Sonuçlar 1.000 bağımsız arama niyeti veya doğal kullanıcı oturumu olarak yorumlanamaz.

## Yerel kurulum

| Bileşen | Kullanılan sürüm ve ayar |
|---|---|
| Model sunucusu | llama.cpp b13032, Vulkan, `127.0.0.1` |
| Qwen | Qwen3.5-4B, Unsloth Q4_K_M, 2.740.937.888 bayt. Ağırlık özeti `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4`. |
| Gemma | Gemma 4 E4B IT, Unsloth Q4_K_M, 4.977.171.584 bayt. Ağırlık özeti `85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87`. |
| Makine | Intel i5-12450H, yaklaşık 24 GiB RAM, NVIDIA RTX 2050, 4 GiB fiziksel VRAM |
| Aynı uygulama koşulu | Sorgu başına 80 çıktı tokenı üst sınırı, üretim sıcaklığı 0, tohum 21, düşünme kapalı, dört eşzamanlı istek, konum başına 768 bağlam tokenı. |

Ağırlık dosyaları sabit Hugging Face sürümlerinden alındı ve SHA-256 özetiyle doğrulandı. Zaman aşımına uğrayan transferler, doğrulanan bayt aralıklarıyla sürdürüldü. Model kapısı yalnız yerel IP’de açıldı. Qwen ve Gemma’ya aynı test girdisi ve istem verilir. Model büyüklüğüne göre GPU’ya aktarılan katman sayısı farklı olabilir. Sıcak doğrulama gecikmeleri bu bilgisayarın donanım ve eşzamanlılık ayarlarına bağlıdır. [Qwen ağırlıkları](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) · [Gemma ağırlıkları](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF) · [llama.cpp b13032](https://github.com/ggml-org/llama.cpp/releases/tag/b13032)

## Türkçe ve token ayarları

Üretim görevinde yalnızca Boole ifadesi, sözcük dışlaması ve uygulanamayan konu koşulu istenir. Açıklama ve düşünme çıktısı kapatıldı. Çıktı JSON şemasıyla sınırlanıyor. Parantez, AND ve OR dizinin mevcut ayrıştırıcısından geçiyor. Modelin yazdığı açık sözcük dışlaması girdiyle eşleştiriliyor. Uygulanamayan tür ve konu koşulları kullanıcı girdisinde dayanak taşımalı. Her istekte sabit sistem istemi aynı olduğundan sunucu giriş önekini yeniden kullanabilir. Raporda sunucunun bildirdiği giriş, önbelleğe alınan giriş ve üretilen çıktı tokenları ayrı tutuluyor. Model yanıt süresi, adayların dizinde bulunma süresinden ayrı ölçülüyor.

Geliştirme kümesinin aynı 16 örneğindeki gözlemler

| Model ve istem | Tam eşleşme | Reddedilen | Toplam çıktı tokenı |
|---|---:|---:|---:|
| Qwen, kısa alan adlı JSON | 1/16 | 4 | 585 |
| Qwen, dört Türkçe örnekli iç içe plan | 4/16 | 3 | 419 |
| Qwen, kısa Boole ifadesi ve iki filtre alanı | 12/16 | 3 | 339 |
| Qwen, dışlamaları kuralla ayıran birleşik yol | 7/16 | 6 | 490 |
| Gemma, dışlamaları kuralla ayıran birleşik yol | 11/16 | 3 | 711 |

İstem seçimi bu 16 örnek üzerinden yapıldı. Qwen’de seçilen kısa Boole biçimi aynı koşullarda iki modelin 1.000 sorguluk karşılaştırmasında kullanıldı. Pilot ayarlarında eşzamanlılık ve token tavanı değişebildiği için pilot süreleri model hızını karşılaştırmak için kullanılmaz.

## 1.000 sorguluk sonuçlar

| Sürüm | Tam eşleşme | Reddedilen plan | Ortalama Jaccard | p50 yorumlama | p95 yorumlama | Ortalama çıktı tokenı |
|---|---:|---:|---:|---:|---:|---:|
| Python kuralları | 0/1.000 | 0 | 0,0016 | 0,258 ms | 0,383 ms | 0 |
| Qwen3.5-4B | 732/1.000 | 248 | 0,7330 | 2,828 sn | 3,620 sn | 20,95 |
| Gemma 4 E4B | 533/1.000 | 455 | 0,5372 | 5,283 sn | 11,053 sn | 39,27 |

Jaccard, bulunan ve beklenen aday kümelerinin kesişiminin birleşimine oranıdır. Reddedilen planlar ortalamada sıfır puan aldı. Tam eşleşme ayrıca uygulanamayan konu koşulunun doğru işaretlenmesini gerektiriyor. İki model 515 girdide birlikte tam eşleşti. 217 girdiyi yalnız Qwen, 18 girdiyi yalnız Gemma tam eşleştirdi. Python kuralları 713 girdide sıfır aday buldu. Uzun cümlelerde “çalışma”, “hazırlıyorum” ve benzeri bağlam sözcüklerini zorunlu arama terimine çevirmesi başlıca sorundu.

| Sorgu türü | Python | Qwen | Gemma |
|---|---:|---:|---:|
| Ortak koşul ve alternatif | 0/250 | 235/250 | 248/250 |
| İki ayrı aday dalı | 0/250 | 250/250 | 248/250 |
| Açık metin dışlaması | 0/250 | 247/250 | 34/250 |
| Konu dışlaması | 0/250 | 0/250 | 3/250 |

Hata kümesinin önemli kısmı dışlama kapsamından geldi. Qwen’in 247, Gemma’nın 246 konu dışlama planı reddedildi. Örneğin `kömür hariç` ifadesi bir makalenin konusunu anlatabilir. Metinde `kömür` sözcüğünü içeren her makaleyi çıkarmak daha dar bir koşul uygular. Model bunu metin dışlamasına çevirdiğinde uygulama sorguyu durdurdu. Gemma, açık metin dışlamasında çoğunlukla doğru `AND NOT` ifadesini doğrudan `q` alanına yazdı. İstenen şemada bu sözcük `x` alanında olmalıydı.

### Kayıtlı yanıtları ek model tokenı harcamadan yeniden değerlendirme

Açık sözcük dışlamasının üst düzey bir `AND NOT` öğesi olarak yazıldığı durumları kayıttan tekrar çalıştırdık. Ayrıştırıcı terimi yalnızca girdideki açık sözcük dışlamasıyla eşleştiğinde doğrulanan `x` alanına taşıdı. İç içe veya konu dışlaması niteliğindeki örnekler bu işlemle kabul edilmedi.

| Model | İlk tam eşleşme | Kayıtlı yanıtla tekrar | Yeniden değerlendirme için ek model tokenı |
|---|---:|---:|---:|
| Qwen3.5-4B | 732/1.000 | 732/1.000 | 0 |
| Gemma 4 E4B | 533/1.000 | 739/1.000 | 0 |

Gemma’da 206 plan bu düzeltmeyle beklenen belge kümesini verdi. Açık metin dışlamasında 34 yerine 240 tam eşleşme elde edildi. Bu ek inceleme, hatalar görüldükten sonra aynı test çıktısına uygulandı. Yeni sorgular üzerindeki genellemesini ölçmek için ayrı bir koşu gerekir. Bu düzeltme deney aracında kullanıldı. PowerShell’in model seçeneği hâlâ ilk protokolünü kullanıyor.

### Token ve donanım maliyeti

| Model | Bildirilen giriş tokenı | Önbellekten kullanılan giriş | Çıktı tokenı | Çıktı tavanına takılan |
|---|---:|---:|---:|---:|
| Qwen3.5-4B | 328.090 | 251.988 (%76,8) | 20.952 | 0 |
| Gemma 4 E4B | 322.940 | 253.952 (%78,6) | 39.272 | 0 |

Her iki modelde bağlam kısa tutuldu ve GPU kullanıldı. Qwen için `-GpuLayers 99`, VRAM’e bütünüyle sığmayan Gemma için `-GpuLayers 39` kullanıldı. Gemma çalışması 863 kayıt sonrasında kesilince kalan 137 girdi aynı ayarlarla tamamlandı. Saklanan 863 girdi tekrar modele gönderilmedi. Gecikmeler dört eşzamanlı istek altında ölçüldü ve Gemma için iki oturumun kayıtları birleştirildi. Qwen bu koşuda daha az çıktı tokenı kullandı ve yanıtı daha hızlı verdi. Konu dışlaması her iki modelde de öncelikli açık sorundur.

## Yeniden çalıştırma ve ham sonuçlar

Önce mevcut Python ortamında dizin ve bağımlılıkları hazırlayın. Komutlar proje kökünde çalıştırılır.

~~~powershell
python -X utf8 -m unittest discover -s tests -q
python -X utf8 -m arama21.intent_long_cases .local/faz-6a/long
python -X utf8 -m arama21.intent_long_benchmark .local/trwiki-2026-11-01/full-index .local/faz-6a/long/test.json .local/faz-6a/long/rules-test.jsonl
~~~

Model koşularını `scripts/test-faz-6a-model.ps1` başlatır. Betik verilen GGUF dosyasını yerel sunucuyla yükler, aynı test dosyasını çalıştırır ve iş bittiğinde başlattığı süreci kapatır. Kullanılan parametreler `-Prompt boolean -MaxTokens 80 -Device Vulkan1 -Workers 4`. Ham kayıtlar `.local/faz-6a/long/` altında `rules-test.jsonl`, `qwen-test.jsonl` ve `gemma-test.jsonl` dosyalarına satır satır yazıldı. Koşu kesilirse aynı dosya ve ayarlarla tamamlanmış satırlardan devam edilir. Ham karşılaştırma `comparison.json`, doğrulanan üst düzey dışlamaların tekrar değerlendirmesi `comparison-replay.json` dosyasında.

71 otomatik test başarılı. Yeni testler veri kümesinin boyutunu ve geliştirme ayrımını, aday kümesi metriklerini, yarım kayıtla devam etmeyi, model planının Boole gruplarını korumasını, açık sözcük dışlaması düzeltmesini ve aynı sorgu kimlikleri üzerinde eşleştirilmiş karşılaştırmayı kapsıyor.

## Qwen4 Vercel AI Gateway karşılaştırması

`alibaba/qwen4-35b-a3b` için aynı 1.000 Türkçe sorgu, aynı 709.174 belgeli dizin ve 80 çıktı tokenı sınırı kullanılır. Gateway'e `reasoning.effort=none` gönderilir. İlk geliştirme sorgusunda `boolean` istemiyle model ek açıklama üretti ve yanıt 80 token sınırında kesildi. `boolean-json` sürümü istemin sonuna yalnızca `q`, `x` ve `u` alanlarıyla tek satır JSON isteyen bir biçim talimatı ekler. Dört ayrı sorgu ailesinden birer geliştirme örneğinde bu sürüm 20–26 çıktı tokenı kullandı. Üç örnek doğrulandı, konu dışlama örneği reddedildi. Tam koşu, önceki koşularla aynı Python doğrulamasını, aday kümesi ölçümünü ve dört eşzamanlı isteği kullanır. Bulut ölçümüne ağ süresi de girer.

Ücretsiz kotası bulunan yetkili projenin anahtarını `AI_GATEWAY_API_KEY` ortam değişkeni olarak tanımlayın. Geliştirme kümesinden tek sorguluk ilk deneme, gerçek uç noktanın JSON şemasıyla kullanılabildiğini sınar. Ücretsiz kotayı kontrol ettikten sonra 1.000 sorguluk koşuyu ayrı bir günlükle başlatın. Komutlar proje kökünde, yerel dizini açabildiğiniz mevcut Python ortamında çalıştırılır.

~~~powershell
python -X utf8 -m arama21.intent_long_benchmark .local/trwiki-2026-11-01/full-index .local/faz-6a/long/development.json .local/faz-6a/long/qwen4-gateway-pilot.jsonl --gateway-qwen4 --prompt boolean --max-tokens 80 --limit 1
python -X utf8 -m arama21.intent_long_benchmark .local/trwiki-2026-11-01/full-index .local/faz-6a/long/test.json .local/faz-6a/long/qwen4-gateway-test.jsonl --gateway-qwen4 --prompt boolean-json --max-tokens 80 --workers 4
python -X utf8 -m arama21.intent_compare .local/faz-6a/long/test.json .local/faz-6a/long/comparison-qwen4.json .local/faz-6a/long/rules-test.jsonl .local/faz-6a/long/qwen-test.jsonl .local/faz-6a/long/gemma-test.jsonl .local/faz-6a/long/qwen4-gateway-test.jsonl
~~~

7 Aralık 2026 erişim kontrolünde hesap `customer_verification_required` durumu ve sıfır bakiye döndürdü. 8 Aralık 2026'da Vercel panelinde ücretsiz 5 ABD doları kredi ve otomatik yüklemenin kapalı olduğu doğrulandı. REST API de 5 ABD doları bakiye ve Qwen4 erişimi döndürdü. İlk tam koşu 5 kayıt sonrasında HTTP 429 yanıtıyla durdu. Yeniden başlatılan koşu kayıtlı sorguları atladı. Yalnızca HTTP 429 alan istekler, varsa `Retry-After` süresine uyarak tekrar denendi. Kota beklemeleri `gateway_wait_ms` alanında kaydedilir ve dönüşüm gecikmesine eklenmez. Proje genelinde 74 otomatik test başarılı.

### İlk 85 sorgu

| Model | Tam eşleşme | Ortanca dönüşüm | Çıktı tokenı |
|---|---:|---:|---:|
| Qwen4-35B-A3B | 64/85 (%75,3) | 1,36 sn | 2.064 |
| Qwen3.5-4B | 63/85 (%74,1) | 2,81 sn | 1.796 |
| Gemma 4 E4B | 54/85 (%63,5) | 5,14 sn | 3.367 |

Üç koşu aynı sorgu kimlikleriyle eşleştirildi. Qwen4, konu dışlama ailesinde 11/19 tam eşleşme verdi. Reddedilen 21 yanıtın 16'sında JSON alanları ve 5'inde sözcük dışlaması doğrulamadan geçmedi. Bu 85 yanıtın hiçbiri çıktı tavanında kesilmedi. Qwen4 gecikmesi ağ süresini içerir. Kota için bekleme süreleri ayrı kaydedildi. `.local/faz-6a/long/comparison-qwen4-partial.json` bu 85 sorguluk ara örneklemin ayrıntılarını içerir.

Çalışma 635 sorgu tamamlandığında durduruldu. Aynı sorgu kimliklerinde standart yerel Qwen 473/635, Qwen4 Gateway 466/635 tam eşleşme verdi. Bu 635 girdideki konu dışlamalarının 61/150’si Qwen4 ile, 0/150’si yerel Qwen ile tam eşleşti. Kayıtlı Qwen4 yanıtlarından fazladan JSON alanları ayıklandığında 520/635 elde edildi. Bu son ölçüm yeni bir model koşusu olmadan, aynı veride yapılan tanı analizidir. [Birleşik teknik rapor](TEKNIK-RAPOR.md#qwen4-bulut-ve-türkçe-sft-deneyleri)

## Türkçe SFT · Python desteği karşılaştırması

Yayıncının [Türkçe SFT GGUF](https://huggingface.co/yusufbaykaloglu/qwen3.5-4b-turkish-sft-gguf/tree/3e5ecee1a658ba27d58f45948d3f73ca32b49fc0) ağırlığı `.local/faz-6a/Qwen3.5-4B-Turkish-SFT-Q4_K_M.gguf` olarak kuruldu. Q4_K_M dosyası 2.708.805.120 bayt. Doğrulanan SHA-256 özeti `0c38bf93c473ef997a6421c228b9fd6fd38edcea060eed2417a89e2cce9ead29`.

1.000 sorguluk testten 100 farklı Boole hedefinin her biri için dosya sırasındaki ilk girdi alındı. Buna [sekiz doğal sorgu](examples/faz-6a-turkish-sft-dogal.json) eklendi. Her girdi bir kez aynı modele gönderildi. Model tam cümleyi, aynı `boolean` istemini ve 80 çıktı tokenı sınırını kullandı. Her ham yanıt iki ayrı değerlendirmeden geçti. Temel alan, sözdizimi ve sorgu doğrulaması her iki modda ortak. Python desteği reddedilmiş bir planın, girdide açık dayanağı bulunan dışlamasını düzeltebilir. Olumlu terimler ve `AND`/`OR` yapısı modelden gelir.

| Ölçüm | Python desteksiz SFT | Python destekli SFT |
|---|---:|---:|
| Tam aday eşleşmesi | 50/108 | 69/108 |
| Reddedilen plan | 38 | 17 |
| Ortalama Jaccard | 0,507 | 0,692 |
| Ortak koşul ve alternatif | 7/25 | 7/25 |
| İki ayrı aday dalı | 22/25 | 22/25 |
| Açık metin dışlaması | 19/25 | 19/25 |
| Konu dışlamasını doğru işaretleyen tam aday eşleşmesi | 0/25 | 19/25 |
| Doğal sorgular | 2/8 | 2/8 |

Python 21 yanıtta konu dışlamasını girdiden doğrulayıp ilgili alana taşıdı. Bunların 19'u beklenen adayları verdi. İkisinde olumlu sorgu farklı kaldı. Önceden tam eşleşen 50 sonuç korundu. İki mod toplam 108 model çağrısını paylaştı. `u` alanındaki konu koşulu hâlâ uygulanamayan koşuldur ve kesin belge filtresi olarak kullanılmaz.

SFT, bazı başarılı Boole planlarına `makale` veya `araştırma` gibi bağlam sözcüklerini ekledi. Doğal enerji örneğinde `enerji` koşulunu düşürdü. Ayrı konsol denemesinde `rüzgâr` girdisini `rüzgar` olarak yazdığı için dört belgeli örnekte bir adayı kaçırdı. Önceki temel Qwen koşusunda, aynı seçili 100 sentetik sorgunun 72'si tam eşleşmişti. Yeni SFT koşusunda bu sayı Python desteksiz 48, destekli 67 oldu. Önceki koşu tarihsel karşılaştırmadır ve aynı anlık model koşusunun parçası değildir. Mevcut model varsayılan kaldı. Türkçe SFT iki moduyla seçilebilir.

Kayıtlar `.local/faz-6a/turkish-sft-comparison/` altında. `cases.json` test girdilerini, `paired.jsonl` ham model yanıtını ve iki değerlendirmeyi, `paired.summary.json` toplu sonuçları içerir. Koşuyu tekrarlamak için model deney betiğinde `-Prompt boolean -ComparePythonAssist` kullan.
