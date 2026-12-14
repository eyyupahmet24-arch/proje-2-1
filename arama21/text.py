"""Belgeler ve sorgular için ortak metin çözümleyicisi."""

import re
import unicodedata

import Stemmer


WORD_PATTERN = r"[^\W_]+(?:['’][^\W_]+)*"
WORDS = re.compile(WORD_PATTERN)
TURKISH_CASE = str.maketrans({"I": "ı", "İ": "i"})
STOP_WORDS = {
    "tr": frozenset("acaba ama ancak bir bu da de için ile ise ki ve veya".split()),
    "en": frozenset("a an and are as at be by for from in is it of on or the to was with".split()),
}
SNOWBALL_LANGUAGES = {"tr": "turkish", "en": "english"}
# Official province spellings from the Ministry of Interior's governorate list.
TURKISH_PROVINCES = frozenset("""
adana adıyaman afyonkarahisar ağrı aksaray amasya ankara antalya ardahan artvin aydın
balıkesir bartın batman bayburt bilecik bingöl bitlis bolu burdur bursa
çanakkale çankırı çorum denizli diyarbakır düzce edirne elazığ erzincan erzurum eskişehir
gaziantep giresun gümüşhane hakkari hatay ığdır ısparta istanbul izmir
kahramanmaraş karabük karaman kars kastamonu kayseri kırıkkale kırklareli kırşehir
kilis kocaeli konya kütahya malatya manisa mardin mersin muğla muş nevşehir niğde
ordu osmaniye rize sakarya samsun siirt sinop sivas şanlıurfa şırnak tekirdağ tokat
trabzon tunceli uşak van yalova yozgat zonguldak
""".split())


class TextAnalyzer:
    def __init__(self, language: str = "tr", *, stemming: bool = True, stop_words: bool = True,
                 protect_provinces: bool = True):
        if language not in SNOWBALL_LANGUAGES:
            raise ValueError(f"Desteklenmeyen dil {language!r}. 'tr' veya 'en' kullanın.")
        self.language = language
        self.stemming = stemming
        self.protect_provinces = language == "tr" and stemming and protect_provinces
        self.remove_stop_words = stop_words
        self.stemmer = Stemmer.Stemmer(SNOWBALL_LANGUAGES[language]) if stemming else None
        self.stop_words = STOP_WORDS[language] if stop_words else frozenset()

    def normalize(self, text: str) -> str:
        text = unicodedata.normalize("NFC", text).replace("’", "'")
        if self.language == "tr":
            return text.translate(TURKISH_CASE).lower()
        return text.casefold()

    def protected_province(self, normalized_token: str) -> str | None:
        if self.protect_provinces:
            name = normalized_token.partition("'")[0]
            if name in TURKISH_PROVINCES:
                return name
        return None

    def analyze(self, text: str) -> list[str]:
        tokens = [word for word in WORDS.findall(self.normalize(text)) if word not in self.stop_words]
        if self.stemmer is None:
            return tokens
        stems = self.stemmer.stemWords(tokens)
        if self.protect_provinces:
            stems = [self.protected_province(token) or stem for token, stem in zip(tokens, stems, strict=True)]
        # Some suffix-only forms in Snowball Turkish have an empty stem.
        return [stem for stem in stems if stem]
