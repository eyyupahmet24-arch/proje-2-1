"""Türkçe sorgu planlarını doğrula ve Boole motoruna bağla."""

from dataclasses import dataclass
import re
import unicodedata

from .query import QuerySyntaxError, parse_query
from .text import TURKISH_CASE, WORD_PATTERN, WORDS


AQUATIC = "(sucul OR balık OR amfibi OR kabuklu OR yumuşakça)"
TURKEY = re.compile(r"\btürkiye(?:'?(?:deki|de))?\b")
TEXT_EXCLUSION = re.compile(
    rf"\b(?:metninde|içeriğinde)\s+[\"“]?({WORD_PATTERN})[\"”]?\s+(?:(?:kelimesi|sözcüğü)\s+)?(?:geçmeyen|geçmesin)\b"
)
NON_MAMMAL = re.compile(r"\bmemeli\s+olmayan\b")
AQUATIC_CONCEPT = re.compile(r"\bsu\s+canlı(?:ları|larını|larının)?\b")
SUBJECT_EXCLUSION = re.compile(
    rf"\b(?={WORD_PATTERN}\s+(?:hariç|dışında|olmayan)\b|türkiye\s+harici\b)"
    rf"({WORD_PATTERN})\s+(hariç|dışında|olmayan|harici)\b"
)
INCLUSIVE_NEGATION = re.compile(r"\b(?:sadece|yalnızca)\b(.*?)\bdeğil\s*,?\s*(.*?)\b(?:de|da)\b")
ALTERNATIVES = re.compile(r"\b(?:veya|ya da)\b")
ENERGY_ALTERNATIVES = re.compile(r"\b(güneş|rüzgâr|rüzgar)\s+(?:veya|ya da)\s+(güneş|rüzgâr|rüzgar)\s+(enerjisi|enerji)\b")
FILLER = {"hakkında", "bilgi", "bul", "ara", "makale", "makaleler", "makaleleri", "belge", "belgeler", "kaynak", "kaynaklar",
          "nedir", "nelerdir", "hangileri", "olan"}
NEGATION = {"hariç", "dışında", "olmayan", "değil", "geçmeyen"}


@dataclass(frozen=True)
class IntentPlan:
    query: str
    conditions: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


def compile_plan(payload, text, analyzer):
    """Doğrulanmış model verisini mevcut arama motorunun sözdizimine çevir."""
    keys = {"branches", "text_exclusions", "unapplied_conditions"}
    if not isinstance(payload, dict) or payload.keys() != keys:
        raise QuerySyntaxError("Model planı beklenen alanları içermiyor.")
    branches = payload["branches"]
    exclusions = payload["text_exclusions"]
    conditions = payload["unapplied_conditions"]
    if not isinstance(branches, list) or not 1 <= len(branches) <= 4:
        raise QuerySyntaxError("Model planında 1–4 alternatif aday dalı olmalı.")
    if not isinstance(exclusions, list) or len(exclusions) > 8 or not isinstance(conditions, list) or len(conditions) > 8:
        raise QuerySyntaxError("Model planında dışlama veya koşul listesi geçersiz.")
    positive = " OR ".join(_model_branch(branch, analyzer) for branch in branches)
    if len(branches) > 1:
        positive = f"({positive})"
    original = normalize(text)
    allowed_exclusions = {analyzer.analyze(match[1])[0] for match in TEXT_EXCLUSION.finditer(original)
                          if len(analyzer.analyze(match[1])) == 1}
    observed = tuple(dict.fromkeys(_valid_model_term(term, analyzer) for term in exclusions))
    if {analyzer.analyze(term)[0] for term in observed} != allowed_exclusions:
        raise QuerySyntaxError("Modelin sözcük dışlaması girdideki açık metin koşuluyla uyuşmuyor.")
    for condition in conditions:
        if not isinstance(condition, str) or not 1 <= len(condition) <= 120 or normalize(condition) not in original:
            raise QuerySyntaxError("Uygulanamayan koşulun metinde birebir bir karşılığı olmalı.")
    surface = INCLUSIVE_NEGATION.sub(r"\1 ve \2", TEXT_EXCLUSION.sub(" ", original))
    for match in SUBJECT_EXCLUSION.finditer(surface):
        if not any(match[0] in normalize(condition) for condition in conditions):
            raise QuerySyntaxError("Model konu dışlamasını uygulanamayan koşullar arasında göstermedi.")
    for negation in NEGATION.intersection(WORDS.findall(surface)):
        if not any(negation in WORDS.findall(normalize(condition)) for condition in conditions):
            raise QuerySyntaxError("Model olumsuzluğun kapsamını göstermedi.")
    expression = " AND ".join([positive, *(f"NOT {term}" for term in observed)])
    parse_query(expression, analyzer)
    return IntentPlan(expression, tuple(f"Uygulanmayan koşul · {condition}" for condition in conditions),
                      _scope_notes(observed))


def _valid_model_term(term, analyzer):
    if not isinstance(term, str) or not 1 <= len(term) <= 64 or not WORDS.fullmatch(term) or term in {"AND", "OR", "NOT"}:
        raise QuerySyntaxError("Model terimi tek bir aranabilir sözcük olmalı.")
    if len(analyzer.analyze(term)) != 1:
        raise QuerySyntaxError("Model terimi dizinde aranabilir bir sözcüğe dönüşmedi.")
    return term


def _model_branch(branch, analyzer):
    if not isinstance(branch, dict) or branch.keys() != {"required_groups"}:
        raise QuerySyntaxError("Aday dalında gerekli terim grupları eksik.")
    groups = branch["required_groups"]
    if not isinstance(groups, list) or not 1 <= len(groups) <= 8:
        raise QuerySyntaxError("Her aday dalında 1–8 gerekli terim grubu olmalı.")
    clauses = []
    for group in groups:
        if not isinstance(group, list) or not 1 <= len(group) <= 8:
            raise QuerySyntaxError("Her grup 1–8 alternatif terim içermeli.")
        terms = tuple(dict.fromkeys(_valid_model_term(term, analyzer) for term in group))
        clauses.append(f"({' OR '.join(terms)})" if len(terms) > 1 else terms[0])
    return " AND ".join(clauses)

def normalize(text):
    return unicodedata.normalize("NFC", text).replace("’", "'").translate(TURKISH_CASE).lower()


def compile_rules(text, analyzer):
    original = normalize(text)
    remaining = original
    conditions = []
    # Distinguish a document word exclusion from a condition about its subject.
    excluded = [match[1] for match in TEXT_EXCLUSION.finditer(original)]
    remaining = TEXT_EXCLUSION.sub(" ", remaining)
    if NON_MAMMAL.search(remaining):
        conditions.append("Canlının memeli olmaması tür verisi gerektiriyor. Koşul uygulanmadı.")
        remaining = NON_MAMMAL.sub(" ", remaining)
    remaining = INCLUSIVE_NEGATION.sub(r"\1 ve \2", remaining)
    # A standalone subject exclusion is recorded for inspection rather than deleting documents.
    remaining = SUBJECT_EXCLUSION.sub(lambda match: _subject_exclusion(match, conditions), remaining)
    words = WORDS.findall(remaining)
    if NEGATION.intersection(words) or words.count("ne") > 1:
        raise QuerySyntaxError("Olumsuzluğun kapsamı çözülemedi. Açık bir Boole sorgusu veya daha açık bir koşul yaz.")

    remaining = ENERGY_ALTERNATIVES.sub(r"\1 \3 veya \2 \3", remaining)
    branches = [_branch_query(branch, analyzer) for branch in ALTERNATIVES.split(remaining)]
    if not any(branches):
        raise QuerySyntaxError("Olumlu aday terimi bulunamadı. Aradığın konuyu da yaz.")
    if not all(branches):
        raise QuerySyntaxError("Alternatiflerden biri aranabilir bir sözcük içermiyor.")
    if len(branches) > 1:
        positive = "(" + " OR ".join(branches) + ")"
    else:
        positive = branches[0]
    expression = " AND ".join([positive, *(f"NOT {word}" for word in dict.fromkeys(excluded))])
    parse_query(expression, analyzer)
    return IntentPlan(expression, tuple(conditions), _scope_notes(excluded))


def _subject_exclusion(match, conditions):
    conditions.append(f"Konu dışlaması ({match[1]}) alan verisi gerektiriyor. Koşul uygulanmadı.")
    return " "


def _scope_notes(excluded):
    if excluded:
        return ("Sözcük dışlaması dizindeki birleşik başlık ve metin alanında uygulandı.",)
    return ()


def _branch_query(branch, analyzer):
    groups = []
    if TURKEY.search(branch):
        groups.append("Türkiye")
        branch = TURKEY.sub(" ", branch)
    if AQUATIC_CONCEPT.search(branch):
        groups.append(AQUATIC)
        branch = AQUATIC_CONCEPT.sub(" ", branch)
    terms = (word for word in WORDS.findall(branch) if word not in FILLER and len(analyzer.analyze(word)) == 1)
    return " AND ".join([*groups, *dict.fromkeys(terms)])
