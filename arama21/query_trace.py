"""Gerçek Boole yürütmesinden sınırlı işlem örnekleri ve tam aday kimlikleri."""

from array import array
from dataclasses import dataclass, field

from .postings import QueryStats
from .query import And, Not, Term


SAMPLE_SIZE = 12


def format_expression(node):
    if isinstance(node, Term):
        return node.value
    if isinstance(node, Not):
        return f"NOT {format_expression(node.child)}"
    if not node.children:
        return "∅"
    if len(node.children) == 1:
        return format_expression(node.children[0])
    joiner = " AND " if isinstance(node, And) else " OR "
    return "(" + joiner.join(map(format_expression, node.children)) + ")"


@dataclass(slots=True, frozen=True)
class IdSample:
    count: int
    ids: tuple[int, ...]

    @classmethod
    def from_ids(cls, ids):
        return cls(len(ids), tuple(ids[:SAMPLE_SIZE]))


@dataclass(slots=True, frozen=True)
class SetOperation:
    name: str
    result: IdSample
    left: IdSample
    right: IdSample
    term: str
    order: tuple[tuple[str, int], ...]
    jumps: tuple[tuple[int, int, int, int, int], ...]
    optimized: bool
    skipped_operands: int


@dataclass(slots=True)
class PartTrace:
    base: int
    size: int
    operations: list[SetOperation] = field(default_factory=list)
    candidate_count: int = 0
    decoded: int = 0
    skipped: int = 0
    jumps: int = 0


class QueryTrace:
    def __init__(self):
        self.parts: list[PartTrace] = []
        self.candidate_ids = array("I")
        self.weights: tuple[tuple[str, int, float | None], ...] = ()
        self.total_tokens = 0
        self.heap_insertions = 0
        self.heap_replacements = 0
        self._jump_sample = []
        self._start_metrics = (0, 0, 0)

    def begin_part(self, base, size, stats):
        self.parts.append(PartTrace(base, size))
        self._start_metrics = stats.decoded_ids, stats.skipped_ids, stats.jumps

    def finish_part(self, candidates, stats):
        part = self.parts[-1]
        part.candidate_count = len(candidates)
        decoded, skipped, jumps = self._start_metrics
        part.decoded = stats.decoded_ids - decoded
        part.skipped = stats.skipped_ids - skipped
        part.jumps = stats.jumps - jumps
        self.candidate_ids.extend(part.base + doc_id for doc_id in candidates)

    def record(self, name, result, left=(), right=(), *, term="", order=(), posting_count=None,
               optimized=False, skipped_operands=0):
        input_ids = IdSample.from_ids(right) if posting_count is None else IdSample(posting_count, ())
        self.parts[-1].operations.append(SetOperation(
            name, IdSample.from_ids(result), IdSample.from_ids(left), input_ids, term,
            order, tuple(self._jump_sample), optimized, skipped_operands,
        ))
        self._jump_sample.clear()

    def record_order(self, nodes, sizes):
        order = tuple((format_expression(node), size) for node, size in zip(nodes, sizes, strict=True))
        self.record("AND SIRASI", (), order=order)

    def record_jump(self, target, previous, checkpoint, offset, skipped):
        if len(self._jump_sample) < SAMPLE_SIZE:
            self._jump_sample.append((target, previous, checkpoint, offset, skipped))


class TracedQueryStats(QueryStats):
    __slots__ = ("trace",)

    def __init__(self):
        super().__init__()
        self.trace = QueryTrace()
