"""Uzun Türkçe sorgular için tekrar üretilebilir, etiketli deney girdileri."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from random import Random


TOPICS = (
    ("güneş", "rüzgâr", "enerji", "kömür"), ("deprem", "tsunami", "afet", "volkan"),
    ("kuantum", "optik", "fizik", "kimya"), ("opera", "bale", "sahne", "sinema"),
    ("futbol", "basketbol", "spor", "tenis"), ("balık", "amfibi", "biyoloji", "memeli"),
    ("Ankara", "İzmir", "tarih", "Osmanlı"), ("Mars", "Venüs", "gezegen", "Jüpiter"),
    ("mantar", "alg", "ekoloji", "bakteri"), ("Python", "Java", "programlama", "JavaScript"),
    ("heykel", "resim", "sanat", "mimarlık"), ("Roma", "Bizans", "imparatorluk", "Pers"),
    ("buğday", "arpa", "tarım", "pirinç"), ("kedi", "köpek", "davranış", "aslan"),
    ("tiyatro", "roman", "edebiyat", "şiir"), ("deprem", "sel", "Türkiye", "yangın"),
    ("aydınlatma", "motor", "elektrik", "pil"), ("bozkır", "orman", "iklim", "çöl"),
    ("çelik", "bakır", "metal", "alüminyum"), ("seramik", "cam", "malzeme", "plastik"),
    ("gitar", "keman", "müzik", "piyano"), ("arı", "kelebek", "böcek", "karınca"),
    ("akarsu", "göl", "coğrafya", "okyanus"), ("şifreleme", "algoritma", "bilgisayar", "parola"),
    ("aşı", "ilaç", "tıp", "cerrahi"), ("makine", "robot", "mühendislik", "yazılım"),
    ("topoloji", "cebir", "matematik", "istatistik"), ("mercan", "sünger", "deniz", "kıyı"),
    ("kahve", "çay", "içecek", "kakao"), ("İstanbul", "Bursa", "ulaşım", "Ankara"),
)

FRAMES = (
    "Bir çalışma hazırlıyorum ve kaynak listesini gözden geçireceğim. {core}. Kısa bir cevap yazmak yerine arayabileceğim makaleleri bul.",
    "Bu konuya ilk kez bakıyorum ve çok sayıda başlığı gözden geçirebilirim. Arama için isteğim şu, {core}. Belge aramaya uygun bir sorgu hazırla.",
    "Araştırma notlarımda şu isteği ayrı bir madde olarak yazdım, {core}. Sonuçları daha sonra okuyacağım için bu koşulları koruyarak ara.",
    "Ödevdeki kaynakları tek tek incelemem gerekiyor. Dizinde şu koşula uyan makaleleri bulmanı istiyorum, {core}. Aramayı bu belirttiğim koşullarla yap.",
    "Bir konu listesi oluşturmaya çalışırken arama ölçütlerimi şöyle belirledim, {core}. Bölümleri daha sonra ben inceleyeceğim ve başlıkları kendim seçeceğim.",
    "Bana doğrudan bir açıklama yazmadan önce kaynakları bulmam gerekiyor. Arama ölçütü olarak şunu kullan, {core}. Kapsamı belirttiğim gibi tut.",
    "Ders için hazırladığım bir dosyaya okuyabileceğim kaynaklar ekliyorum. İstediğim arama şöyle, {core}. Sonuçlardan bir okuma listesi çıkaracağım.",
    "Konuyla ilgili araştırmayı kendim sürdüreceğim, bunun için başlangıçta makalelere ihtiyacım var. Şu koşulu aramada kullan, {core}.",
    "Bir sonraki derste bu konuyu tartışacağız ve ben kaynak taraması yapıyorum. Önce şunu bul, {core}. Makaleleri daha sonra tek tek değerlendireceğim.",
    "Birden fazla metni karşılaştırabilmek için uygun belgeleri toplamak istiyorum. Aklımdaki arama koşulu şöyle, {core}.",
)


def scenarios(seed=6026):
    """Ayar seçimi ve test için konu kümelerini ayır."""
    dev = generate(TOPICS[-5:], 4, "development", Random(seed + 1))
    test = generate(TOPICS[:-5], 10, "test", Random(seed))
    return dev, test


def generate(topics, frame_count, split, rng):
    cases = []
    for topic_id, (a, b, c, d) in enumerate(topics):
        definitions = (
            ("ortak-koşul", f"{c} sözcüğünün de geçtiği, {a} veya {b} sözcüğünden en az birini içeren makaleler",
             f"{c} AND ({a} OR {b})", ""),
            ("ayrı-dallar", f"ya {a} ve {c} sözcüklerinin birlikte geçtiği ya da {b} ve {d} sözcüklerinin birlikte geçtiği makaleler",
             f"({a} AND {c}) OR ({b} AND {d})", ""),
            ("metin-dışlama", f"{a} veya {b} sözcüğünü içeren ve metninde {d} sözcüğü geçmeyen makaleler",
             f"({a} OR {b}) AND NOT {d}", ""),
            ("konu-dışlama", f"{d} hariç {a} ve {c} üzerine kaynaklar arıyorum",
             f"{a} AND {c}", f"{d} hariç"),
        )
        for kind, core, expected, condition in definitions:
            for frame_id, frame in enumerate(FRAMES[:frame_count]):
                cases.append({
                    "id": f"{split}-{topic_id:02}-{kind}-{frame_id:02}", "split": split,
                    "family": kind, "group": f"{topic_id:02}-{kind}",
                    "text": frame.format(core=core), "expected": expected,
                    "unapplied": bool(condition), "condition": condition,
                })
    rng.shuffle(cases)
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for split, cases in zip(("development", "test"), scenarios(), strict=True):
        data = json.dumps(cases, ensure_ascii=False, indent=2).encode("utf-8")
        (args.output / f"{split}.json").write_bytes(data)
        print(f"{split} {len(cases)} {sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
