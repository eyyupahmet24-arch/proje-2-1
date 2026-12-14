"""Bellek içi ters dizin ve ortak Boole sorgu yürütücüsü."""

from abc import ABC, abstractmethod
from array import array
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .postings import QueryStats, difference, intersect, union
from .query import And, Expression, Not, Or, Term, parse_query
from .text import TextAnalyzer


@dataclass(frozen=True, slots=True)
class Document:
    title: str
    text: str
    source_page_id: int | None = None
    source_revision_id: int | None = None


class BooleanIndex(ABC):
    analyzer: TextAnalyzer

    @property
    @abstractmethod
    def doc_count(self) -> int: ...

    @abstractmethod
    def _doc_ids(self, normalized_term: str) -> Sequence[int]: ...

    @abstractmethod
    def _df(self, normalized_term: str) -> int: ...

    def postings(self, term: str) -> tuple[int, ...]:
        terms = self.analyzer.analyze(term)
        if len(terms) != 1:
            return ()
        return tuple(self._doc_ids(terms[0]))

    def search(self, query: str, *, stats: QueryStats | None = None) -> list[int]:
        return list(self.evaluate(parse_query(query, self.analyzer), stats=stats))

    def evaluate(self, node: Expression, *, stats: QueryStats | None = None) -> Sequence[int]:
        trace = stats.trace if stats is not None else None
        if isinstance(node, Term):
            result = self._query_doc_ids(node.value, stats)
            if trace is not None:
                trace.record("TERİM", result, term=node.value)
            return result
        if isinstance(node, Not):
            left = range(1, self.doc_count + 1)
            right = self.evaluate(node.child, stats=stats)
            result = difference(left, right)
            if trace is not None:
                trace.record("NOT", result, left, right)
            return result
        if isinstance(node, And):
            # Basit terimleri df sırasıyla işlemek ara sonuçları küçük tutabilir.
            children = sorted(
                node.children, key=lambda child: (isinstance(child, Not), self._estimated_size(child))
            )
            if trace is not None:
                trace.record_order(children, [self._estimated_size(child) for child in children])
            result = self.evaluate(children[0], stats=stats)
            for position, child in enumerate(children[1:], 1):
                if not result:
                    if trace is not None:
                        trace.record("ERKEN BİTİŞ", (), skipped_operands=len(children) - position)
                    break
                exclude = isinstance(child, Not)
                operand = child.child if exclude else child
                if isinstance(operand, Term):
                    result = self._filter_term(result, operand.value, exclude=exclude, stats=stats)
                else:
                    operation = difference if exclude else intersect
                    left, right = result, self.evaluate(operand, stats=stats)
                    result = operation(left, right)
                    if trace is not None:
                        trace.record("AND NOT" if exclude else "AND", result, left, right)
            return result
        if isinstance(node, Or):
            result: list[int] = []
            for child in node.children:
                left, right = result, self.evaluate(child, stats=stats)
                result = union(left, right)
                if trace is not None:
                    trace.record("OR", result, left, right)
            return result
        raise TypeError(f"Bilinmeyen sorgu düğümü {type(node)!r}.")

    def _query_doc_ids(self, term: str, stats: QueryStats | None) -> Sequence[int]:
        ids = self._doc_ids(term)
        if stats is not None:
            stats.decoded_ids += len(ids)
        return ids

    def _filter_term(self, left, term, *, exclude, stats):
        operation = difference if exclude else intersect
        right = self._query_doc_ids(term, stats)
        result = operation(left, right)
        if stats is not None and stats.trace is not None:
            stats.trace.record("AND NOT" if exclude else "AND", result, left, right, term=term)
        return result

    def _estimated_size(self, node: Expression) -> int:
        if isinstance(node, Term):
            return self._df(node.value)
        return self.doc_count

    def _ranking_parts(self):
        yield 0, self


class InvertedIndex(BooleanIndex):
    def __init__(self, analyzer: TextAnalyzer):
        self.analyzer = analyzer
        self._documents: list[Document] = []
        self._lengths = array("I")
        self._token_count = 0
        self._postings: dict[str, tuple[array, array]] = {}

    @property
    def doc_count(self) -> int:
        return len(self._documents)

    def add(self, document: Document) -> int:
        terms = Counter(self.analyzer.analyze(f"{document.title}\n{document.text}"))
        self._documents.append(document)
        length = sum(terms.values())
        self._lengths.append(length)
        self._token_count += length
        doc_id = self.doc_count
        for term, frequency in terms.items():
            streams = self._postings.get(term)
            if streams is None:
                streams = self._postings[term] = (array("I"), array("I"))
            streams[0].append(doc_id)
            streams[1].append(frequency)
        return doc_id

    def extend(self, documents: Iterable[Document]) -> None:
        for document in documents:
            self.add(document)

    def document(self, doc_id: int) -> Document:
        self._check_doc_id(doc_id)
        return self._documents[doc_id - 1]

    def document_length(self, doc_id: int) -> int:
        self._check_doc_id(doc_id)
        return self._lengths[doc_id - 1]

    def term_streams(self):
        for term in sorted(self._postings):
            doc_ids, frequencies = self._postings[term]
            yield term, doc_ids, frequencies

    def _check_doc_id(self, doc_id: int) -> None:
        if not 1 <= doc_id <= self.doc_count:
            raise KeyError(doc_id)

    def _doc_ids(self, normalized_term: str) -> Sequence[int]:
        streams = self._postings.get(normalized_term)
        return streams[0] if streams is not None else ()

    def _df(self, normalized_term: str) -> int:
        return len(self._doc_ids(normalized_term))

    def _term_stream(self, normalized_term: str) -> tuple[Sequence[int], Sequence[int]]:
        return self._postings.get(normalized_term, ((), ()))

    def _length_statistics(self) -> tuple[Sequence[int], int]:
        return self._lengths, self._token_count
