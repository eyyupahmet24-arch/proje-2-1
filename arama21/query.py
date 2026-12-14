"""Açık operatörlü Boole sözdizimi. Öncelik NOT, AND, OR."""

from dataclasses import dataclass
import re
import unicodedata

from .text import WORD_PATTERN, TextAnalyzer


LEXER = re.compile(rf"\s+|[()]|{WORD_PATTERN}|.")


class QuerySyntaxError(ValueError):
    """Arama ifadesi geçerli bir Boole sorgusu olmadığında üretilir."""


@dataclass(frozen=True, slots=True)
class Term:
    value: str


@dataclass(frozen=True, slots=True)
class Not:
    child: "Expression"


@dataclass(frozen=True, slots=True)
class And:
    children: tuple["Expression", ...]


@dataclass(frozen=True, slots=True)
class Or:
    children: tuple["Expression", ...]


Expression = Term | Not | And | Or


class _Parser:
    def __init__(self, text: str, analyzer: TextAnalyzer):
        normalized = unicodedata.normalize("NFC", text)
        self.tokens = iter(token for token in LEXER.findall(normalized) if not token.isspace())
        self.current = next(self.tokens, None)
        self.analyzer = analyzer

    def _take(self) -> str | None:
        token = self.current
        self.current = next(self.tokens, None)
        return token

    def parse(self) -> Expression:
        node = self._or()
        if self.current is not None:
            raise QuerySyntaxError(f"Beklenmeyen ifade {self.current!r}. AND, OR veya bir kapanış kontrol edin.")
        return node

    def _or(self) -> Expression:
        children = [self._and()]
        while self.current == "OR":
            self._take()
            children.append(self._and())
        return Or(tuple(children)) if len(children) > 1 else children[0]

    def _and(self) -> Expression:
        children = [self._unary()]
        while self.current == "AND":
            self._take()
            children.append(self._unary())
        return And(tuple(children)) if len(children) > 1 else children[0]

    def _unary(self) -> Expression:
        if self.current == "NOT":
            self._take()
            return Not(self._unary())
        if self.current == "(":
            self._take()
            node = self._or()
            if self.current != ")":
                raise QuerySyntaxError("Kapanış parantezi eksik.")
            self._take()
            return node

        token = self._take()
        if token is None or token in {"AND", "OR", ")"} or re.fullmatch(WORD_PATTERN, token) is None:
            raise QuerySyntaxError(f"Terim veya parantezli ifade bekleniyordu. Bulunan değer {token!r}.")
        analyzed = self.analyzer.analyze(token)
        if len(analyzed) != 1:
            raise QuerySyntaxError(f"{token!r} dizinde aranabilir bir terime dönüşmedi.")
        return Term(analyzed[0])


def parse_query(query: str, analyzer: TextAnalyzer) -> Expression:
    try:
        return _Parser(query, analyzer).parse()
    except RecursionError:
        raise QuerySyntaxError("Sorgu çok derin. Daha az iç içe parantez veya NOT kullanın.") from None
