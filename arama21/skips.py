"""Kalıcı √P atlama noktaları ve sıkıştırılmış liste üzerinde ilerleme."""

from hashlib import sha256
from math import isqrt
from pathlib import Path
from struct import Struct
from tempfile import NamedTemporaryFile

from .codec import IndexFormatError, decode_doc_ids


SKIP_FILE = "skips.bin"
MAGIC = b"AR21SK1\n"
HEADER = Struct("<8s32s32s")  # Biçim, kaynak dizin özeti, atlama verisi özeti.
TERM = Struct("<QI")  # Postings dosyasındaki liste ofseti, atlama sayısı.
POINT = Struct("<II")  # Mutlak DocID, listede bu DocID'den sonraki bayt.
MIN_DF = 16


def source_identity(manifest):
    files = manifest["files"]
    return sha256(b"".join(bytes.fromhex(files[name]["sha256"]) for name in ("terms.jsonl", "postings.bin"))).digest()


def write_skips(path, identity, terms, max_doc_id):
    body = bytearray()
    for entry, payload in terms:
        points = encode_points(entry, payload, max_doc_id)
        body.extend(TERM.pack(entry.doc_offset, len(points) // POINT.size))
        body.extend(points)
    staging = NamedTemporaryFile(dir=path.parent, prefix=".skips-", delete=False)
    temporary = Path(staging.name)
    try:
        with staging:
            staging.write(HEADER.pack(MAGIC, identity, sha256(body).digest()))
            staging.write(body)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return HEADER.size + len(body)


def encode_points(entry, payload, max_doc_id):
    step = isqrt(entry.df)
    byte_ends = (offset for offset, byte in enumerate(payload, 1) if byte & 128)
    pairs = zip(decode_doc_ids(payload, "vb", max_doc_id), byte_ends, strict=True)
    points = bytearray()
    count = 0
    for count, (doc_id, next_offset) in enumerate(pairs, 1):
        if count % step == 0:
            points.extend(POINT.pack(doc_id, next_offset))
    if count != entry.df:
        raise IndexFormatError("Atlama tablosu oluşturulurken DocID sayısı df ile uyuşmadı.")
    return points


def read_skips(path, identity, terms, max_doc_id):
    data = memoryview(path.read_bytes())
    if len(data) < HEADER.size:
        raise IndexFormatError("Atlama tablosu başlığı eksik.")
    magic, original, digest = HEADER.unpack_from(data)
    content = data[HEADER.size:]
    if magic != MAGIC or original != identity or digest != sha256(content).digest():
        raise IndexFormatError("Atlama tablosu geçersiz veya başka bir dizine ait.")
    offset = 0
    tables = {}
    for entry in terms:
        step = isqrt(entry.df)
        count = entry.df // step
        end = offset + TERM.size + count * POINT.size
        if end > len(content) or TERM.unpack_from(content, offset) != (entry.doc_offset, count):
            raise IndexFormatError("Atlama tablosundaki terim kaydı eksik veya geçersiz.")
        points = content[offset + TERM.size:end]
        prev_doc = prev_byte = 0
        for doc_id, next_byte in POINT.iter_unpack(points):
            if not (prev_doc < doc_id <= max_doc_id and prev_byte < next_byte <= entry.doc_bytes):
                raise IndexFormatError("Atlama tablosundaki DocID veya bayt ofseti geçersiz.")
            prev_doc, prev_byte = doc_id, next_byte
        tables[entry.doc_offset] = points
        offset = end
    if offset != len(content):
        raise IndexFormatError("Atlama tablosunda fazladan veri var.")
    return tables


def filter_with_skips(left, payload, points, df, max_doc_id, *, exclude, stats):
    """Adayları sırayla sınar, hedefi aşmayan en son atlama noktasını kullanır."""
    view = memoryview(payload)
    step = isqrt(df)
    positions = POINT.iter_unpack(points)
    point = next(positions, None)
    point_ordinal = step
    stream = decode_doc_ids(view, "vb", max_doc_id)
    current = ordinal = decoded = skipped = jumps = 0
    result = []
    trace = stats.trace if stats is not None else None
    for target in left:
        last_point = None
        while point is not None and point[0] <= target:
            last_point = point
            point = next(positions, None)
            point_ordinal += step
        checkpoint_ordinal = point_ordinal - step
        if last_point is not None and checkpoint_ordinal > ordinal:
            if trace is not None:
                trace.record_jump(target, current, last_point[0], last_point[1], checkpoint_ordinal - ordinal)
            current, offset = last_point
            skipped += checkpoint_ordinal - ordinal
            jumps += 1
            ordinal = checkpoint_ordinal
            stream = decode_doc_ids(view[offset:], "vb", max_doc_id, previous=current)
        while current < target and ordinal < df:
            current = next(stream, None)
            if current is None:
                raise IndexFormatError("Atlamalı listede df değerinden az DocID var.")
            ordinal += 1
            decoded += 1
        if (current == target) != exclude:
            result.append(target)
    if stats is not None:
        stats.decoded_ids += decoded
        stats.skipped_ids += skipped
        stats.jumps += jumps
    return result
