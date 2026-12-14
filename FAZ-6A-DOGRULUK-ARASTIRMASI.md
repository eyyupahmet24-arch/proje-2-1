# Faz 6A · Türkçe Boole dönüşümünde doğruluğu artırma

7 Aralık 2026

## 1. Mevcut ölçüm ve hatanın kaynağı

Qwen3.5-4B, 709.174 makalelik yerel dizinde **732/1.000 tam aday eşleşmesi** verdi. Yorumlama p50 **2,83 saniye**, p95 **3,62 saniye**. Ölçüm dört eşzamanlı istek altında yapıldı. Süre, model yanıtı ve uygulama doğrulamasını kapsıyor. Adayları dizinde arama ayrı ölçüldü. Testte 100 Boole hedefinin onar farklı uzun cümleyle yazımı bulunuyor. [Yerel deney raporu](FAZ-6A-MODEL-DENEYI.md)

| Sorgu türü | Tam eşleşme | Başarısız | Reddedilen plan |
|---|---:|---:|---:|
| Ortak koşul ve alternatif | 235/250 | 15 | 1 |
| İki ayrı aday dalı | 250/250 | 0 | 0 |
| Açık metin dışlaması | 247/250 | 3 | 0 |
| Konu dışlaması | 0/250 | 250 | 247 |
| Toplam | 732/1.000 | 268 | 248 |

Konu dışlaması dışındaki gruplarda **732/750 (%97,6)** tam eşleşme var. Toplam 268 başarısızlığın 250’si konu dışlamasından geliyor. Örneğin “Pers hariç Roma ve imparatorluk üzerine kaynaklar” girdisinde model `Roma AND imparatorluk` kısmını doğru kurabiliyor. `Pers` sözcüğünü metinsel dışlama alanına yazarak, Pers İmparatorluğu’ndan söz eden alakalı Roma makalelerini de eleyecek bir plan öneriyor. Doğrulayıcı bu yüzden planı reddediyor.

Modelin 1.000 yanıtı da normal sonlandı. Çıktı tavanı 80 token olmasına rağmen hiçbir yanıt bu tavanda kesilmedi. Bu veri, yalnızca çıktı tavanını yükseltmenin gözlenen hataları gidereceğine dair kanıt vermiyor. Düşünme modunu açmak ayrı bir deney. Ham karşılaştırmanın yerel dosyası `.local/faz-6a/long/comparison.json`.

### Ek model çağrısı kullanmadan hata analizi

Kayıtlı Qwen yanıtlarında açıkça yazılan tek bir konu dışlamasının aynı sözcükle yanlış alana konduğu örnekler seçildi. Python, bu koşulu **uygulanamayan konu koşulu** olarak ayırdı ve modelin olumlu ifadesini değiştirmeden diskte yeniden çalıştırdı. Modelden yeni token istenmedi.

- 214 yanıt bu dar düzeltme için uygundu.
- 169 yanıt beklenen aday kümesiyle tam eşleşti. 44 yanıt çalıştı ama farklı adaylar buldu. 1 yanıt hâlâ geçersizdi.
- Böylece eski testte toplam eşleşme **732’den 901’e** çıktı. **%90,1**, hatalar gözlendikten sonra aynı veride yapılan tanı sonucudur. Yeni örnekler üzerindeki kaliteyi ölçmez. Konu koşulu bu yeniden değerlendirmede filtre olarak uygulanmadı.
- Örneğin `arı ve böcek` için üretilen `arı OR böcek` ifadesini yanlış dışlamayı kaldırmak düzeltmiyor. Bu tür hatalar, AND/OR kapsamını yeniden yorumlamayı gerektiriyor.

Tanı ölçümünün yerel özeti `.local/faz-6a/long/subject-exclusion-diagnostic.json`.

## 2. Daha büyük model seçenekleri ve yerel donanım

Bu makinede yaklaşık **24 GiB sistem belleği**, **4 GiB VRAM** ve kontrol sırasında yaklaşık **16,2 GB boş disk** vardı. Model ağırlıklarına ek olarak dizin sözlükleri, model bağlamı, sunucu ve işletim sistemi de bellek kullanır. Aşağıdaki ondalık GB değerleri, 7 Aralık 2026’da GGUF depolarında dosyalar için bildirilen bayt sayılarından hesaplandı.

| Model | Niceleme ve boyut | Deneydeki yeri |
|---|---|---|
| Qwen3.5-4B | Q4_K_M, 2,74 GB | Ölçülmüş yerel taban. Yeni yorumlayıcı sözleşmesiyle önce bu modeli yeniden sınamak, mimari değişikliğin katkısını gösterir. |
| **Qwen3.5-9B** | Q4_K_M, 5,68 GB | İlk yerel yükseltme adayı. Model katmanlarını CPU ve GPU arasında paylaştırmak gerekir. Kısa bağlam ve tek eşzamanlı istekle RAM, VRAM ve gecikme ölçülür. [Model kartı](https://huggingface.co/Qwen/Qwen3.5-9B) · [GGUF dosyaları](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/tree/main) |
| **Qwen3.8-27B** | UD-Q4_K_M, 16,56 GB | Daha büyük bir açık ağırlıklı karşılaştırma adayı. Bu nicelemenin ağırlıkları mevcut boş diski aşıyor. Aynı yerel çalışma koşulunu değerlendirmek için daha fazla disk ve bellek alanı veya ayrı bir yerel makine gerekir. [Model kartı](https://huggingface.co/Qwen/Qwen3.8-27B) · [GGUF dosyaları](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/tree/main) |
| **Qwen4-35B-A3B** | İncelenen UD-Q4_K_M, 35,18 GB toplam | Daha yeni açık ağırlıklı karşılaştırma adayı. MoE mimarisindeki etkin parametre sayısı ile ağırlık dosyasının toplam boyutu farklı ölçülerdir. İncelenen derleme ayrı bir makine gerektiriyor. [Resmî depo](https://github.com/QwenLM/qwen4) · [Model kartı](https://huggingface.co/Qwen/Qwen4-35B-A3B) · [GGUF dosyaları](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/main) |

Qwen3.5-9B, aynı model ailesi içinde kapasitenin etkisini ölçmek için uygun ilk karşılaştırma. Qwen3.8-27B ve Qwen4-35B-A3B karşılaştırmasına model ailesi ve sürümü de değişken olarak girer. Genel model kartı puanları Türkçe Boole dönüşümünün yerel performansını vermez. 9B veya daha büyük bir model bu araştırmada çalıştırılmadı. CPU/GPU paylaşımına dayanan uygulanabilirlik değerlendirmesi llama.cpp desteği ve ölçülen donanım üzerinden yapılan bir tahmindir. [llama.cpp](https://github.com/ggml-org/llama.cpp)

## 3. Başarıyı artırmak için uygulama sırası

### 3.1. Sözcük dışlaması ve konu koşulunu ayrı doğrula

1. Cümleden koşulun dayanağını ve kapsamını çıkar. “Metninde kömür geçmeyen enerji belgeleri” açık sözcük dışlamasıdır. “Kömür hariç enerji kaynakları” ise dışlamayı belgenin konusuna bağlıyor.
2. Uygulamaya, metinsel dışlamayı yalnız açık bir sözcük koşulu varsa ekleme yetkisi ver. Başlık ve metin aynı dizin alanında tutulduğu için arayüz bu kapsamı doğru göstermeli.
3. Modelin görevi olumlu ifadeyi ve dalların ilişkisini çıkarmak olsun. Belirsiz koşulu açıklamasıyla kaydet. Konu koşulu desteklenen bir metaveri alanına bağlıysa kesin eşleşme, dışlama ve veri yok durumlarını ayrı değerlendir.
4. Girdide işaretlenmiş bir koşul çıktıdan kaybolduğunda veya model yeni bir kesin filtre eklediğinde doğrulama sonucu görünür olsun. Belirsiz kapsam örneklerinde uygun adayları göstermek ile koşulu gerçekten uygulamak farklı sonuç türleri olarak ölçülür.

“Türkiye’deki memeli olmayan su canlıları” örneğinde arama dizini metinsel adaylar bulabilir. Kesin koşul için aday makalenin hangi türü anlattığı, taksonomide memeli grubuna bağlı olup olmadığı ve Türkiye’de görüldüğüne ilişkin veri gerekir. Bu verinin olmadığı durum ayrıca gösterilmeli. [Wikidata taksonomi rehberi](https://www.wikidata.org/wiki/Wikidata:WikiProject_Taxonomy/Tutorial) · [NevIR](https://aclanthology.org/2024.eacl-long.139/)

### 3.2. Modele daha iyi Türkçe örnekler ve kısıtlı çıktı ver

Az sayıda karşıt örnekle aynı kelimenin farklı koşulları nasıl belirttiğini göster. Her örnek tek kavramı değiştirsin.

| Girdi | Beklenen fark |
|---|---|
| “Metninde Python sözcüğü geçmeyen programlama makaleleri” | Sözcük düzeyinde dışlama |
| “Python dışındaki programlama dilleri” | Konu düzeyinde dışlama |
| “Sadece Python değil, Java da” | İki konuyu dahil etme |
| “Mars veya Venüs hakkında, yüzey özelliklerini açıklayan yazılar” | Ortak koşul her iki alternatife uygulanır |
| “(Mars ve Phobos) veya (Venüs ve atmosfer) üzerine belgeler” | Birbirinden ayrı iki terim grubu |

Kısa JSON alanı içinde Boole sözdizimini gramerle sınırla veya açık mantık ağacı üret. Eski pilotta iç içe JSON Qwen’de AND ve OR karışıklığına daha fazla yol açtı. O nedenle kısa sorgu metni ve doğrulanmış ayrıştırıcı, ilk karşılaştırmada korunabilir. JSON Schema alanları sınırlar. Boole grameri parantez ve operatör biçimini sınırlar. Doğru terim ve kapsam hâlâ test edilmelidir. [llama.cpp gramerleri](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md) · [Grammar-Constrained Decoding](https://aclanthology.org/2023.emnlp-main.674/) · [JSONSchemaBench](https://arxiv.org/abs/2501.10868)

### 3.3. Düşünme ve ikinci geçişi zor örneklerde dene

Aynı 4B ve 9B modellerinin düşünme kapalı ve açık sürümlerini karşılaştır. Gerekirse tek bir doğrulama çağrısında modele özgün cümleyi, üretilen planı ve belirli doğrulama sorununu ver. Örneğin “bu dışlama kelimenin metinde geçmesini mi, belgenin konusunu mu dışlıyor?” sorusuna odaklan. İkinci geçişin düzeltip bozduğu vakalar ve ek maliyeti kaydedilsin. Yeni model çalıştırma süresi kullanıcı için esnek olduğundan karar ölçütü önce doğruluk, sonra süre ve bellek olabilir.

Birden çok aday plan üretilirse seçim yalnız bulunan belge sayısına dayanmasın. Daha geniş bir `OR` sorgusu daha çok belge döndürebilir ve kullanıcının istediği koşulu kaybedebilir. Kabul edilen adayların yapısı ve koşul dayanağı karşılaştırılmalı.

### 3.4. İnce ayarı veri kalitesi yeterliyse karşılaştır

Kural, istem ve model büyüklüğü değişikliklerinden sonra aynı tür hatalar sürerse LoRA/QLoRA düşünülebilir. Eğitim girdileri özgün Türkçe cümle, kabul edilebilir mantık ifadesi veya ağaç, açık sözcük dışlaması ve uygulanamayan konu koşulu etiketlerini içermeli. Aynı niyetin farklı yazımları farklı bölümlere dağılmamalı. Yayımlanan AutoBool sistematik taramada erişim metrikleriyle eğitim yapıyor. Ürün aramasındaki olumsuzluk çalışması ise göreve özel sorgu yeniden yazmayı deniyor. İki çalışma da Türkçe Vikipedi için doğrudan bir başarı tahmini sağlamıyor. [QLoRA](https://arxiv.org/abs/2305.14314) · [AutoBool](https://aclanthology.org/2026.eacl-long.68/) · [Learning to Rewrite Negation Queries in Product Search](https://aclanthology.org/2025.coling-industry.49/)

## 4. Yeni doğrulama planı

| Deney | Neyi ölçer? |
|---|---|
| A · 4B, eski yorumlama | Geçmiş sonuçla karşılaştırma temeli |
| B · 4B, yeni kapsam ve doğrulama | Uygulama değişikliğinin katkısı |
| C · 9B, B ile aynı ayarlar | Model büyüklüğünün katkısı |
| D · 9B, düşünme veya ikinci geçiş | Daha uzun yorumlamanın ek katkısı |
| E · Daha büyük model, C ile aynı çıktı sözleşmesi | Büyük modelin üst karşılaştırması, ayrı donanım varsa |

Geliştirme ve test, niyet ve şablon ailesi seviyesinde ayrılır. Geliştirme örnekleri ayar seçimini sağlar. Kilitli yeni testte elle yazılmış doğal cümleler, iç içe koşullar, farklı Türkçe ekler, eksik noktalama, “hariç/olmayan” karşıt örnekleri ve yorumlanamayan girdiler yer alır. Her yöntem aynı dizin sürümü, aynı sorgu kümesi ve aynı ölçüm tanımlarını kullanır. Hız, tek kullanıcı gecikmesi ve dört eşzamanlı sorgu altında ayrı ölçülebilir.

1. **Mantığa uygunluk.** Küçük tanık belgelerden oluşan testlerde Boole ifadesinin davranışını doğrula. Aynı gerçek dizindeki iki farklı ifade bazen tesadüfen aynı belgeleri döndürebilir. [Semantic Evaluation with Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/)
2. **Gerçek dizin sonucu.** Tam DocID eşitliği, Jaccard ve beklenen aday kaybını raporla. Beklenen aday kümesi ile insan alakalılık etiketi farklı değerlendirmelerdir.
3. **Koşulları koruma.** Yanlış dışlama, eksik zorunlu koşul, doğrulanamadığı için gösterilen koşul ve sonuç üretmeme oranlarını ayrı yaz. Çıktı üretilen sorgulardaki doğruluk ile bütün girdilerdeki doğruluğu birlikte ver.
4. **Çalıştırma maliyeti.** Giriş, önbellekten gelen giriş, çıktı ve düşünme tokenlarını ayrı kaydet. p50/p95, tepe RAM ve VRAM ölç. Birden çok yazım aynı niyete ait olduğundan oran aralıklarını hesaplarken niyet düzeyinde kümelenmeyi koru.

İlk uygulanacak sıra **4B kapsam düzeltmesi → aynı doğrulayıcıyla 9B → düşünme veya ikinci geçiş**. 27B ve Qwen4, yeni doğal testte kalan hataların model kapasitesine bağlandığını gördüğümüzde anlamlı bir üst karşılaştırma sağlar. Konu koşullarının gerçek uygulanması, her model için desteklenen belge verisine bağlıdır.
