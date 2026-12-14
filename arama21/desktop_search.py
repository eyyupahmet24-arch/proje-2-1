"""Masaüstü sorgusunun hazırlanması ve canlı yürütmeye ait veriler."""

from dataclasses import dataclass
from time import perf_counter
from unicodedata import normalize

from .index import Document
from .intent import compile_rules
from .query import And, Expression, LEXER, Not, Term
from .query_trace import TracedQueryStats
from .ranking import RankedHit, RankedResult, rank_expression, ranking_expression
from .text import WORDS


LIMITS = (20, 50, 100, 200)
OPERATORS = {"AND", "OR", "NOT"}


@dataclass(frozen=True, slots=True)
class TokenAnalysis:
    input: str
    normalized: str
    output: str
    treatment: str


@dataclass(frozen=True, slots=True)
class SearchRun:
    input: str
    query: str
    mode: str
    tokens: tuple[TokenAnalysis, ...]
    expression: Expression
    notes: tuple[str, ...]
    preparation_ms: float
    collection_size: int
    limit: int
    stats: TracedQueryStats
    ranked: RankedResult
    documents: tuple[tuple[RankedHit, Document], ...]


def format_count(value):
    return f"{value:,}".replace(",", ".")


def describe_expression(node):
    if isinstance(node, Term):
        return f"«{node.value}» terimini içeren belgeler"
    if isinstance(node, Not):
        return f"Koleksiyondan şu küme çıkarılır: ({describe_expression(node.child)})"
    if not node.children:
        return "Aranabilir terim kalmadı. Aday kümesi boş."
    if len(node.children) == 1:
        return describe_expression(node.children[0])
    operation = "Kesişim" if isinstance(node, And) else "Birleşim"
    return f"{operation} [" + " · ".join(map(describe_expression, node.children)) + "]"


def analyze_tokens(query, analyzer, *, boolean):
    query = normalize("NFC", query)
    tokens = (token for token in LEXER.findall(query) if not token.isspace()) if boolean else WORDS.findall(query)
    for token in tokens:
        if boolean and token in OPERATORS | {"(", ")"}:
            yield TokenAnalysis(token, token, token, "Operatör" if token in OPERATORS else "Grup")
            continue
        normalized = analyzer.normalize(token)
        terms = analyzer.analyze(token)
        if normalized in analyzer.stop_words:
            treatment = "Durak sözcük çıkarıldı"
        elif not terms:
            treatment = "Aranabilir terim kalmadı"
        elif analyzer.protected_province(normalized):
            treatment = "İl adı korundu"
        elif terms[0] != normalized:
            treatment = "Snowball kökleme"
        else:
            treatment = "Dizin terimi"
        yield TokenAnalysis(token, normalized, " ".join(terms) or "∅", treatment)


def search(index, text, mode, limit=LIMITS[0]):
    text = text.strip()
    if not text:
        raise ValueError("Aramak istediğin sözcükleri gir.")

    start = perf_counter()
    analyzer = index.analyzer
    plan = compile_rules(text, analyzer) if mode == "rules" else None
    query = plan.query if plan else text
    if mode == "auto":
        mode = "boolean" if OPERATORS.intersection(LEXER.findall(query)) else "text"
    expression = ranking_expression(query, analyzer, mode="boolean" if plan else mode)
    tokens = tuple(analyze_tokens(query, analyzer, boolean=mode != "text"))
    preparation_ms = (perf_counter() - start) * 1000
    stats = TracedQueryStats()
    ranked = rank_expression(index, expression, limit=limit, explain=True, stats=stats)
    documents = tuple((hit, index.document(hit.doc_id)) for hit in ranked.hits)
    notes = (*plan.conditions, *plan.notes) if plan else ()
    return SearchRun(text, query, mode, tokens, expression, notes, preparation_ms,
                     index.doc_count, limit, stats, ranked, documents)
