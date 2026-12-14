"""Mevcut Boole adayları üzerinde koleksiyon genelinde BM25."""

from bisect import bisect_left
from dataclasses import dataclass
from heapq import heappush, heapreplace
from math import log1p
from time import perf_counter

from .postings import QueryStats
from .query import Expression, Not, Or, Term, parse_query


K1 = 1.2
B = 0.75


@dataclass(frozen=True, slots=True)
class TermContribution:
    term: str
    tf: int
    df: int
    idf: float
    score: float


@dataclass(frozen=True, slots=True)
class ScoreExplanation:
    document_length: int
    length_norm: float
    terms: tuple[TermContribution, ...]


@dataclass(frozen=True, slots=True)
class RankedHit:
    doc_id: int
    score: float | None
    explanation: ScoreExplanation | None = None


@dataclass(frozen=True, slots=True)
class RankedResult:
    count: int
    hits: tuple[RankedHit, ...]
    ranking: str
    candidate_ms: float
    ranking_ms: float
    avgdl: float | None


def _positive_terms(expression: Expression) -> tuple[str, ...]:
    terms = set()
    stack = [(expression, False)]
    while stack:
        node, negated = stack.pop()
        if isinstance(node, Term):
            if not negated:
                terms.add(node.value)
        elif isinstance(node, Not):
            stack.append((node.child, not negated))
        else:
            stack.extend((child, negated) for child in node.children)
    return tuple(sorted(terms))


def _length_norm(length: int, avgdl: float) -> float:
    return 1 - B + B * length / avgdl if avgdl else 1 - B


def _term_score(tf: int, idf: float, norm: float) -> float:
    return idf * tf * (K1 + 1) / (tf + K1 * norm)


def _matching_frequencies(ids, frequencies, candidates):
    if len(candidates) * len(ids).bit_length() < len(ids):
        for doc_id in candidates:
            position = bisect_left(ids, doc_id)
            if position < len(ids) and ids[position] == doc_id:
                yield doc_id, frequencies[position]
    else:
        for doc_id, tf in zip(ids, frequencies, strict=True):
            if doc_id in candidates:
                yield doc_id, tf


def ranking_expression(query, analyzer, *, mode="boolean") -> Expression:
    if mode == "boolean":
        return parse_query(query, analyzer)
    if mode == "text":
        return Or(tuple(Term(term) for term in dict.fromkeys(analyzer.analyze(query))))
    raise ValueError(f"Bilinmeyen arama modu {mode!r}.")


def rank(index, query: str, *, mode="boolean", limit=10, explain=False, stats: QueryStats | None = None) -> RankedResult:
    """Boole adaylarını veya düz metin terimlerinin birleşimini puanla."""
    started = perf_counter()
    expression = ranking_expression(query, index.analyzer, mode=mode)
    parse_ms = (perf_counter() - started) * 1000
    result = rank_expression(index, expression, limit=limit, explain=explain, stats=stats)
    return RankedResult(
        result.count, result.hits, "bm25" if mode == "text" else result.ranking,
        result.candidate_ms + parse_ms, result.ranking_ms, result.avgdl,
    )


def rank_expression(index, expression: Expression, *, limit=10, explain=False, stats: QueryStats | None = None) -> RankedResult:
    """Çözümlenmiş sorgu ağacını yeniden köklemeden yürüt ve puanla."""
    if type(limit) is not int or limit < 0:
        raise ValueError("Sonuç sınırı sıfır veya pozitif bir tamsayı olmalı.")

    started = perf_counter()
    parts = tuple(index._ranking_parts())
    terms = _positive_terms(expression)
    count = 0
    heap = []
    boolean_hits = []
    candidate_ms = 0.0
    avgdl = None
    weights = {}
    trace = stats.trace if stats is not None else None
    ranking_ms = (perf_counter() - started) * 1000 if terms and limit else 0.0

    for part_number, (base, part) in enumerate(parts):
        if trace is not None:
            trace.begin_part(base, part.doc_count, stats)
        started = perf_counter()
        candidates = part.evaluate(expression, stats=stats)
        count += len(candidates)
        candidate_ms += (perf_counter() - started) * 1000
        if trace is not None:
            trace.finish_part(candidates, stats)
        if not candidates or not limit:
            continue
        if not terms:
            remaining = limit - len(boolean_hits)
            boolean_hits.extend(RankedHit(base + doc_id, None) for doc_id in candidates[:remaining])
            continue

        started = perf_counter()
        if avgdl is None:
            total_tokens = sum(shard._length_statistics()[1] for _, shard in parts)
            avgdl = total_tokens / index.doc_count
            for term in terms:
                df = sum(shard._df(term) for _, shard in parts)
                if df:
                    idf = log1p((index.doc_count - df + 0.5) / (df + 0.5))
                    weights[term] = df, idf
            if trace is not None:
                trace.total_tokens = total_tokens
                trace.weights = tuple((term, *weights.get(term, (0, None))) for term in terms)

        lengths, _ = part._length_statistics()
        scores = dict.fromkeys(candidates, 0.0)
        norms = {doc_id: _length_norm(lengths[doc_id - 1], avgdl) for doc_id in scores}
        for term, (_, idf) in weights.items():
            ids, frequencies = part._term_stream(term)
            for doc_id, tf in _matching_frequencies(ids, frequencies, scores):
                scores[doc_id] += _term_score(tf, idf, norms[doc_id])

        heap_size = len(heap)
        replacements = 0
        for doc_id, score in scores.items():
            entry = score, -(base + doc_id), part_number, doc_id
            if len(heap) < limit:
                heappush(heap, entry)
            elif entry > heap[0]:
                heapreplace(heap, entry)
                replacements += 1
        if trace is not None:
            trace.heap_insertions += len(heap) - heap_size
            trace.heap_replacements += replacements
        ranking_ms += (perf_counter() - started) * 1000

    if not terms:
        return RankedResult(count, tuple(boolean_hits), "boolean", candidate_ms, 0.0, None)
    started = perf_counter()
    explanations = _explain(parts, heap, weights, avgdl) if explain and heap else {}
    hits = tuple(
        RankedHit(-global_id, score, explanations.get(-global_id))
        for score, global_id, _, _ in sorted(heap, reverse=True)
    )
    if limit:
        ranking_ms += (perf_counter() - started) * 1000
    return RankedResult(count, hits, "bm25", candidate_ms, ranking_ms, avgdl)


def _explain(parts, heap, weights, avgdl):
    by_part = {}
    for _, _, part_number, doc_id in heap:
        by_part.setdefault(part_number, {})[doc_id] = []
    explanations = {}
    for part_number, contributions in by_part.items():
        base, part = parts[part_number]
        lengths, _ = part._length_statistics()
        norms = {doc_id: _length_norm(lengths[doc_id - 1], avgdl) for doc_id in contributions}
        for term, (df, idf) in weights.items():
            ids, frequencies = part._term_stream(term)
            for doc_id, tf in _matching_frequencies(ids, frequencies, contributions):
                contribution = TermContribution(term, tf, df, idf, _term_score(tf, idf, norms[doc_id]))
                contributions[doc_id].append(contribution)
        for doc_id, terms in contributions.items():
            explanations[base + doc_id] = ScoreExplanation(lengths[doc_id - 1], norms[doc_id], tuple(terms))
    return explanations
