"""Artan sıradaki, tekrarsız DocID listeleriyle küme işlemleri."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from .query_trace import QueryTrace


@dataclass(slots=True)
class QueryStats:
    decoded_ids: int = 0
    skipped_ids: int = 0
    jumps: int = 0
    trace: ClassVar["QueryTrace | None"] = None


def intersect(left: Sequence[int], right: Sequence[int]) -> list[int]:
    """İki işaretçiyle O(len(left) + len(right)) kesişim."""
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            result.append(left[i])
            i += 1
            j += 1
        elif left[i] < right[j]:
            i += 1
        else:
            j += 1
    return result


def union(left: Sequence[int], right: Sequence[int]) -> list[int]:
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = left[i], right[j]
        result.append(min(a, b))
        if a <= b:
            i += 1
        if b <= a:
            j += 1
    result.extend(left[i:])
    result.extend(right[j:])
    return result


def difference(left: Sequence[int], right: Sequence[int]) -> list[int]:
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] < right[j]:
            result.append(left[i])
            i += 1
        elif left[i] == right[j]:
            i += 1
            j += 1
        else:
            j += 1
    result.extend(left[i:])
    return result
