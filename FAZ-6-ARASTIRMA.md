# Proje 2.1 · Faz 6 araştırması

6 Aralık 2026 · Türkçe sorgu yorumlama, aday belge bulma ve BM25 sıralaması

## 1. Teknik karar

İlk adımda **Türkçe kurallarla çalışan bir sorgu yorumlayıcısı** ve aynı tür sorguyu üreten **iki yerel dil modeli** karşılaştırılır. İlk model adayları Qwen3.5-4B ve Gemma 4 E4B. Model olmadan çalışan sürüm hem karşılaştırma temeli hem de model kullanılamadığında çalıştırılabilecek yol olur. Zemberek, kurallı yorumlayıcıya sözcük biçimleri hakkında bilgi sağlamak için ayrı bir deney kolu olarak eklenebilir. İkinci adımda mevcut ters dizin üzerinde BM25 uygulanır.

Faz 6A Türkçe cümleden sorgu çıkarma ve aday bulmayı kapsıyor. Faz 6B adayların BM25 ile sıralanmasını, serbest metindeki terim birleşimi tabanını ve Cranfield değerlendirmesini kapsıyor. Faz 5’in açık ölçümleri kendi planında duruyor. [Güncel faz planı](FAZ-PLANI.md) · [Faz 3 deney raporu](FAZ-3-DENEY-RAPORU.md)

| Bileşen | Karar | Ölçülecek çıktı |
|---|---|---|
| Açık Boole | Mevcut sorgu ayrıştırıcısını kullan | Tam aday sayısı ve belge kimlikleri |
| Serbest metin | Mevcut çözümleyiciyle terim çıkar, en az bir terim bulunan belgeleri al, BM25 uygula | Sorgu başına aday sayısı, Recall@100, nDCG@10 |
| Türkçe sorgu yorumlama | Kural tabanı ve yapılandırılmış model çıktısını aynı sözleşmeye bağla | Olumsuzluk kapsamı, varlık ve koşul doğruluğu, gecikme |
| Sıralama | Sıkıştırılmış TF/DocID akışlarıyla BM25 uygula, ilk K sonucu getir | Puan açıklaması, MAP, nDCG@10, p95 |
| Metaveri | Taksonomi ve benzeri alanları kapsamı belirli bir pilotta dene | Metaveri kapsamı, belirsiz kayıt sayısı, kısıt ihlali |
| Yeniden sıralama | İsteğe bağlı olarak ilk 20 veya 50 adayda cross-encoder dene | Aynı adaylarla kalite ve ek süre farkı |

## 2. Mevcut dizin üzerinde yeniden çalıştırılan deney

Koleksiyon 1 Kasım 2026 Türkçe Vikipedi dökümünden alınan 709.174 makaleyi içeriyor. Aşağıdaki sayılar mevcut PowerShell sorgu yoluyla, yerel dizin açılarak yeniden elde edildi. Bir satırda kaç aday çıktığı ölçüldü. Alakalılık etiketleri bu küçük deneyin parçası değildi.

| Girdi | Aday belge |
|---|---:|
| Düz metin olarak `türkiyedeki memeli olmayan su canlıları` | 0 |
| `Türkiye AND (balık OR amfibi)` | 1.212 |
| `Türkiye AND (balık OR amfibi) AND NOT memeli` | 1.156 |
| `Türkiye AND (balık OR amfibi OR kabuklu OR yumuşakça)` | 1.296 |
| `güneş AND enerji` | 1.367 |
| `güneş AND (enerji OR enerjisi)` | 1.494 |

Yazımın etkisi ölçülebiliyor. Dizinin bugünkü çözümleyicisi `Türkiye` ve `Türkiye’deki` sözcüklerinden `türki`, kesmesiz `Türkiyedeki` biçiminden `türkiye` üretti. `enerji` ile `enerjisi` de iki farklı terime dönüştü. Düz girişte `olmayan` sözcüğünün kökü pozitif bir terim gibi arandı. Bu yüzden sorgu yorumlama, `veya` gibi sözcükler durak sözcüğü olarak ayıklanmadan ve ekler köklenmeden önce çalışmalı. Önerilen ilk değişiklik, orijinal metindeki sözcükleri ve karakter konumlarını koruyup sorgu terimlerine dizin çözümleyicisini daha sonra uygulamak. [Mevcut metin çözümleyicisi](arama21/text.py) · [PowerShell’in arama yolu](arama21/wiki_console.py) · [Snowball Türkçe algoritması](https://snowballstem.org/algorithms/turkish/stemmer.html)

`AND NOT memeli` eklendiğinde elenen **56 belge**, yalnızca ilgili terimi taşıdığı için elendi. Bu sayıyı “56 memeli türü elendi” diye yorumlayamayız. Benzer biçimde eski 10 senaryoluk pilotta elle yazılan geniş sorgular 17 yerine 24 hedef makaleyi buldu, aday hacmi 1.011’den 11.351’e çıktı. Bu sonuçları otomatik genişletme için karşılaştırma temeli olarak kullanabiliriz. [Aday deneyinin kayıtları](FAZ-3-DENEY-RAPORU.md#5-gerçekçi-türkçe-sorgu-niyetleri-ve-aday-kalitesi)

## 3. Metinden sorgu çıkarma

### 3.1 Sorgunun anlamını kaydet, yürütülebilen kısmı derle

Uygulama üç farklı giriş biçimi sunabilir. Kullanıcı `AND`, `OR`, `NOT` ile açık ifade yazarsa mevcut çözümleyici onu doğrudan yürütür. Düz metin modu Faz 6’nın terim birleşimi ve BM25 tabanını çalıştırır. Yorumlama modu doğal Türkçe cümleden terim gruplarını, açık metin dışlamalarını ve belge özelliklerine yönelik koşulları çıkarır. Oturum, hangi modu kullandığını ve yürütülen ifadeyi gösterir.

| Kullanıcı girdisi | Beklenen yorum |
|---|---|
| “Güneş veya rüzgâr enerjisi” | Güneş ve rüzgâr alternatifleri. “Enerji” her iki seçenekle ilişkili. |
| “Mars’ın Phobos ve Deimos uydularını karşılaştır” | İki varlık birlikte yanıtlanacak. Her ikisinin de aynı makalede geçmesi şartı, iki ayrı kaynak bulma niyetini daraltabilir. Varlıklar ayrı aday yolları olarak denenebilir. |
| “Metninde memeli sözcüğü geçmeyen makaleler” | Gerçek bir sözcük dışlaması. Metin alanı üzerinde `NOT` uygulanabilir. |
| “Türkiye’deki memeli olmayan su canlıları” | Türkiye, sucul yaşam ve tür sınıfı koşulları. Memeli sınıfı dışlanacak. |
| “Sadece rüzgâr değil, güneş enerjisi de” | İki konu da dahil. `değil` kelimesinin bulunduğu her ifadeyi `NOT` saymak burada hata üretir. |
| “Python dışında programlama dilleri” | “Python” varlığı veya konu etiketi dışlanıyor. Python’dan karşılaştırma amacıyla söz edilmesi tek başına makalenin konusu hakkında karar vermeye yetmez. |

Örnek yapılandırılmış çıktı aşağıdaki gibi olabilir. Terim grupları aday üretir. `entity_constraints` içindeki koşullar ancak desteklenen alanlardan ya da ayrı bir doğrulama katmanından değerlendirilebilir. Üretilen genişletmeler aday eklemekle sınırlı tutulabilir. Yalnızca kullanıcıya dayanan açık koşullar zorunlu filtreye dönüşür.

~~~json
{
  "intent": "entity_search",
  "concept_groups": [
    {"surface": "türkiyedeki", "alternatives": ["Türkiye"]},
    {"surface": "su canlıları", "alternatives": ["sucul", "balık", "amfibi", "kabuklu", "yumuşakça"]}
  ],
  "text_exclusions": [],
  "entity_constraints": [
    {"field": "taxon_group", "operator": "exclude", "value": "Mammalia", "evidence": "memeli olmayan"}
  ]
}
~~~

Bu örnekte `Türkiye AND (...)` metinsel aday toplamak için kullanılabilir. Türkiye’nin belgede geçmesi bir dağılım kaydıyla aynı anlamı taşımaz. Benzer biçimde listedeki sözcükler sucul canlıları eksiksiz kapsamaz. Gerçek kapsamı ölçmek için Türkiye ile ilişkisi yalnızca tür dağılımı verisinde görülen örnekler ve `memeli` sözcüğünü kullanan balık makaleleri de testlere alınmalı.

### 3.2 Kural ve dil işleme seçenekleri

| Teknoloji | Projede görevi | Sınırlama ve entegrasyon |
|---|---|---|
| Mevcut Regex ve Snowball | Tekrar üretilebilir hızlı taban. Sorgu terimleriyle mevcut dizin aynı biçimde işlenir. | Bu koleksiyonda sözcük biçimlerinin bazen ayrıştığını ölçtük. [Snowball](https://snowballstem.org/algorithms/turkish/stemmer.html) |
| Zemberek NLP | Lemma adayları, ekler, sözcük üretimi ve bağlamda biçimbilim çözümleme. Kesme işareti, sözcük biçimi ve yazım hatası deneyi. | Java bileşeni. Uygun sürüm seçilerek JPype ya da yerel servisle ölçülür. Sözlükte bulunan Snowball terimlerine güvenli eşleme gerekir. [GitHub](https://github.com/ahmetaa/zemberek-nlp) · [Morfoloji](https://github.com/ahmetaa/zemberek-nlp/tree/master/morphology) |
| Zeyrek | Küçük bir Python prototipinde olası lemma ve ek biçimlerini gözlemek. | Zemberek’in kısmi Python uyarlaması. Bağlama duyarlı seçim ve bilinmeyen sözcük desteği ayrıca sınanmalı. [GitHub](https://github.com/obulat/zeyrek) |
| Stanza ve UD Türkçe BOUN | Olumsuzluğun hangi sözcüğe veya yan cümleye bağlı olduğunu bağımlılık ağacından incelemek. | Model yükü ve kısa, noktalamasız sorgulardaki hata oranı ölçülmeli. Başlangıçta karşılaştırma aracı. [Stanza](https://github.com/stanfordnlp/stanza) · [Türkçe BOUN](https://github.com/UniversalDependencies/UD_Turkish-BOUN) |
| BERTurk | Etiketli veri yeterli olursa varlık, operatör ve olumsuzluk kapsamı etiketleyicisi eğitmek. | Temel model bir encoder. Bu görev için etiketleme başlığı ve eğitim verisi gerekir. [Model kartı](https://huggingface.co/dbmdz/bert-base-turkish-cased) |

Faz 6 başında kural tabanı, açık bağlantıları kapsamı belirli şablonlarla ele alabilir. Çözülemeyen olumsuzluğu doğrulanmış bir filtreye dönüştürmek yerine sorgu planında belirsiz olarak işaretler. Türkçe bilgi erişimi literatüründe gövdeleme ve sözcük biçimlerinin etkisi ayrı deney konuları olarak ele alınmıştır. Bizim dizinimiz için hangi çözümün kazandırdığını kendi sabit sorgu setimiz belirleyecek. [Can ve arkadaşları, Information retrieval on Turkish texts](https://onlinelibrary.wiley.com/doi/abs/10.1002/asi.20750) · [Weller ve arkadaşları, NevIR](https://aclanthology.org/2024.eacl-long.139/)

### 3.3 Yerel ve hizmet tabanlı dil modelleri

Araştırmanın yapıldığı bilgisayarda Intel i5-12450H, yaklaşık 24 GiB sistem belleği ve Windows’un yaklaşık 4 GiB olarak bildirdiği NVIDIA RTX 2050 var. Ollama ve llama-server komutları PATH’te bulunmadı. Bu kurulumda dizin ve dil modeli birlikte açıkken tepe RAM ve VRAM ölçülmeli. Model dosya boyutu, arama sırasında toplam bellek gereksinimini tek başına vermez. İlk deneyde kısa bağlam, sınırlı çıktı ve model başına tek eşzamanlı sorgu kullanmak sonuçları yorumlamayı kolaylaştırır.

| Model | Deneydeki yeri | Uygulama kararı |
|---|---|---|
| **Qwen3.5-4B** | İlk yerel sorgu yorumlayıcı adayı. Apache-2.0 model kartı ve Ollama paketi var. | Sabit bir niceleme ve kısa bağlam kullan. Düşünme modunu kapatıp yalnızca şema çıktısı almayı test et. [Model kartı](https://huggingface.co/Qwen/Qwen3.5-4B) · [Ollama paketi](https://ollama.com/library/qwen3.5:4b) |
| **Gemma 4 E4B** | İkinci yerel aday. Kartında yaklaşık 4,5 milyar etkili, gömme tablolarıyla 8 milyar parametre belirtiliyor. | Aynı sorgu ve çıktı sınırlarıyla kaliteyi ve bellek maliyetini ölç. E4B bellek bütçesini aşarsa ailenin E2B sürümü küçük karşılaştırma adayıdır. [Model kartı](https://huggingface.co/google/gemma-4-E4B-it) · [Ollama paketi](https://ollama.com/library/gemma4:e4b) |
| **Qwen3-4B-Instruct-2507** | Düşünme çıktısı gerektirmeyen ek karşılaştırma adayı. | Qwen3.5 ile şema uyumluluğu ve hız farkı belirsiz kalırsa devreye al. [Model kartı](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) |
| **Phi-4-mini-instruct** | Üretici kartında Türkçe açıkça listelenen ek aday. | Model aileleri arası karşılaştırma için. Türkçe desteği, bu görevin doğruluk ölçümü olarak kabul edilmez. [Model kartı](https://huggingface.co/microsoft/Phi-4-mini-instruct) |
| **Bulut modeli** | Aynı şemayı destekleyen isteğe bağlı üst karşılaştırma. | Model kimliği ve sürüm sabitlenir. İstek maliyeti, ağ gecikmesi ve sorgu metninin hizmete gönderilmesi raporlanır. [Yapılandırılmış çıktı örneği](https://developers.openai.com/api/docs/guides/structured-outputs) |

Yerel çalıştırmada **Ollama** JSON Schema alanıyla hızlı entegrasyon sağlar. **llama.cpp** GGUF dosyasını, CPU/GPU katman dağılımını ve grameri daha doğrudan kontrol eder. **Pydantic** alan tiplerini, izin verilen operatörleri ve fazladan alanları uygulama tarafında doğrulayabilir. Şema geçerliliği, cümlenin doğru yorumlandığı anlamına gelmez. Örneğin geçerli JSON içinde uydurulmuş bir yer adı bulunabilir. Uygulama her zorunlu koşulun girdideki dayanağını kontrol etmeli ve modeli uygulamanın mevcut Boole düğümlerine dönüştürmeli. [Ollama Structured Outputs](https://docs.ollama.com/capabilities/structured-outputs) · [llama.cpp gramerleri](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md) · [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/) · [JSONSchemaBench](https://arxiv.org/abs/2501.10868)

Model deneyi için aynı yönerge, aynı örnekler, aynı doğrulayıcı ve eşdeğer çıktı sınırı kullanılmalı. Kısa bağlam ve sabit tohum kaydedilir. Aynı girdinin üç tekrarıyla koşul kararlılığı ölçülebilir. İstek zaman aşımı, boş çıktı, geçersiz şema ve desteklenmeyen alanlar ayrı durumlar olarak sayılmalı. Dönüş yolu önce kurallı yorum, gerektiğinde serbest metin ve açık durum bilgisi olabilir. [Ollama API](https://github.com/ollama/ollama/blob/main/docs/api.md) · [JSONSchemaBench](https://arxiv.org/abs/2501.10868)

### 3.4 Taksonomi örneği için veri kararı

Bir Vikipedi makalesini Wikidata varlığına bağlamak, `P171` üst takson ilişkisini ve uygun olduğunda `P105` takson seviyesini kullanmak tür temelli bir pilot için seçenek. `P2974` yaşam alanı için bir sinyal olabilir. `P183` endemikliği ifade eder. Türkiye’de görülen bütün türlerin listesi için dağılım bilgisi ayrı ele alınmalı. Hız ve yeniden üretilebilirlik için kapsamı belirlenmiş veri bir defa yerel ek tabloya alınabilir. Her koşulda **uygun**, **uygun değil** ve **veri yok** durumları tutulmalı. “Veri yok” olan kaydı memeli sınıfının dışında saymak hatalı olur. İlk pilotta desteklenen tür ve coğrafya alanlarının kapsamını raporlamadan kesin filtre sözü verilmemeli. [Wikidata taksonomi öğreticisi](https://www.wikidata.org/wiki/Wikidata:WikiProject_Taxonomy/Tutorial) · [Wikidata ekoloji veri alanları](https://www.wikidata.org/wiki/Wikidata:WikiProject_Ecology)

## 4. Mevcut dizinden BM25 ve sonuç listesi

Dizin 89 parçadan oluşuyor. TF akışları ve işlenmiş belge uzunlukları zaten var. Her terim için koleksiyon `df` değeri parça `df` değerlerinin toplamı olmalı. Ortalama uzunluk, bütün belgelerin token sayısı toplamının belge sayısına bölümü olmalı. Parçalar kendi istatistikleriyle puanlarsa bir parçadaki nadir terime yüksek ağırlık verilip diğer parçada benzer belgeye farklı puan çıkabilir. İlk uygulamada `N`, `df` ve ortalama uzunluğun hesabı bütün koleksiyonda tanımlanmalı. Sıfır tokenlı belgelerin uzunluk ve `N` hesabındaki yeri açıkça belgelenmeli. [Disk dizini](arama21/storage.py) · [Parçalı dizin](arama21/wiki.py) · [Lucene BM25Similarity](https://lucene.apache.org/core/9_12_0/core/org/apache/lucene/search/similarities/BM25Similarity.html)

Başlangıç formülü

~~~text
idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
norm(d) = 1 - b + b * dl(d) / avgdl
score(d, q) = Σ idf(t) * tf(t,d) * (k1 + 1) / (tf(t,d) + k1 * norm(d))
~~~

`k1 = 1.2` ve `b = 0.75` başlangıç değerleri. Formül pozitif Lucene tarzı IDF ile ders örneklerinde kullanılan doygunluk terimini birleştirir. Ders formülündeki `log10((N-df+0.5)/(df+0.5))` bir RSJ varyantıdır. Sık terimlerde eksi değer üretebilir. Küçük elle hesap testleri formül seçimine özgü olmalı. Lucene karşılaştırmasında normların kodlanması, alan istatistikleri ve skor ölçeği kaydedilmeli. Aynı işlenmiş terimler ve aynı adaylar kullanıldığında top-K eşitliği ve ilgili skor farkları daha anlamlı çıkar. [Robertson ve Zaragoza](https://www.nowpublishers.com/article/Details/INR-019) · [Lucene BM25Similarity](https://lucene.apache.org/core/9_12_0/core/org/apache/lucene/search/similarities/BM25Similarity.html) · [Kamphuis ve arkadaşları, BM25 varyantları](https://cs.uwaterloo.ca/~jimmylin/publications/Kamphuis_etal_ECIR2020_preprint.pdf)

1. Açık Boole sorgusunda adayları mevcut motor ve etkin atlama ayarı seçer. Pozitif sorgu terimleri puanlamaya girer. Örneğin `güneş AND NOT kömür` sorgusunda kömür adayları dışlar. Belgeye pozitif kömür puanı verilmez. Çift olumsuzluk ve iç içe ifadeler için işaretin nasıl taşındığı test edilir.
2. Serbest metin adayları başlangıçta terimlerin birleşimidir. Sorgu terimi tekrarlarını ilk sürümde tekilleştir. Sorgu genişletme deneyinde orijinal ve eklenen terimler ayrı kaydedilir. Çok sayıdaki eş anlamlının puanı şişirip şişirmediği gelişim setinde ölçülür.
3. Adaylar için TF ve uzunlukları, makale metnini açmadan diskteki mevcut kayıtlardan al. Koleksiyon istatistiklerini bir kez hazırla veya istek içinde gerçekten gereken terimler için hesapla. Aday kesişimleri içinde belge uzunluğunu tekrar okumamak için yerel bir ölçümle uygun önbellek seçilebilir.
4. İlk K sonucu küçük bir öncelik kuyruğunda tut. Bir parçanın yerel ilk K sonucu ile diğer parçaların sonuçları, **aynı küresel puan formülü ve eşitlikte aynı DocID kuralı** kullanıldığında birleştirilebilir. Küresel ilk K bulununca yalnızca gösterilecek belgelerin başlığı, kısa metni ve kaynak revizyonu okunur.
5. Arayüzde toplam aday sayısı, gösterilen sonuç sayısı, aday bulma ve sıralama süreleri ayrı yer alır. Açıklamada terim başına TF, küresel df/IDF, uzunluk düzeltmesi ve puan katkısı gösterilir. “Tam aday sayısı” özelliği, yalnızca ilk K’yı bulup erken durabilen bir optimizasyon kullanıldığında ayrıca ele alınmalı.

Başlık ve metin şu anda aynı TF akışında birleştiriliyor. İlk BM25 sürümü mevcut veriyle çalışabilir. Tam alan ağırlıklandırması veya gerçek ifade araması ileride ayrı alan istatistikleri ya da sözcük konumları gerektirir. Başlıkta birebir ifade eşleşmesi küçük bir aday listesinde ayrıca ölçülebilir ve yöntemi başlık sinyali olarak raporlanabilir. [Disk dizini](arama21/storage.py) · [BM25F temeli](https://www.nowpublishers.com/article/Details/INR-019)

### Karşılaştırma için GitHub depoları

| Depo veya kütüphane | Projede kullanımı | Karar |
|---|---|---|
| Apache Lucene, Anserini ve Pyserini | Aynı test koleksiyonunda güçlü sözcüksel karşılaştırma ve dış doğrulama. | Ayrı ortamda dene. Pyserini deposu Python 3.12 ve Java 21’i belirtiyor. Analyzer, indeks alanı ve uzunluk farklılıklarını eşitle veya raporla. [Lucene](https://github.com/apache/lucene) · [Pyserini](https://github.com/castorini/pyserini) |
| BM25S | NumPy/SciPy ile BM25 puanlarını dizinleme sırasında hesaplayan ve seyrek yapıda saklayan karşılaştırma. | Küçük koleksiyonda hız ve formül kontrolü. Hazır skor matrisi ile sorgu anında VB okuyan motorun kurulum ve depolama maliyetleri ayrı ölçülür. [GitHub](https://github.com/xhluca/bm25s) · [Makale](https://arxiv.org/abs/2407.03618) |
| rank_bm25 | Basit örneklerle formülü karşılaştırma. | Varsayılan IDF davranışı farklı olabilir. Küçük doğrulamalarda aynı formül seçilmeli. [GitHub](https://github.com/dorianbrown/rank_bm25) |
| SQLite FTS5 | Tek dosyalı hazır arama motoru karşılaştırması. | Yerleşik `bm25()` daha iyi eşleşmeye daha düşük değer verir. Kendi tokenizasyonu ve formülü deneyde açıkça yazılmalı. [FTS5 belgeleri](https://www.sqlite.org/fts5.html) |
| PyTerrier ve ir_measures | Deneyleri ortak metrik tanımlarıyla doğrulama. | `ir_measures` ilk değerlendirme aracı. PyTerrier ayrı bir yeniden üretim hattı olarak değerlendirilebilir. [ir_measures](https://github.com/terrierteam/ir_measures) · [PyTerrier](https://github.com/terrierteam/pyterrier) |

## 5. Araştırma makaleleri hangi kararı destekliyor?

| Çalışma | Projeye aktarılabilecek deney | Bu deneyden beklenen kanıt |
|---|---|---|
| Ma ve arkadaşları, Rewrite–Retrieve–Read | Dil modelinin sorgu yorumlamasını aday bulmadan ayrı tut. Sorguyu değiştirip aynı arama motorunu kullanarak etkisini ölç. | Model katkısı aynı dizin ve aynı BM25 ayarları altında ölçülebilir. [EMNLP 2023](https://aclanthology.org/2023.emnlp-main.322/) |
| Wang ve arkadaşları, Query2doc | Orijinal sorguya modelin ürettiği ek terimleri dahil eden ayrı bir deney kolu. Makale kendi BM25 deneylerinde iyileşme raporladı. | Kazanç yalnızca bu Türkçe sorgularda ve etiketli belgelerde gözlenirse raporlanır. Belge genişletmesini ilk sürümde gerektirmez. [EMNLP 2023](https://aclanthology.org/2023.emnlp-main.585/) |
| When do Generative Query and Document Expansions Fail? | Aynı sorguları hem genişletmeli hem genişletmesiz çalıştır. Olumlu, olumsuz ve değişmeyen örnekleri ayrı raporla. | İyi çalışan taban sorgulara gereksiz genişletme eklenip eklenmediği anlaşılır. [Findings of EACL 2024](https://aclanthology.org/2024.findings-eacl.134/) |
| NevIR | Türkçe olumlu/olumsuz minimal çiftler tasarla. İki belgede yalnızca ilgili koşulu değiştir. | Sıralama ve yorumlama gerçekten olumsuzluğu izliyor mu ölçülür. [EACL 2024](https://aclanthology.org/2024.eacl-long.139/) |
| HyDE ve Reciprocal Rank Fusion | Yoğun vektör deneyine geçilirse HyDE ayrı deney kolu, BM25 ve vektör sıralamaları için RRF birleşim seçeneği. | Bu yöntemler aday kapsamasını artırıyor mu ve ek dizin maliyetine değiyor mu ölçülür. [HyDE](https://aclanthology.org/2023.acl-long.99/) · [RRF](https://doi.org/10.1145/1571941.1572114) |
| RankGPT ve Sentence Transformers | BM25 ilk 20/50 sonucunu ayrı yeniden sıralama deneyi. | İlk sayfa kalitesi artışı ve ek p95 gecikmesi. İlk aday kümesinin dışında kalan belge bu yolla geri kazanılamaz. [RankGPT](https://aclanthology.org/2023.emnlp-main.923/) · [Retrieve & Re-Rank belgeleri](https://sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) |

**Yeniden sıralama için kısa liste.** Qwen3-Reranker-0.6B ve BGE-reranker-v2-m3, sorgu ve belge parçasını birlikte puanlayan iki aday. Uzun makalelerde sadece ilk tokenların puanlanması, ilgili bilgi gövdedeyse yanıltabilir. Başlık ve sorguyla eşleşen pasajın seçimi her iki model için sabit tutulmalı. Yoğun vektör alternatifi gerekirse multilingual-e5-base, BGE-M3 ve Türkçe odaklı Mürşit aynı küçük koleksiyonda karşılaştırılabilir. Bunlar yeni vektör temsilleri ve muhtemelen ayrı bir dizin ister. İlk teslimin kendi sıkıştırılmış dizini ve BM25 karşılaştırmasıyla tamamlanması daha kolay doğrulanır. [Qwen3-Reranker](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B) · [BGE reranker](https://huggingface.co/BAAI/bge-reranker-v2-m3) · [multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base) · [BGE-M3](https://arxiv.org/abs/2402.03216) · [Mürşit](https://huggingface.co/newmindai/Mursit-Large-TR-Retrieval)

## 6. Deney tasarımı ve kabul testleri

### 6.1 Veri kümeleri

- **Cranfield.** 1.400 bilimsel özet, 225 İngilizce sorgu ve 1.837 alakalılık yargısı. Başlangıç deneyinde pozitif dereceler korunur ve `-1` değeri alakasız olarak 0’a çevrilir. MAP için hangi derecenin alakalı sayıldığı ve nDCG için kullanılan gain kuralı kaydedilir. İndeks kimlikleriyle veri kümesinin belge ve sorgu kimlikleri ayrı bir eşlemede tutulur. [ir_datasets Cranfield](https://ir-datasets.com/cranfield.html)
- **Türkçe Vikipedi.** İlk 10 senaryo geliştirme örneği olarak kullanılabilir. Önerilen genişleme, en az 60 yeni sorguyu ek biçimi/yazım, varlık, birden çok koşul, alternatifler, olumsuzluk ve kapsam belirsizliği gibi dengeli gruplara ayırmak. Deneme örnekleri ile nihai test sorguları baştan ayrılır. Her sistemin örneğin ilk 20 belgesinin birleşimi, sistem adları gizlenerek 0–3 derecelendirilir. İki değerlendirici mümkünse bir alt kümede bağımsız etiketler ve anlaşmazlıklar kaydedilir. Bu havuzda Recall@100 raporlanacaksa etiket derinliği metrikle uyumlu olmalı veya sonuç açıkça havuz içindeki bilinen ilgili belgelerle sınırlı diye belirtilmeli.
- **Dış Türkçe doğrulama.** Turkish RAG Eval’in 58 insan yazımı sorgusu ve 54 sağlık makalesi, belge düzeyinde küçük bir ek kontrol. Geniş 296 soruluk derlemedeki model taslakları ayrıca raporlanabilir. Başlık ya da MediaWiki pageid eşlemesi doğrulanır. Bu koleksiyonun sağlık ağırlığı ve az sayıda pozitif belge etiketi sonuçların kapsamını sınırlar. [Veri kartı](https://huggingface.co/datasets/mteb/turkish-rag-eval) · [GitHub](https://github.com/RizgarOzan/turkish-rag-eval)
- **Çok dilli veri seçenekleri.** Resmî MIRACL ve mMARCO dil listelerinde Türkçe bulunmuyor. Ayrı yayımlanan Türkçe MS MARCO triplet verisi, kontrollü eğitim veya ön çalışma için değerlendirilebilir. Bu veri Türkçe Vikipedi’nin kendi dereceli etiketlerinin yerine geçmez. [MIRACL](https://github.com/project-miracl/miracl) · [mMARCO](https://github.com/unicamp-dl/mMARCO) · [Türkçe triplet veri kartı](https://huggingface.co/datasets/newmindai/ms-marco-turkish-triplets)

### 6.2 Aynı veri üzerinde karşılaştırılacak sürümler

| Sürüm | Değişen unsur | Okunacak sonuç |
|---|---|---|
| A | Bugünkü AND tabanı ve belge kimliği sırası | Dar aday seçimi ve sıralamasız arama noktası |
| B | Aynı AND adayları ve BM25 | Sadece sıralamanın katkısı |
| C | Terim birleşimi ve BM25 | Planlanan düz metin modunun etkisi |
| D | Kurallı sorgu planı ve aynı BM25 | Dil kurallarının katkısı |
| E | Doğrulanmış yerel model planı ve aynı BM25 | Modelin kurallara göre ek katkısı |
| F | En iyi aday hattı ve sabit ilk 20/50 üzerinde cross-encoder | Yeniden sıralamanın ek katkısı ve gecikmesi |

Sorgu yorumlayıcı için ayrıca elle yazılmış **beklenen planlar** kullanılır. Aynı anlamı veren terim sırası veya eşdeğer AST biçimleri hata sayılmamalı. Basit Boole durumlarında ifade eşdeğerliği test belgelerinden oluşan küçük kümelerde doğrulanabilir. Doğal dil tarafında konum, varlık, bağlantı ve olumsuzluğun kapsamı ayrı ayrı puanlanır. Hangi terimin eklendiği kadar, yanlış bir koşul yüzünden hangi ilgili belgenin elendiği de kaydedilir.

| Katman | Test ve metrik |
|---|---|
| Sorgu yorumlama | JSON geçerliliği, kanıta bağlı olmayan zorunlu koşul, olumlu/olumsuz minimal çift, doğru kapsam, fallback oranı. Ret veya boş sonuç ayrı kayıt. |
| Aday seçme | Aday sayısı, bilinen ilgili belgelerin Recall@100 değeri, sıfır sonuç oranı, yanlış zorunlu koşul nedeniyle kayıp. |
| Belge sıralama | Cranfield MAP ve nDCG@10, Türkçe P@10 ve nDCG@10. Değeri 2 ve 3 olan belgelerin sıralamadaki yerleri ayrıca incelenebilir. |
| Performans | Yorumlama, aday üretimi, skor hesaplama ve ek yeniden sıralama için ayrı p50/p95. Soğuk ve sıcak çalıştırma, tepe RAM/VRAM, model boyutu. |
| Doğruluk | Elle hesaplanmış BM25 sonuçları. Parçalı ve aynı veriyi birleştiren tek dizinde aynı puan ve sıralama. İki disk biçiminde eşitlik. Eşit puan, boş koleksiyon, kayıp terim, tamamen olumsuz sorgu ve sık terim sınırları. |

Değerlendirmeden önce model sürümü, niceleme, çözümleyici sürümü, sorgu şablonu, rastgele tohum, veri kesiti ve qrels sabitlenir. Test seti ayar seçiminde kullanılmaz. Model ancak kural tabanı üzerinde ölçülebilir kalite kazancı gösterirse varsayılan yorumlayıcı adayı olur. Kalite ve gecikme farkı aynı sorgular üzerinden eşleştirilerek raporlanır. Başlangıçta herhangi bir p95 hedefini yerel ölçüm olmadan kesinleştirmemek performans tartışmasını daha güvenilir kılar. [ir_measures](https://github.com/terrierteam/ir_measures) · [NevIR](https://aclanthology.org/2024.eacl-long.139/)

## 7. Uygulama sırası

1. **Faz 6A · Türkçe plan ve kurallar.** Sorgunun özgün metnini koru, terim gruplarını ve olumsuzluk kapsamını çıkar. Zemberek destekli kural kolunu aynı veride ölç. PowerShell’de ham aday sayısını, uygulanabilen filtreleri ve üretilen ifadeyi göster. Qwen3.5-4B ve Gemma 4 E4B’yi aynı şema ve testlerle karşılaştır.
2. **Faz 6B · BM25 ve açıklamalı liste.** Küresel istatistikleri mevcut dizinden al. Geçmiş testlere ek olarak elle hesaplanmış skor ve parçalı dizin testlerini çalıştır. Cranfield tabanını kaydet. Sonuç görünümünde kaynak revizyonu ve puan açıklamasını göster.

## 8. Hazır sorgu üreticileri

| Model veya kütüphane | Sağladığı işlev | Bu proje için kullanım |
|---|---|---|
| AutoBool | Sistematik literatür taraması için doğrudan Boole sorgusu üretmek üzere eğitilmiş. Makale, kod ve model ağırlıkları yayımlanmış. | PubMed terimleri ve sorgu söz dizimi çalışma alanına özgü. Türkçe Vikipedi’ye hazır uyumluluk veya Türkçe olumsuzluk ölçümü yayımlanmamış. Yöntem ve deney karşılaştırması için incelenebilir. [Makale](https://aclanthology.org/2026.eacl-long.68/) · [GitHub](https://github.com/ielab/AutoBool) · [Ağırlıklar](https://huggingface.co/collections/ielabgroup/autobool) |
| Turkish-Gemma-4b-T1-Scout | Türkçe web araması ve araç kullanımı için eğitilmiş, Türkçe arama sorgusu oluşturabiliyor. | Model kartının ölçtüğü görev Türkçe web arama aracı kullanımı. Bizim Boole operatörlerimiz ve olumsuzluk alanlarımız için doğrulanmış sonuç yayımlanmamış. [Model kartı](https://huggingface.co/ytu-ce-cosmos/Turkish-Gemma-4b-T1-Scout) |
| Zemberek ve Stanza Türkçe | Zemberek biçimbilim çözümlemesi ve sözcük üretimi sağlar. Stanza sözcüklerin cümledeki dil bilgisi bağlarını çıkarır. | Çıktıları sorgu oluşturma kuralına girdi olabilir. Koşulları Boole ifadesine dönüştürmek uygulamanın görevi. [Zemberek](https://github.com/ahmetaa/zemberek-nlp) · [Stanza Türkçe](https://huggingface.co/stanfordnlp/stanza-tr) |
| LangChain StructuredQuery | Arama metniyle mantıksal filtreleri ifade etmek için veri yapısı sağlar. | Veri yapısını çalışan bir sorguya çevirmek için mevcut dizine özel çevirici gerekir. Türkçe yorumlama için ayrıca model gerekir. [Kaynak kod](https://github.com/langchain-ai/langchain/blob/master/libs/core/langchain_core/structured_query.py) |
| Qwen3.5-4B ve Gemma 4 E4B | Genel amaçlı çok dilli modeller. Bir istem ve şemayla terim grupları ve dışlamalar üretebilirler. | Farklı operatör kapsamları ve Türkçe yazımlar üzerinde yerel ölçüm yapılmadan doğruluk iddiası kurulmaz. [Qwen](https://huggingface.co/Qwen/Qwen3.5-4B) · [Gemma](https://huggingface.co/google/gemma-4-E4B-it) |

İncelenen kaynaklarda Türkçe Vikipedi üzerinde, doğal dildeki koşulları bu projenin Boole sözdizimine dönüştüren ve Türkçe olumsuzluk kapsamı ölçülmüş hazır bir model bulunamadı. Sistematik tarama araştırmaları da sorgunun geçerli görünmesiyle ilgili belgeleri bulmasının ayrı ölçülmesini gerektiriyor. [Can ChatGPT Write a Good Boolean Query?](https://arxiv.org/abs/2302.03495) · [Reassessing Large Language Model Boolean Query Generation](https://arxiv.org/abs/2505.07155)

## 9. Faz 6A ilk uygulama ve test kaydı

Kurallı yorumlayıcı PowerShell’de `:yorumla` komutuyla çalışıyor. Tam koleksiyonda elle belirlenen 11 pilot sorgunun aday kümeleri referans ifadelerle birebir eşleşti. Ayrı gösterim örneği de beklenen 1.328 adayla eşleşti. Bu küçük küme geliştirme sırasında kullanıldı. Bağımsız bir Türkçe doğruluk ölçümü için ayrı örnekler gerekecek. Otomatik pakette **61 test** geçti.

| Girdi | Aday sayısı | Uygulama |
|---|---:|---|
| `Güneş veya rüzgâr enerjisi` | 659 | Güneş enerjisi ve rüzgâr enerjisi alternatifleri |
| `Metninde biyoloji sözcüğü geçmeyen fizik makaleleri` | 5.640 | `fizik AND NOT biyoloji`. Mevcut dizin başlık ve metni birlikte arar. |
| `Türkiyedeki memeli olmayan su canlıları` | 1.328 | `Türkiye AND (sucul OR balık OR amfibi OR kabuklu OR yumuşakça)`. Tür koşulunun uygulanmadığı gösterilir. |

Model şeması alternatif dalları `OR` ile, her daldaki gerekli grupları `AND` ile birleştirir. Bir grubun içindeki eşdeğer sözcükler `OR` ile aranır. Açık metin dışlamaları ve uygulanamayan tür/konu koşulları ayrı alanlardadır. Python, planı mevcut sorgu söz dizimine çevirir ve desteklenmeyen sözcük dışlamalarını reddeder. Şema ve HTTP uyarlaması taklit edilmiş model yanıtıyla test edildi. Yerel Qwen ve Gemma ağırlıklarının indirme denemeleri tamamlanmadığından üretilmiş model çıktısı ve model karşılaştırma sonucu bulunmuyor. Zemberek ve Stanza bu çalışmada kaynak düzeyinde karşılaştırıldı.

Kurallı deneyi yeniden çalıştırma

~~~powershell
python -X utf8 -m arama21.intent_benchmark .local/trwiki-2026-11-01/full-index examples/faz-6a-sorgular.json .local/faz-6a/rules-pilot.json
~~~

Doğrulanmış GGUF dosyası yerel `llama-server` ile yüklendiğinde aynı karşılaştırmaya `--model-port 8080 --model-label <sürüm>` parametreleri eklenir. Model sonucu için ayrı çıktı adı verilir. [llama.cpp sunucusu ve çıktı şeması](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
