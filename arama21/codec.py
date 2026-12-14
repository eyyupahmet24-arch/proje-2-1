"""Unsigned 32-bit and textbook Variable Byte codecs."""

from collections.abc import Iterable, Iterator
from struct import Struct


UINT32_MAX = (1 << 32) - 1
U32 = Struct("<I")
CODECS = ("u32", "vb")


class IndexFormatError(ValueError):
    """The persisted index cannot be read reliably."""


def encode_vb(values: Iterable[int]) -> bytes:
    output = bytearray()
    for value in values:
        if not 0 <= value <= UINT32_MAX:
            raise ValueError(f"VB değeri 32 bit sınırı dışında. Değer {value}.")
        digits = [128 | (value & 127)]
        value >>= 7
        while value:
            digits.append(value & 127)
            value >>= 7
        output.extend(reversed(digits))
    return bytes(output)


def decode_vb(payload: bytes) -> Iterator[int]:
    value = width = 0
    for byte in payload:
        if width == 0 and byte == 0:
            raise IndexFormatError("VB sayısı gereksiz bir sıfır grubu ile başlıyor.")
        width += 1
        value = (value << 7) | (byte & 127)
        if width > 5 or value > UINT32_MAX:
            raise IndexFormatError("VB sayısı 32 bit aralığını aşıyor.")
        if byte & 128:
            yield value
            value = width = 0
    if width:
        raise IndexFormatError("Kesik VB akışı. Son tamsayının bitiş baytı eksik.")


def encode_ints(values: Iterable[int], codec: str) -> bytes:
    if codec == "vb":
        return encode_vb(values)
    return b"".join(U32.pack(value) for value in values)


def decode_ints(payload: bytes, codec: str) -> Iterator[int]:
    if codec == "vb":
        yield from decode_vb(payload)
    else:
        if len(payload) % U32.size:
            raise IndexFormatError("Kesik 32 bit tamsayı akışı.")
        for (value,) in U32.iter_unpack(payload):
            yield value


def encode_doc_ids(doc_ids: Iterable[int], codec: str) -> bytes:
    def values():
        previous = 0
        for doc_id in doc_ids:
            if not previous < doc_id <= UINT32_MAX:
                raise ValueError("DocID değerleri pozitif, tekrarsız ve artan olmalı.")
            yield doc_id - previous if codec == "vb" else doc_id
            previous = doc_id

    return encode_ints(values(), codec)


def decode_doc_ids(payload: bytes | memoryview, codec: str, max_doc_id: int, *, previous: int = 0) -> Iterator[int]:
    for value in decode_ints(payload, codec):
        doc_id = previous + value if codec == "vb" else value
        if not previous < doc_id <= max_doc_id:
            raise IndexFormatError("Postings akışında geçersiz veya sırası bozuk DocID.")
        yield doc_id
        previous = doc_id
