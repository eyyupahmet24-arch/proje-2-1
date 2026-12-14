"""Sürümlü ve salt okunur disk dizini."""

from array import array
from contextlib import ExitStack
from dataclasses import dataclass
from functools import cached_property
from hashlib import file_digest
import json
from pathlib import Path
from struct import Struct
from tempfile import TemporaryDirectory
from threading import Lock

from .codec import (
    CODECS, U32, UINT32_MAX, IndexFormatError, decode_doc_ids, decode_ints,
    encode_doc_ids, encode_ints,
)
from .index import BooleanIndex, Document, InvertedIndex
from .skips import MIN_DF, SKIP_FILE, encode_points, filter_with_skips, read_skips, source_identity, write_skips
from .text import TextAnalyzer


FORMAT_VERSION = 1
DOC_RECORD = Struct("<QII")  # Metin ofseti, JSON bayt sayısı, işlenmiş token sayısı.
DATA_FILES = ("terms.jsonl", "postings.bin", "frequencies.bin", "documents.jsonl", "documents.idx")
MANIFEST = "manifest.json"
DOCUMENT_CODECS = {"jsonl": "documents.jsonl", "zstd": "documents.zst"}


@dataclass(frozen=True, slots=True)
class TermRecord:
    df: int
    doc_offset: int
    doc_bytes: int
    tf_offset: int
    tf_bytes: int


def _json_line(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def _sha256(path: Path) -> str:
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def write_index(
    index: InvertedIndex, destination: str | Path, *, codec: str = "vb", document_codec: str = "jsonl",
) -> dict:
    if codec not in CODECS:
        raise ValueError(f"Bilinmeyen kodlama {codec!r}.")
    if document_codec not in DOCUMENT_CODECS:
        raise ValueError(f"Bilinmeyen belge kodlaması {document_codec!r}.")
    compress = None
    if document_codec == "zstd":
        from zstandard import ZstdCompressor

        compress = ZstdCompressor(level=3).compress
    files = (*DATA_FILES[:3], DOCUMENT_CODECS[document_codec], DATA_FILES[-1])
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Dizin hedefi zaten var. {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    # Bütün dosyaları ayrı bir konumda tamamla, sonra tek dizin taşımasıyla yayınla.
    with TemporaryDirectory(prefix=".arama21-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "index"
        staging.mkdir()
        with ExitStack() as stack:
            terms, postings, tf, documents, doc_table = [
                stack.enter_context((staging / name).open("wb")) for name in files
            ]
            term_count = posting_count = 0
            for term, doc_ids, frequencies in index.term_streams():
                encoded_docs = encode_doc_ids(doc_ids, codec)
                encoded_tf = encode_ints(frequencies, codec)
                terms.write(_json_line([
                    term, len(doc_ids), postings.tell(), len(encoded_docs), tf.tell(), len(encoded_tf),
                ]))
                postings.write(encoded_docs)
                tf.write(encoded_tf)
                term_count += 1
                posting_count += len(doc_ids)
            for doc_id in range(1, index.doc_count + 1):
                document = index.document(doc_id)
                fields = [document.title, document.text]
                if document.source_page_id is not None or document.source_revision_id is not None:
                    fields.extend((document.source_page_id, document.source_revision_id))
                row = _json_line(fields)
                if compress is not None:
                    row = compress(row)
                doc_table.write(DOC_RECORD.pack(documents.tell(), len(row), index.document_length(doc_id)))
                documents.write(row)

        manifest = {
            "format": "arama21", "version": FORMAT_VERSION, "codec": codec,
            "document_count": index.doc_count, "term_count": term_count, "posting_count": posting_count,
            "analyzer": {
                "language": index.analyzer.language,
                "stemming": index.analyzer.stemming,
                "stop_words": index.analyzer.remove_stop_words,
            },
            "files": {
                name: {"bytes": (staging / name).stat().st_size, "sha256": _sha256(staging / name)}
                for name in files
            },
        }
        if index.analyzer.protect_provinces:
            manifest["analyzer"]["protect_provinces"] = True
        if document_codec != "jsonl":
            manifest["document_codec"] = document_codec
        (staging / MANIFEST).write_bytes(_json_line(manifest))
        staging.rename(destination)
    return manifest


class DiskIndex(BooleanIndex):
    """Sözlüğü belleğe alır, yalnızca istenen listeyi ve belgeyi diskten okur."""

    def __init__(self, directory: str | Path, *, skips: bool = False):
        self.root = Path(directory)
        self.skips = skips
        self._stack = ExitStack()
        self._read_lock = Lock()
        try:
            self._manifest_size = (self.root / MANIFEST).stat().st_size
            self._manifest = json.loads((self.root / MANIFEST).read_bytes())
            self.document_codec = self._manifest.get("document_codec", "jsonl")
            if self.document_codec not in DOCUMENT_CODECS:
                raise IndexFormatError("Bilinmeyen belge kodlaması.")
            self._document_file = DOCUMENT_CODECS[self.document_codec]
            files = (*DATA_FILES[:3], self._document_file, DATA_FILES[-1])
            self._validate_manifest(files)
            self.codec = self._manifest["codec"]
            analyzer_options = {"protect_provinces": False, **self._manifest["analyzer"]}
            self.analyzer = TextAnalyzer(**analyzer_options)
            self._terms = self._read_terms()
            self._files = {
                name: self._stack.enter_context((self.root / name).open("rb"))
                for name in files[1:]
            }
            self._skip_tables = {}
            if skips:
                self._require_vb()
                self._skip_tables = read_skips(
                    self.root / SKIP_FILE, source_identity(self._manifest), self._skip_entries(), self.doc_count,
                )
            self._decompress = None
            if self.document_codec == "zstd":
                from zstandard import ZstdDecompressor, ZstdError

                self._decompress = ZstdDecompressor().decompress
                self._decompression_error = ZstdError
        except (ImportError, KeyError, TypeError, AttributeError, UnicodeError, ValueError, OSError) as exc:
            self.close()
            raise IndexFormatError(f"Dizin açılamadı. {exc}") from exc

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self) -> None:
        self._stack.close()

    @property
    def doc_count(self) -> int:
        return self._manifest["document_count"]

    def statistics(self) -> dict:
        sizes = {name: entry["bytes"] for name, entry in self._manifest["files"].items()}
        sizes[MANIFEST] = self._manifest_size
        if self.skips:
            sizes[SKIP_FILE] = (self.root / SKIP_FILE).stat().st_size
        return {
            "codec": self.codec, "document_count": self.doc_count,
            "term_count": len(self._terms), "posting_count": self._manifest["posting_count"],
            "files_bytes": sizes, "total_bytes": sum(sizes.values()),
        }

    def document(self, doc_id: int) -> Document:
        offset, size, _ = self._document_record(doc_id)
        return self._read_document(offset, size)

    def document_length(self, doc_id: int) -> int:
        return self._document_record(doc_id)[2]

    def term_frequencies(self, term: str) -> tuple[tuple[int, int], ...]:
        analyzed = self.analyzer.analyze(term)
        if len(analyzed) != 1:
            return ()
        return tuple(zip(*self._term_stream(analyzed[0]), strict=True))

    def _term_stream(self, normalized_term: str):
        entry = self._terms.get(normalized_term)
        if entry is None:
            return (), ()
        return self._doc_ids(normalized_term), self._frequencies(entry)

    @cached_property
    def _cached_lengths(self):
        size = self._size("documents.idx")
        lengths = array("I")
        if size:
            records = self._read("documents.idx", 0, size)
            lengths.extend(length for _, _, length in DOC_RECORD.iter_unpack(records))
        return lengths, sum(lengths)

    def _length_statistics(self):
        return self._cached_lengths

    def verify(self) -> None:
        """Dosya özetlerini ve bütün kayıtların yapısal tutarlılığını denetle."""
        for name, entry in self._manifest["files"].items():
            if _sha256(self.root / name) != entry["sha256"]:
                raise IndexFormatError(f"SHA-256 uyuşmuyor. Dosya {name}.")
        token_totals = array("Q", [0]) * self.doc_count
        for term, entry in self._terms.items():
            for doc_id, tf in zip(self._doc_ids(term), self._frequencies(entry), strict=True):
                token_totals[doc_id - 1] += tf
        for entry, payload in self._skip_streams() if self.skips else ():
            if self._skip_tables[entry.doc_offset] != encode_points(entry, payload, self.doc_count):
                raise IndexFormatError("Atlama noktaları sıkıştırılmış DocID akışıyla uyuşmuyor.")
        expected_offset = 0
        for doc_id in range(1, self.doc_count + 1):
            offset, size, length = self._document_record(doc_id)
            if offset != expected_offset or length != token_totals[doc_id - 1]:
                raise IndexFormatError(f"Belge tablosu tutarsız. DocID {doc_id}.")
            self._read_document(offset, size)
            expected_offset += size
        if expected_offset != self._size(self._document_file):
            raise IndexFormatError("Belge deposunda tablodan erişilemeyen baytlar var.")

    def _size(self, name: str) -> int:
        return self._manifest["files"][name]["bytes"]

    def _validate_manifest(self, files: tuple[str, ...]) -> None:
        info = self._manifest
        if info["format"] != "arama21" or type(info["version"]) is not int or info["version"] != FORMAT_VERSION:
            raise IndexFormatError("Desteklenmeyen dizin biçimi veya sürümü.")
        if info["codec"] not in CODECS:
            raise IndexFormatError("Bilinmeyen postings kodlaması.")
        if any(type(info[key]) is not int or info[key] < 0 for key in ("document_count", "term_count", "posting_count")):
            raise IndexFormatError("Manifestte geçersiz kayıt sayısı.")
        if info["document_count"] > UINT32_MAX:
            raise IndexFormatError("Belge sayısı DocID aralığını aşıyor.")
        analyzer = info["analyzer"]
        basic_options = {"language", "stemming", "stop_words"}
        if set(analyzer) not in (basic_options, basic_options | {"protect_provinces"}) or any(
            type(value) is not bool for key, value in analyzer.items() if key != "language"
        ):
            raise IndexFormatError("Geçersiz metin çözümleyici ayarları.")
        if set(info["files"]) != set(files):
            raise IndexFormatError("Manifestteki veri dosyaları geçersiz.")
        for name in files:
            entry = info["files"][name]
            size, digest = entry["bytes"], entry["sha256"]
            if type(size) is not int or size < 0 or (self.root / name).stat().st_size != size:
                raise IndexFormatError(f"Dosya boyutu manifestle uyuşmuyor. Dosya {name}.")
            if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise IndexFormatError(f"Geçersiz SHA-256 değerine sahip dosya {name}.")
        if self._size("documents.idx") != info["document_count"] * DOC_RECORD.size:
            raise IndexFormatError("Belge tablosunun kayıt sayısı uyuşmuyor.")

    def _read_terms(self) -> dict[str, TermRecord]:
        terms = {}
        previous = ""
        doc_end = tf_end = total = 0
        with (self.root / "terms.jsonl").open("rb") as source:
            for row in source:
                values = json.loads(row)
                if not isinstance(values, list) or len(values) != 6:
                    raise IndexFormatError("Sözlük satırı altı alanlı bir JSON dizisi olmalı.")
                term, *fields = values
                if not isinstance(term, str) or term <= previous:
                    raise IndexFormatError("Sözlükte bozuk, sırasız veya tekrarlı terim.")
                if any(type(value) is not int for value in fields):
                    raise IndexFormatError(f"Sözlük alanları tamsayı olmalı. Terim {term!r}.")
                entry = TermRecord(*fields)
                if not 0 < entry.df <= self.doc_count or entry.doc_offset != doc_end or entry.tf_offset != tf_end:
                    raise IndexFormatError(f"Sözlük kaydında df veya ofset tutarsız. Terim {term!r}.")
                minimum, maximum = (U32.size, U32.size) if self.codec == "u32" else (1, 5)
                for size in (entry.doc_bytes, entry.tf_bytes):
                    if not minimum * entry.df <= size <= maximum * entry.df:
                        raise IndexFormatError(f"Postings uzunluğu tutarsız. Terim {term!r}.")
                doc_end += entry.doc_bytes
                tf_end += entry.tf_bytes
                total += entry.df
                terms[term] = entry
                previous = term
        if (doc_end, tf_end) != (self._size("postings.bin"), self._size("frequencies.bin")):
            raise IndexFormatError("Sözlük ofsetleri postings ve TF dosyalarının boyutuna uymuyor.")
        if len(terms) != self._manifest["term_count"] or total != self._manifest["posting_count"]:
            raise IndexFormatError("Sözlük veya postings kayıt sayısı uyuşmuyor.")
        return terms

    def _read(self, name: str, offset: int, size: int) -> bytes:
        if offset < 0 or size <= 0 or offset + size > self._size(name):
            raise IndexFormatError(f"Dosya sınırı dışında kayıt. Dosya {name}.")
        source = self._files[name]
        with self._read_lock:
            source.seek(offset)
            payload = source.read(size)
        if len(payload) != size:
            raise IndexFormatError(f"Kesik kayıt. Dosya {name}.")
        return payload

    def _document_record(self, doc_id: int) -> tuple[int, int, int]:
        if not 1 <= doc_id <= self.doc_count:
            raise KeyError(doc_id)
        return DOC_RECORD.unpack(self._read("documents.idx", (doc_id - 1) * DOC_RECORD.size, DOC_RECORD.size))

    def _read_document(self, offset: int, size: int) -> Document:
        payload = self._read(self._document_file, offset, size)
        if self._decompress is not None:
            try:
                with self._read_lock:
                    payload = self._decompress(payload, allow_extra_data=False)
            except self._decompression_error as exc:
                raise IndexFormatError("Belge deposundaki Zstandard kaydı bozuk.") from exc
        try:
            values = json.loads(payload)
            if isinstance(values, list) and len(values) in (2, 4) and all(isinstance(value, str) for value in values[:2]):
                if all(value is None or (type(value) is int and value > 0) for value in values[2:]):
                    return Document(*values)
        except ValueError:
            pass
        raise IndexFormatError("Belge deposundaki JSON kaydı geçersiz.")

    def _df(self, normalized_term: str) -> int:
        entry = self._terms.get(normalized_term)
        return 0 if entry is None else entry.df

    def _require_vb(self) -> None:
        if self.codec != "vb":
            raise IndexFormatError("Atlama tablosu Gap + Variable Byte dizini gerektiriyor.")

    def _skip_entries(self):
        return (entry for entry in self._terms.values() if entry.df >= MIN_DF)

    def _skip_streams(self):
        for entry in self._skip_entries():
            yield entry, self._read("postings.bin", entry.doc_offset, entry.doc_bytes)

    def build_skips(self) -> int:
        self._require_vb()
        for name in ("terms.jsonl", "postings.bin"):
            if _sha256(self.root / name) != self._manifest["files"][name]["sha256"]:
                raise IndexFormatError(f"Atlama tablosu için kaynak SHA-256 uyuşmuyor. Dosya {name}.")
        return write_skips(self.root / SKIP_FILE, source_identity(self._manifest), self._skip_streams(), self.doc_count)

    def _filter_term(self, left, term, *, exclude, stats):
        if self._skip_tables:
            entry = self._terms.get(term)
            if entry is not None and 2 * len(left) <= entry.df:
                points = self._skip_tables.get(entry.doc_offset)
                if points is not None:
                    payload = self._read("postings.bin", entry.doc_offset, entry.doc_bytes)
                    result = filter_with_skips(left, payload, points, entry.df, self.doc_count, exclude=exclude, stats=stats)
                    if stats is not None and stats.trace is not None:
                        stats.trace.record("AND NOT" if exclude else "AND", result, left, term=term,
                                           posting_count=entry.df, optimized=True)
                    return result
        return super()._filter_term(left, term, exclude=exclude, stats=stats)

    def _doc_ids(self, normalized_term: str) -> array:
        entry = self._terms.get(normalized_term)
        if entry is None:
            return array("I")
        payload = self._read("postings.bin", entry.doc_offset, entry.doc_bytes)
        result = array("I", decode_doc_ids(payload, self.codec, self.doc_count))
        if len(result) != entry.df:
            raise IndexFormatError(f"Çözülen DocID sayısı df ile uyuşmuyor. Terim {normalized_term!r}.")
        return result

    def _frequencies(self, entry: TermRecord) -> array:
        payload = self._read("frequencies.bin", entry.tf_offset, entry.tf_bytes)
        result = array("I", decode_ints(payload, self.codec))
        if len(result) != entry.df or 0 in result:
            raise IndexFormatError("TF kayıtları pozitif olmalı ve sayısı df ile uyuşmalı.")
        return result
