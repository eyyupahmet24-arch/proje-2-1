# Proje 2.1 · Teknik proje raporu

## Ekip ve depo

| Öğrenci numarası | Ad ve soyad |
|---|---|
| 2409111047 | Eyyüp Ahmet Karakaya |

[Herkese açık GitHub deposu](https://github.com/eyyupahmet24-arch/proje-2-1) · [Kurulum ve demo](README.md)

## Amaç ve kapsam

Proje, Türkçe Vikipedi makalelerini yerelde dizinleyen, Boole ifadeleriyle aday belge bulan ve BM25 ile sonuç sıralayan bir bilgi erişim sistemi geliştirir. Aynı arama çekirdeği komut satırı ve masaüstü arayüzünde kullanılır. Masaüstü arayüzü sonuç kartlarını, Boole işlemlerinin ara sonuçlarını ve BM25 puan bileşenlerini gösterir.

## Algoritma ve mimari

| Bileşen | Uygulama |
|---|---|
| Veri aktarımı | XML akışlı okunur. Ana makale alanı seçilir, yönlendirmeler dışarıda bırakılır ve Viki işaretlemesi temizlenir. Koleksiyon, yeniden açılabilen dizin parçalarına bölünür. [Aktarım](arama21/wiki.py) |
| Metin çözümleme | Başlık ve gövde tokenları dil ayarına göre normalleştirilir, durak sözcükler ayıklanır ve Snowball gövdeleme uygulanır. Yeni Türkçe dizinler il adlarını koruyan ayarı manifestte saklar. [Çözümleyici](arama21/text.py) |
| Ters dizin | Terim sözlüğü belge frekanslarını ve disk ofsetlerini tutar. Sıralı DocID listeleri düz 32 bit veya DocID farkları üzerinden Variable Byte ile kodlanır. Ayrı TF akışı ve belge uzunlukları sıralamaya girdi sağlar. [Disk yapısı](arama21/storage.py) · [Kodlayıcı](arama21/codec.py) |
| Boole yürütme | Ayrıştırıcı parantezleri ve `NOT > AND > OR` önceliğini uygular. Doğrusal `AND` kesişimi iki sıralı listeyi tarayarak O(n+m) zamanda çalışır. Uygun kesişim ve fark işlemleri VB atlama tablolarını kullanabilir. [Ayrıştırıcı](arama21/query.py) · [Küme işlemleri](arama21/postings.py) |
| BM25 sıralama | Boole adayları veya işlenmiş sorgu terimlerinin birleşimi puanlanır. Varsayılan k₁=1,2 ve b=0,75 kullanılır. IDF, ln(1 + (N − df + 0,5)/(df + 0,5)) ile hesaplanır. Parçalı dizinde N, df ve ortalama belge uzunluğu koleksiyon ölçeğindedir. [Sıralayıcı](arama21/ranking.py) |

## Deneyler

| Deney | Sonuç |
|---|---|
| Türkçe Vikipedi, ilk 10.000 makale | Düz ve VB dizinleri 306 Boole sorgusunun tamamında bağımsız metin taramasıyla aynı DocID kümelerini verdi. DocID ve TF akışları 30.134.048 bayttan 8.366.484 bayta indi. Sıcak sorgu p50 süreleri sırasıyla 0,567 ve 0,744 ms oldu. |
| Türkçe Vikipedi, 1 Kasım 2026 tam dökümü | 709.174 makale 89 parçaya dizinlendi. VB dizini 306 sorgunun tamamında referans taramayla eşleşti. Sıcak aday bulma p50/p95 değeri 14,60/68,71 ms. |
| Cranfield, 1.400 İngilizce belge ve 225 sorgu | DocID sıralı AND için MAP 0,01062 ve nDCG@10 0,01129. Aynı AND adaylarına BM25 ile MAP 0,01007 ve nDCG@10 0,01134. Terim birleşimi ve BM25 ile MAP 0,30569 ve nDCG@10 0,30167. |

Vikipedi süreleri her sorgunun sıcak tekrar medyanları üzerinden özetlendi. Açılış, belge okuma ve sıralama süreleri ölçüm dışında tutuldu. 10.000 makalelik deneyde sıkıştırma disk kullanımını düşürürken aday bulma p50 süresi yükseldi. Tam koleksiyonda yalnız VB ölçüldü. Cranfield’da AND kolunun 225 sorgudan 216’sında aday bulunmaması, sıralayıcıdan önce aday seçiminin etkisini gösterir. Türkçe Vikipedi’de karşılaştırma Boole yürütme doğruluğunu ölçer. Türkçe sıralama kalitesi için derecelendirilmiş Türkçe ilgililik etiketleri gerekir.

[Vikipedi ölçümleri ve yeniden çalıştırma adımları](README.md#türkçe-wikipedia--yerel-aktarım) · [Cranfield yöntemi ve ayrıntıları](FAZ-PLANI.md#cranfield-sonucu) · [Atlama ve aday kalitesi deneyleri](FAZ-3-DENEY-RAPORU.md)

## Demo

README’deki küçük koleksiyonla `güneş AND enerji` sorgusu iki belge döndürür. **Sonuçlar** sekmesinden bir belgeyi açabilir, **Adım adım gözlemleme** sekmesinden aynı sorgunun terim çözümlemesini, kesişimini ve BM25 terim katkılarını izleyebilirsiniz. [Masaüstü demosu](README.md#masaüstü-demosu)
