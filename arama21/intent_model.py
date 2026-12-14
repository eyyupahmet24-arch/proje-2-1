"""Yerel ve bulut modellerine aynı Türkçe sorgu planı sözleşmesini uygula."""

import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import isfinite
from random import uniform
from time import perf_counter, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .intent import (
    ALTERNATIVES, FILLER, INCLUSIVE_NEGATION, NEGATION, SUBJECT_EXCLUSION, TEXT_EXCLUSION, compile_plan, normalize,
)
from .query import And, Not, Or, QuerySyntaxError, Term, parse_query
from .text import WORD_PATTERN, WORDS


GATEWAY_URL = "https://ai-gateway.vercel.sh/v1/chat/completions"
QWEN4_MODEL = "alibaba/qwen4-35b-a3b"


COMPACT_PROMPT = """Türkçe arama isteğini JSON'a çevir. b: OR dalları, her dal AND grupları, grup içindeki sözcükler OR. Yalnız aranan sözcükleri yaz; açıklama ve talimatı at. Ortak koşulu dallara uygula. x: metinde geçmesi yasak sözcükler. u: konu/tür dışlamasını girdiden kopyala (X hariç/olmayan). Örnek: “A veya B geçsin, metninde C geçmesin” → {"b":[[["A","B"]]],"x":["C"],"u":[]}. Her terim tek sözcük."""
EXAMPLES_PROMPT = """Türkçe Vikipedi arama planı üret. Aranan kelimeleri cümledeki yazımıyla al. Yönerge ve bağlamı at. b: OR dalları; bir dalda gruplar AND, bir grubun kelimeleri OR. x: metinde geçmesi yasak kelime. u: konu dışlamasının özgün ifadesi.
tarih ve (müzik veya dans) → {"b":[[["tarih"],["müzik","dans"]]],"x":[],"u":[]}
(cam ve sanat) veya (metal ve sanayi) → {"b":[[["cam"],["sanat"]],[["metal"],["sanayi"]]],"x":[],"u":[]}
resim veya heykel, metninde müze geçmeyen → {"b":[[["resim","heykel"]]],"x":["müze"],"u":[]}
beton hariç yapı ve ahşap → {"b":[[["yapı"],["ahşap"]]],"x":[],"u":["beton hariç"]}"""
BOOLEAN_PROMPT = """Uzun Türkçe isteğin arama koşulunu çıkar. JSON q alanında AND, OR ve parantezlerle Boole sorgusu yaz. Sözcükleri girdideki yazımıyla koru; ödev, kaynak, makale ve diğer bağlam sözcüklerini arama. Ortak koşulu unutma. x: yalnızca metinde geçmesi açıkça yasak sözcük. u: konu dışlamasını aynen kopyala. x ve u boşsa [] yaz. q içinde NOT kullanma.
“tarih de geçsin, müzik veya dans yeterli” → {"q":"tarih AND (müzik OR dans)","x":[],"u":[]}
“ya cam ve sanat ya da metal ve sanayi” → {"q":"(cam AND sanat) OR (metal AND sanayi)","x":[],"u":[]}
“resim veya heykel, metninde müze geçmeyen” → {"q":"resim OR heykel","x":["müze"],"u":[]}
“beton hariç yapı ve ahşap” → {"q":"yapı AND ahşap","x":[],"u":["beton hariç"]}"""
GUARDED_BOOLEAN_PROMPT = BOOLEAN_PROMPT + """
“üzerine kaynaklar arıyorum” ve “hakkında makale ara” ifadelerindeki belge türü arama terimi değildir.
“Pers hariç Roma ve imparatorluk üzerine kaynaklar arıyorum” → {"q":"Roma AND imparatorluk","x":[],"u":["Pers hariç"]}
“Hem güneş hem rüzgâr enerjisini işleyen, metninde petrol geçmeyen makaleler” → {"q":"güneş AND rüzgâr AND enerji","x":["petrol"],"u":[]}"""
RETRY_BOOLEAN_PROMPT = """Kullanıcının Türkçe Vikipedi arama isteğini JSON'a çevir. Yalnız bu istekte bulunan arama konusu sözcüklerini q alanına yaz. Konu birden fazla sözcükten oluşuyorsa sözcükleri koru ve AND, OR ile parantezleri açıkça yaz. q içinde NOT kullanma. x yalnız kullanıcı metinde geçmesini yasakladığı sözcükleri içersin. Coğrafya, konu veya tür dışlamasında yalnız dışlama ifadesini girdiden aynen kopyalayıp u alanına yaz. Bu dışlamaları ve 'dünyada' gibi kapsam ifadelerini q alanına koyma. Kullanılmayan x ve u alanları [] olsun. Yalnız q, x ve u alanlı bir JSON nesnesi döndür."""
HYBRID_PROMPT = """Uzun Türkçe cümleden yalnız aranan sözcükleri çıkar. q alanında AND, OR ve parantezlerle bir Boole sorgusu kur. Girdideki yazımı koru, çalışma ve belge gibi bağlamı at. x ve u daima []. Örnekler: “tarih de geçsin, müzik veya dans yeterli” → "tarih AND (müzik OR dans)"; “ya cam ve sanat ya da metal ve sanayi” → "(cam AND sanat) OR (metal AND sanayi)"; “resim veya heykel” → "resim OR heykel"; “yapı ve ahşap” → "yapı AND ahşap"."""
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "branches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"required_groups": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}},
                "required": ["required_groups"],
                "additionalProperties": False,
            },
        },
        "text_exclusions": {"type": "array", "items": {"type": "string"}},
        "unapplied_conditions": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["branches", "text_exclusions", "unapplied_conditions"],
    "additionalProperties": False,
}
STRING_ARRAY = {"type": "array", "items": {"type": "string"}}
COMPACT_SCHEMA = {
    "type": "object",
    "properties": {
        "b": {"type": "array", "items": {"type": "array", "items": STRING_ARRAY}},
        "x": STRING_ARRAY,
        "u": STRING_ARRAY,
    },
    "required": ["b", "x", "u"],
    "additionalProperties": False,
}
BOOLEAN_SCHEMA = {
    "type": "object",
    "properties": {"q": {"type": "string"}, "x": STRING_ARRAY, "u": STRING_ARRAY},
    "required": ["q", "x", "u"],
    "additionalProperties": False,
}
PLAN_PROMPT = """
Türkçe cümleyi Vikipedi için bir Boole aday planına çevir.
branches içindeki dallar OR ile birleşir. Bir dalda required_groups içindeki gruplar AND,
her grubun içindeki sözcükler OR ile birleşir. Basit sorgu için bir dal kullan.
Tek sözcük kullan, operatör ve başka noktalama yazma. Açık terimleri koru. Sadece bilinen biçimleri ekle.
“metninde X geçmeyen” veya “içeriğinde X sözcüğü geçmeyen” ise X'i text_exclusions içine yaz.
Konu, tür, yer dağılımı gibi uygulanamayan dışlamaları sözcük dışlamasına çevirme.
Olumsuz konu ifadesini girdiden aynen alıp unapplied_conditions içine yaz.
“Sadece X değil, Y de” ifadesi iki konuyu içerir ve dışlama değildir.
“Türkiye'deki memeli olmayan su canlıları” için örnek çıktı:
{"branches":[{"required_groups":[["Türkiye"],["sucul","balık","amfibi","kabuklu","yumuşakça"]]}],"text_exclusions":[],"unapplied_conditions":["memeli olmayan"]}
Yalnızca JSON nesnesi üret.
""".strip()


def request_plan(text, *, port=None, gateway_key=None, timeout=45, prompt=PLAN_PROMPT, max_tokens=240,
                 compact=False, boolean=False):
    if (port is None) == (not gateway_key):
        raise ValueError("Bir yerel model portu veya AI Gateway erişimi gerekli.")
    schema = BOOLEAN_SCHEMA if boolean else COMPACT_SCHEMA if compact else PLAN_SCHEMA
    body = {
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": text},
        ],
        "response_format": {"type": "json_schema", "json_schema": {"name": "query_plan", "strict": True, "schema": schema}},
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    headers = {"Content-Type": "application/json"}
    if gateway_key:
        endpoint = GATEWAY_URL
        headers["Authorization"] = f"Bearer {gateway_key}"
        body["model"] = QWEN4_MODEL
        body["reasoning"] = {"effort": "none"}
    else:
        endpoint = f"http://127.0.0.1:{port}/v1/chat/completions"
        body.update(chat_template_kwargs={"enable_thinking": False}, repeat_penalty=1.06, seed=21, cache_prompt=True)
    encoded = json.dumps(body, ensure_ascii=False).encode()
    request = Request(endpoint, encoded, headers)
    wait_seconds = 0.0
    retries = 0
    while True:
        try:
            with urlopen(request, timeout=timeout) as response:
                result = json.load(response)
            break
        except HTTPError as exc:
            if not gateway_key:
                raise
            if exc.code != 429 or retries >= 6:
                raise GatewayRequestError(exc.code) from None
            delay = retry_delay(exc.headers.get("Retry-After"), retries)
            if wait_seconds + delay > 180:
                raise GatewayRequestError(exc.code) from None
            started = perf_counter()
            sleep(delay)
            wait_seconds += perf_counter() - started
            retries += 1
    choice = result["choices"][0]
    usage = result.get("usage") or {}
    if retries:
        usage.update(gateway_retries=retries, gateway_wait_seconds=wait_seconds)
    return choice["message"]["content"], usage, choice.get("finish_reason")


def retry_delay(retry_after, retries):
    if retry_after:
        try:
            seconds = float(retry_after)
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(retry_after)
                seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                seconds = -1
        if isfinite(seconds) and seconds >= 0:
            return max(1, seconds) + uniform(0, 1)
    return min(60, 2 ** (retries + 1)) + uniform(0, 1)


class GatewayRequestError(RuntimeError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"Vercel AI Gateway HTTP {status}. Erişim, ücretsiz kredi veya istek sınırını kontrol et.")


def model_plan(text, analyzer, *, port, timeout=45):
    content, _, _ = request_plan(text, port=port, timeout=timeout)
    return compile_plan(json.loads(content), text, analyzer)


def unpack_plan(content, *, compact):
    payload = json.loads(content)
    if compact and isinstance(payload, dict) and payload.keys() == {"b", "x", "u"} and isinstance(payload["b"], list):
        return {
            "branches": [{"required_groups": groups} for groups in payload["b"]],
            "text_exclusions": payload["x"],
            "unapplied_conditions": payload["u"],
        }
    return payload


class _SurfaceAnalyzer:
    @staticmethod
    def analyze(term):
        return [term]


def _boolean_payload(content):
    payload = json.loads(content)
    if not isinstance(payload, dict) or payload.keys() != {"q", "x", "u"}:
        raise QuerySyntaxError("Boole model yanıtının alanları geçersiz.")
    query = payload["q"]
    if not isinstance(query, str) or not 0 < len(query) <= 768:
        raise QuerySyntaxError("Modelin Boole ifadesi boş veya çok uzun.")
    return payload


def compile_boolean_response(content, text, analyzer, *, constraints=None):
    payload = _boolean_payload(content)

    def branches(node):
        if isinstance(node, Term):
            return [[[node.value]]]
        if isinstance(node, Or):
            return [branch for child in node.children for branch in branches(child)]
        if isinstance(node, And):
            output = [[]]
            for child in node.children:
                if isinstance(child, Or) and all(isinstance(term, Term) for term in child.children):
                    decoded = [[[term.value for term in child.children]]]
                else:
                    decoded = branches(child)
                if len(output) * len(decoded) > 4:
                    raise QuerySyntaxError("Modelin Boole ifadesinde çok fazla dal var.")
                output = [left + right for left in output for right in decoded]
            return output
        raise QuerySyntaxError("Model sözcük dışlamasını x alanına yazmalı.")

    # Parse surface forms first so the index analyzer is only applied once.
    positive = branches(parse_query(payload["q"], _SurfaceAnalyzer()))
    if constraints is not None:
        if payload["x"] != [] or payload["u"] != []:
            raise QuerySyntaxError("Model, uygulamaya ait dışlama alanlarını değiştirdi.")
        payload["x"], payload["u"] = constraints
    plan = {"branches": [{"required_groups": groups} for groups in positive],
            "text_exclusions": payload["x"], "unapplied_conditions": payload["u"]}
    return compile_plan(plan, text, analyzer)


def recover_explicit_exclusion(content, text, analyzer):
    """Move top-level NOT terms into the validated text filter, preserving Boolean scope."""
    payload = _boolean_payload(content)
    expression = parse_query(payload["q"], _SurfaceAnalyzer())
    if payload["x"] != []:
        raise QuerySyntaxError("Model yanıtı güvenle düzeltilebilen dışlama biçiminde değil.")
    payload["q"], payload["x"] = _split_top_level_exclusions(expression)
    return compile_boolean_response(json.dumps(payload, ensure_ascii=False), text, analyzer)


def _split_top_level_exclusions(expression):
    if not isinstance(expression, And):
        raise QuerySyntaxError("Dışlama, olumlu sorguyla aynı üst düzey AND içinde olmalı.")
    positive = []
    excludes = []
    for child in expression.children:
        if isinstance(child, Not) and isinstance(child.child, Term):
            excludes.append(child.child.value)
        else:
            positive.append(child)
    if not excludes or not positive:
        raise QuerySyntaxError("Üst düzey sözcük dışlaması ve olumlu sorgu gerekli.")
    return " AND ".join(_positive_expression(child) for child in positive), excludes


def _positive_expression(node):
    if isinstance(node, Term):
        return node.value
    if isinstance(node, (And, Or)):
        operator = " AND " if isinstance(node, And) else " OR "
        return "(" + operator.join(_positive_expression(child) for child in node.children) + ")"
    raise QuerySyntaxError("İç içe dışlama otomatik düzeltilemez.")


def _recover_subject_exclusion(content, text, analyzer):
    payload = _boolean_payload(content)
    if payload["u"] != [] or not isinstance(payload["x"], list):
        raise QuerySyntaxError("Modelin konu koşullarını güvenle tamamlamak mümkün değil.")
    surface = INCLUSIVE_NEGATION.sub(r"\1 ve \2", normalize(text))
    if re.search(r"\b(?:metninde|metinde|içeriğinde|içerikte|başlığında|başlıkta|kelimesi|sözcüğü)\b", surface):
        raise QuerySyntaxError("Konu ve metin alanının kapsamı güvenle ayrılamadı.")
    matches = list(SUBJECT_EXCLUSION.finditer(surface))
    if len(matches) != 1:
        raise QuerySyntaxError("Tek ve açık bir konu dışlaması bulunamadı.")
    subject = matches[0]
    expression = parse_query(payload["q"], _SurfaceAnalyzer())
    exclusions = payload["x"]
    if not exclusions and isinstance(expression, And) and any(isinstance(child, Not) for child in expression.children):
        payload["q"], exclusions = _split_top_level_exclusions(expression)
    if exclusions and (len(exclusions) != 1 or not isinstance(exclusions[0], str) or normalize(exclusions[0]) != subject[1]):
        raise QuerySyntaxError("Model dışlaması girdideki konu ile birebir uyuşmuyor.")
    # Do not silently keep a term the model has also used positively.
    subject_terms = set(analyzer.analyze(subject[1]))
    if subject_terms.intersection(analyzer.analyze(payload["q"])):
        raise QuerySyntaxError("Model dışlanan konuyu olumlu terim olarak da kullanıyor.")
    payload["x"] = []
    payload["u"] = [subject[0]]
    return compile_boolean_response(json.dumps(payload, ensure_ascii=False), text, analyzer)


def compile_model_response(content, text, analyzer, *, finish=None, python_assist=False):
    """Compile the model's answer and optionally recover a grounded exclusion."""
    if finish == "length" or not isinstance(content, str):
        raise QuerySyntaxError("Qwen yanıtı boş veya yarım kaldı.")
    surface = normalize(text)
    for match in TEXT_EXCLUSION.finditer(surface):
        if re.search(r"\b(?:veya|ya da|yahut)\s*$", surface[:match.start()]):
            raise QuerySyntaxError("Yalnız bir dala ait sözcük dışlaması bu model biçiminde yürütülemez.")
    try:
        plan = compile_boolean_response(content, text, analyzer)
    except QuerySyntaxError:
        if not python_assist:
            raise
        for recover, label in ((recover_explicit_exclusion, "sözcük-dışlaması"),
                               (_recover_subject_exclusion, "konu-koşulu")):
            try:
                plan = recover(content, text, analyzer)
                verify_model_topics(plan, text, analyzer)
            except QuerySyntaxError:
                continue
            return plan, label
        raise
    verify_model_topics(plan, text, analyzer)
    return plan, None


def verify_model_topics(plan, text, analyzer):
    original_terms = set(analyzer.analyze(text))
    pending = [parse_query(plan.query, analyzer)]
    while pending:
        node = pending.pop()
        if isinstance(node, Term) and node.value in original_terms:
            return
        pending.extend(getattr(node, "children", ()))
    raise QuerySyntaxError("Modelin olumlu arama terimleri yazdığın cümleyle eşleşmiyor.")


_EXPLICIT_REQUIRED = re.compile(rf"\b({WORD_PATTERN})\s+(?:sözcüğünün|kelimesinin)\s+(?:(?:de|da)\s+)?geçtiği\b")
_EXPLICIT_ALTERNATIVES = re.compile(
    rf"\b({WORD_PATTERN})\s+(?:veya|ya da)\s+({WORD_PATTERN})\s+"
    r"(?:sözcüğünü içeren|sözcüğünden en az birini içeren)\b"
)
_MARKED_CRITERIA = re.compile(
    r"\b(?:şu koşulu aramada kullan|arama ölçütü olarak şunu kullan|"
    r"şu koşula uyan (?:makaleleri|belgeleri|kaynakları) bulmanı istiyorum)\s*[:,]\s*([^.!?]+)"
)
_RESULT_NOUN = re.compile(r"\b(içeren|geçen|geçtiği|işleyen)\s+(?:makaleler|belgeler|kaynaklar)(?:i|ı)?\b")
_REQUESTED_DOCUMENTS = re.compile(
    r"\b(üzerine|hakkında|ile ilgili)\s+(?:makale(?:leri?)?|belge(?:leri?)?|kaynak(?:ları?)?)\s+"
    r"(?:ara|arıyorum|bul|istiyorum|göster|listele)\b"
)
_INTRODUCTION_TERMS = "ödev kaynak makale belge rapor araştırma çalışma"
_BOTH = re.compile(
    rf"\bhem\s+({WORD_PATTERN})\s+hem\s+({WORD_PATTERN})(?:\s+(enerji(?:si(?:ni|nin|ne)?)?))?"
    r"(?=\s+(?:geçen|geçsin|işleyen|işlesin|içeren|içersin|yer alsın)\b|\s*[.!?]?\s*$)"
)
_BOTH_DOCUMENT_TERMS = re.compile(
    rf"\b(?:sadece|yalnızca)\s+({WORD_PATTERN})\s+değil,?\s+({WORD_PATTERN})\s+(?:de|da)\b"
)
_DOCUMENT_SCOPE = re.compile(r"\b(?:her makalede|her belgede|aynı makalede|aynı belgede|bir makalede|bir belgede)\b")
_DISTINCT_BRANCHES = re.compile(r"\bya\b.+\bya da\b")
_UNRESOLVED_NEGATION = re.compile(r"\b(?:geçmesin|içermesin|olmasın|istemiyorum|istemem|değil)\b")
_WORLD_SCOPE = re.compile(r"\b(türkiye\s+(?:hariç|harici|dışında))\s+dünyada\b")
_ENERGY_FORMS = ("enerji", "enerjisi", "enerjisini", "enerjisinin", "enerjisine")


def _positive_terms(node, *, required):
    if isinstance(node, Term):
        return {node.value}
    if isinstance(node, Not):
        return set()
    children = [_positive_terms(child, required=required) for child in node.children]
    if required and isinstance(node, Or):
        return set.intersection(*children)
    return set.union(*children)


def verify_grounded_model_plan(plan, text, analyzer):
    """Reject unsupported or explicitly incomplete Boolean plans before searching."""
    surface = TEXT_EXCLUSION.sub(" ", normalize(text))
    positive = _positive_model_text(surface)
    if _UNRESOLVED_NEGATION.search(positive):
        raise QuerySyntaxError("Olumsuz koşulun kapsamı doğrulanamadı. Dışlamayı daha açık yaz.")
    for condition in plan.conditions:
        clause = INCLUSIVE_NEGATION.sub(r"\1 ve \2", normalize(condition))
        if not SUBJECT_EXCLUSION.search(clause) and not NEGATION.intersection(WORDS.findall(clause)):
            raise QuerySyntaxError("Model olumlu bir isteği dışlama alanına koydu.")

    expression = parse_query(plan.query, _SurfaceAnalyzer())
    source_terms = set(analyzer.analyze(_REQUESTED_DOCUMENTS.sub(r"\1", positive)))
    marked = _MARKED_CRITERIA.search(positive)
    if marked:
        criteria = _RESULT_NOUN.sub(r"\1", marked[1])
        context_terms = set(analyzer.analyze(_INTRODUCTION_TERMS)) - set(analyzer.analyze(criteria))
        source_terms.difference_update(context_terms)
    requirements = []
    if not _DISTINCT_BRANCHES.search(positive):
        requirements.extend((match[1], (match[1],)) for match in _EXPLICIT_REQUIRED.finditer(positive)
                            if not ALTERNATIVES.search(positive, 0, match.start()))
    if not ALTERNATIVES.search(positive):
        for match in _BOTH.finditer(positive):
            requirements.extend((match[i], (match[i],)) for i in (1, 2))
            if match[3]:
                requirements.append(("enerji", _ENERGY_FORMS))
                source_terms.update(analyzer.analyze(" ".join(_ENERGY_FORMS)))
        if _DOCUMENT_SCOPE.search(surface):
            for match in _BOTH_DOCUMENT_TERMS.finditer(surface):
                requirements.extend((match[i], (match[i],)) for i in (1, 2))

    ungrounded = sorted(term for term in _positive_terms(expression, required=False)
                        if not source_terms.intersection(analyzer.analyze(term)))
    if ungrounded:
        raise QuerySyntaxError(f"Cümlenin aranacak kısmında dayanağı olmayan terimler: {', '.join(ungrounded)}.")

    normalized_expression = parse_query(plan.query, analyzer)
    required_terms = _positive_terms(normalized_expression, required=True)
    missing = list(dict.fromkeys(name for name, variants in requirements
                                 if not required_terms.intersection(analyzer.analyze(" ".join(variants)))))
    if missing:
        raise QuerySyntaxError(f"Model açık zorunlu koşulu bütün alternatiflerde korumadı: {', '.join(missing)}.")
    for match in _EXPLICIT_ALTERNATIVES.finditer(positive):
        left, right = (set(analyzer.analyze(match[i])) for i in (1, 2))
        if left and right and left.isdisjoint(right) and left & required_terms and right & required_terms:
            raise QuerySyntaxError(f"Model açık alternatifi iki zorunlu terime çevirdi: {match[1]} veya {match[2]}.")


def _positive_model_text(surface):
    scoped = _WORLD_SCOPE.sub(r"\1", surface)
    return SUBJECT_EXCLUSION.sub(" ", INCLUSIVE_NEGATION.sub(r"\1 ve \2", scoped))


def _two_word_topic(surface):
    core = _REQUESTED_DOCUMENTS.sub(" ", _positive_model_text(surface)).strip(" .!?\t")
    words = core.split()
    if len(words) != 2 or any(not WORDS.fullmatch(word) for word in words):
        return None
    if set(words).intersection(FILLER | NEGATION | {"ve", "veya", "ya", "da", "de", "and", "or", "not"}):
        return None
    return words


def compile_grounded_model_response(content, text, analyzer, *, finish=None):
    """Accept a two-word topic without its operator only if the full core agrees."""
    joined_pair = False
    if isinstance(content, str) and finish != "length":
        payload = _boolean_payload(content)
        phrase = payload["q"].strip()
        if phrase.startswith("(") and phrase.endswith(")"):
            phrase = phrase[1:-1].strip()
        if (phrase[:1], phrase[-1:]) in {('"', '"'), ("“", "”")}:
            phrase = phrase[1:-1].strip()
        words = phrase.split()
        if len(words) == 2 and all(WORDS.fullmatch(word) and word not in {"AND", "OR", "NOT"} for word in words):
            source = normalize(text)
            surface = TEXT_EXCLUSION.sub(" ", source)
            if _two_word_topic(surface) == [normalize(word) for word in words]:
                payload["q"] = " AND ".join(words)
                subjects = list(SUBJECT_EXCLUSION.finditer(surface))
                if len(subjects) == 1 and isinstance(payload["u"], list) and len(payload["u"]) == 1:
                    raw_condition = payload["u"][0]
                    condition = normalize(raw_condition) if isinstance(raw_condition, str) else ""
                    if condition in source and subjects[0][0] in condition:
                        payload["u"] = [subjects[0][0]]
                content = json.dumps(payload, ensure_ascii=False)
                joined_pair = True
    plan, repair = compile_model_response(content, text, analyzer, finish=finish, python_assist=True)
    verify_grounded_model_plan(plan, text, analyzer)
    return plan, repair or ("iki-sözcüklü-konu" if joined_pair else None)


def compile_short_explicit_query(text, analyzer):
    """Recover only a two-word topic and one directly recognized exclusion."""
    source = normalize(text)
    _, (exclusions, subjects) = extract_constraints(source)
    if len(exclusions) + len(subjects) != 1:
        return None
    # The candidate core is derived from the original so geographic scope stays out.
    topic = _two_word_topic(TEXT_EXCLUSION.sub(" ", source))
    if topic is None:
        return None
    payload = {"q": " AND ".join(topic), "x": exclusions, "u": subjects}
    plan = compile_boolean_response(json.dumps(payload, ensure_ascii=False), text, analyzer)
    verify_grounded_model_plan(plan, text, analyzer)
    return plan


def extract_constraints(text):
    surface = normalize(text)
    excludes = [match[1] for match in TEXT_EXCLUSION.finditer(surface)]
    remaining = TEXT_EXCLUSION.sub(" ", surface)
    remaining = INCLUSIVE_NEGATION.sub(r"\1 ve \2", remaining)
    conditions = [match[0] for match in SUBJECT_EXCLUSION.finditer(remaining)]
    remaining = SUBJECT_EXCLUSION.sub(" ", remaining)
    return " ".join(remaining.split()), (list(dict.fromkeys(excludes)), list(dict.fromkeys(conditions)))
