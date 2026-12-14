"""Türkçe Wikipedia dökümünü disk dizini parçalarına dönüştürür."""

import argparse
from bisect import bisect_left
import bz2
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from hashlib import file_digest
from itertools import count, islice
import json
from pathlib import Path
import re
import sys
from time import perf_counter

from . import DiskIndex, Document, InvertedIndex, TextAnalyzer, write_index
from .codec import CODECS, IndexFormatError
from .postings import QueryStats
from .query import parse_query
from .ranking_cli import add_ranking_options, ranked_results, wiki_source_url
from .storage import DOCUMENT_CODECS


DROPPED_TAGS = re.compile(
    r"<(?P<tag>ref|references|gallery|timeline|math|syntaxhighlight)\b[^>]*?"
    r"(?:/\s*>|>.*?</(?P=tag)\s*>)", re.IGNORECASE | re.DOTALL,
)
MEDIA_LINKS = re.compile(r"\[\[\s*(?:dosya|file|image|resim|kategori|category)\s*:", re.IGNORECASE)
COLLECTION_FILE = "collection.json"


def read_articles(source: Path, counts: Counter):
    from lxml import etree

    with bz2.open(source, "rb") as stream:
        pages = etree.iterparse(
            stream, events=("end",), tag="{*}page", no_network=True, resolve_entities=False, huge_tree=True,
        )
        for _, page in pages:
            article = None
            if page.findtext("{*}ns") != "0":
                counts["other_namespace"] += 1
            elif page.find("{*}redirect") is not None:
                counts["redirect"] += 1
            else:
                revision = page.find("{*}revision")
                text = revision.findtext("{*}text") if revision is not None else None
                counts["main_articles"] += 1
                if not text:
                    counts["missing_source_text"] += 1
                page_id = page.findtext("{*}id")
                revision_id = revision.findtext("{*}id") if revision is not None else None
                article = Document(
                    page.findtext("{*}title") or "", text or "",
                    int(page_id) if page_id else None, int(revision_id) if revision_id else None,
                )
            page.clear()
            while page.getprevious() is not None:
                del page.getparent()[0]
            if article is not None:
                yield article


def clean_wikitext(source: str) -> str:
    import mwparserfromhell

    source = DROPPED_TAGS.sub(" ", source)
    code = mwparserfromhell.parse(source)
    if MEDIA_LINKS.search(source):
        for link in code.filter_wikilinks():
            if MEDIA_LINKS.match(str(link)):
                try:
                    code.remove(link, recursive=True)
                except ValueError:
                    # A parent media link may already have been removed.
                    continue
    return code.strip_code().strip()


def _build_shard(articles, paths, document_codec, protect_provinces):
    index = InvertedIndex(TextAnalyzer("tr", protect_provinces=protect_provinces))
    for article in articles:
        index.add(Document(
            article.title, clean_wikitext(article.text), article.source_page_id, article.source_revision_id,
        ))
    for codec, path in paths.items():
        write_index(index, path, codec=codec, document_codec=document_codec)


def _write_json(path: Path, data: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def build_collection(
    source, destination, *, sha256=None, limit=None, batch_size=8000, workers=3, codecs=("vb",), document_codec="jsonl",
):
    started_at = perf_counter()
    source, destination = Path(source), Path(destination)
    if workers < 1 or batch_size < 1 or (limit is not None and limit < 1):
        raise ValueError("İşçi, parça ve örnek boyutları pozitif olmalı.")
    if not codecs or len(set(codecs)) != len(codecs) or any(codec not in CODECS for codec in codecs):
        raise ValueError("Her dizin biçimini bir kez seçin.")
    if document_codec not in DOCUMENT_CODECS:
        raise ValueError(f"Bilinmeyen belge kodlaması {document_codec!r}.")
    if limit is None and sha256 is None:
        raise ValueError("Tam döküm için resmî SHA-256 özeti gerekli.")
    if sha256 is not None:
        with source.open("rb") as stream:
            observed = file_digest(stream, "sha256").hexdigest()
        if observed != sha256.lower():
            raise IndexFormatError("Kaynak dökümün SHA-256 özeti uyuşmuyor.")

    published = destination / COLLECTION_FILE
    build_file = destination / "build.json"
    config = {
        "source": source.name, "source_bytes": source.stat().st_size,
        "source_sha256": sha256, "limit": limit, "batch_size": batch_size, "codecs": list(codecs),
    }
    if document_codec != "jsonl":
        config["document_codec"] = document_codec
    manifest = json.loads(published.read_bytes()) if published.exists() else None
    if manifest is not None:
        previous_config = manifest["build"]
    else:
        previous_config = json.loads(build_file.read_bytes()) if build_file.exists() else None
    if previous_config is None:
        config["protect_provinces"] = True
    elif "protect_provinces" in previous_config:
        config["protect_provinces"] = previous_config["protect_provinces"]
    protect_provinces = config.get("protect_provinces", False)
    if type(protect_provinces) is not bool:
        raise IndexFormatError("Koleksiyonun il adı koruma ayarı geçersiz.")
    if manifest is not None:
        if manifest["build"] != config:
            raise FileExistsError("Bu konumda farklı ayarlarla kurulmuş bir koleksiyon var.")
        return manifest
    destination.mkdir(parents=True, exist_ok=True)
    if previous_config is not None:
        if previous_config != config:
            raise ValueError("Yarım dizin başka bir kaynak veya ayarla oluşturulmuş.")
    else:
        _write_json(build_file, config)

    counts = Counter()
    articles = read_articles(source, counts)
    selected = islice(articles, limit) if limit is not None else articles
    pending = deque()
    shards = []
    completed = 0

    def finish_shard():
        nonlocal completed
        name, size, outcome = pending.popleft()
        if outcome is not None:
            outcome.result()
        shards.append({"name": name, "document_count": size})
        completed += size
        print(f"{name} · {size} belge · toplam {completed}", file=sys.stderr, flush=True)

    try:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for number in count():
                batch = list(islice(selected, batch_size))
                if not batch:
                    break
                name = f"part-{number:05}"
                missing = {}
                for codec in codecs:
                    path = destination / codec / name
                    if path.exists():
                        with DiskIndex(path) as existing:
                            if (existing.codec != codec or existing.doc_count != len(batch)
                                    or existing.document_codec != document_codec
                                    or existing.analyzer.protect_provinces != protect_provinces):
                                raise IndexFormatError(f"Mevcut parça tutarsız. {path}")
                    else:
                        missing[codec] = path
                outcome = pool.submit(_build_shard, batch, missing, document_codec, protect_provinces) if missing else None
                pending.append((name, len(batch), outcome))
                if len(pending) >= workers + 1:
                    finish_shard()
            articles.close()
            while pending:
                finish_shard()
    finally:
        articles.close()
    if not shards or (limit is not None and counts["main_articles"] != limit):
        raise ValueError("Kaynak istenen sayıda makale içermiyor.")
    manifest = {
        "format": "arama21-segments", "version": 1, "build": config, "counts": dict(counts), "shards": shards,
        "duration_seconds": round(perf_counter() - started_at, 3),
    }
    _write_json(published, manifest)
    return manifest


class SegmentedIndex:
    """Mevcut disk okuyucularını birleştirir ve belge kimliklerini koleksiyona taşır."""

    def __init__(self, directory, *, codec="vb", skips=False, on_shard=None):
        directory = Path(directory)
        self._stack = ExitStack()
        self.shards = []
        self.ends = []
        try:
            self.manifest = json.loads((directory / COLLECTION_FILE).read_bytes())
            if self.manifest["format"] != "arama21-segments" or self.manifest["version"] != 1:
                raise IndexFormatError("Koleksiyon manifesti desteklenmiyor.")
            if codec not in self.manifest["build"]["codecs"] or codec not in CODECS:
                raise ValueError(f"Bu koleksiyonda {codec!r} dizini yok.")
            protect_provinces = self.manifest["build"].get("protect_provinces", False)
            if type(protect_provinces) is not bool:
                raise IndexFormatError("Koleksiyonun il adı koruma ayarı geçersiz.")
            self.codec = codec
            end = 0
            for number, entry in enumerate(self.manifest["shards"]):
                if entry["name"] != f"part-{number:05}":
                    raise IndexFormatError("Koleksiyon parça sırası tutarsız.")
                shard = self._stack.enter_context(DiskIndex(directory / codec / entry["name"], skips=skips))
                if (shard.codec != codec or shard.doc_count != entry["document_count"] or not shard.doc_count
                        or shard.document_codec != self.manifest["build"].get("document_codec", "jsonl")
                        or shard.analyzer.protect_provinces != protect_provinces):
                    raise IndexFormatError("Parça manifesti koleksiyonla uyuşmuyor.")
                self.shards.append(shard)
                end += shard.doc_count
                self.ends.append(end)
                if on_shard is not None:
                    on_shard(number + 1, len(self.manifest["shards"]))
            if not self.shards or self.doc_count != self.manifest["counts"]["main_articles"]:
                raise IndexFormatError("Koleksiyon belge sayısı tutarsız.")
        except BaseException:
            self._stack.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._stack.close()

    @property
    def doc_count(self):
        return self.ends[-1]

    def search(self, query, *, stats: QueryStats | None = None):
        expression = parse_query(query, self.shards[0].analyzer)
        return self.evaluate(expression, stats=stats)

    @property
    def analyzer(self):
        return self.shards[0].analyzer

    def evaluate(self, expression, *, stats: QueryStats | None = None):
        result = []
        for base, shard in self._ranking_parts():
            result.extend(base + doc_id for doc_id in shard.evaluate(expression, stats=stats))
        return result

    def _ranking_parts(self):
        for shard, end in zip(self.shards, self.ends, strict=True):
            yield end - shard.doc_count, shard

    def document(self, doc_id):
        if not 1 <= doc_id <= self.doc_count:
            raise KeyError(doc_id)
        i = bisect_left(self.ends, doc_id)
        return self.shards[i].document(doc_id - (self.ends[i - 1] if i else 0))

    def statistics(self):
        sizes = Counter()
        posting_count = 0
        for shard in self.shards:
            stats = shard.statistics()
            sizes.update(stats["files_bytes"])
            posting_count += stats["posting_count"]
        return {
            "codec": self.codec, "document_count": self.doc_count, "shards": len(self.shards),
            "files_bytes": dict(sizes), "total_shard_bytes": sum(sizes.values()), "posting_count": posting_count,
        }


def build_collection_skips(directory):
    root = Path(directory)
    manifest = json.loads((root / COLLECTION_FILE).read_bytes())
    if manifest["format"] != "arama21-segments" or manifest["version"] != 1 or "vb" not in manifest["build"]["codecs"]:
        raise IndexFormatError("Atlama tablosu için geçerli bir VB koleksiyonu gerekli.")
    total_bytes = 0
    for number, entry in enumerate(manifest["shards"]):
        if entry["name"] != f"part-{number:05}":
            raise IndexFormatError("Koleksiyon parça sırası tutarsız.")
        with DiskIndex(root / "vb" / entry["name"]) as shard:
            if shard.doc_count != entry["document_count"]:
                raise IndexFormatError("Parça belge sayısı koleksiyonla uyuşmuyor.")
            total_bytes += shard.build_skips()
    return {"parts": len(manifest["shards"]), "skip_bytes": total_bytes}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Wikimedia XML dökümünü diskte dizinle ve sorgula.")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("source", type=Path)
    build.add_argument("directory", type=Path)
    build.add_argument("--sha256")
    build.add_argument("--limit", type=int)
    build.add_argument("--batch-size", type=int, default=8000)
    build.add_argument("--workers", type=int, default=3)
    build.add_argument("--codec", choices=CODECS, nargs="+", default=["vb"])
    build.add_argument("--document-codec", choices=DOCUMENT_CODECS)
    search = sub.add_parser("search")
    search.add_argument("directory", type=Path)
    search.add_argument("query")
    search.add_argument("--codec", choices=CODECS, default="vb")
    search.add_argument("--show", type=int, default=10)
    search.add_argument("--skips", action="store_true")
    search.add_argument("--stats", action="store_true")
    add_ranking_options(search)
    console = sub.add_parser("console", help="Açık dizinde art arda sorgu çalıştır")
    console.add_argument("directory", type=Path)
    console.add_argument("--skips", action="store_true")
    console.add_argument("--model-port", type=int)
    console.add_argument("--model-first", action="store_true", help="Türkçe cümleleri yerel modelle yorumla")
    console.add_argument("--turkish-sft", action="store_true", help="Yerel Türkçe SFT protokolü")
    console.add_argument("--python-assist", action="store_true", help="Güvenle doğrulanan dışlamaları düzelt")
    skips_build = sub.add_parser("build-skips")
    skips_build.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            result = build_collection(
                args.source, args.directory, sha256=args.sha256, limit=args.limit,
                batch_size=args.batch_size, workers=args.workers, codecs=tuple(args.codec),
                document_codec=args.document_codec or ("zstd" if args.limit is None else "jsonl"),
            )
        elif args.command == "build-skips":
            result = build_collection_skips(args.directory)
        elif args.command == "console":
            from .wiki_console import run_console
            if (args.model_first or args.turkish_sft) and not args.model_port:
                console.error("Model seçenekleri için --model-port gerekli.")
            if args.python_assist and not args.turkish_sft:
                console.error("--python-assist için --turkish-sft gerekli.")

            with SegmentedIndex(args.directory, skips=args.skips) as index:
                run_console(index, model_port=args.model_port, model_first=args.model_first,
                            turkish_sft=args.turkish_sft, python_assist=args.python_assist)
            return 0
        else:
            if args.explain and not args.rank:
                search.error("--explain için --rank gerekli.")
            with SegmentedIndex(args.directory, codec=args.codec, skips=args.skips) as index:
                stats = QueryStats() if args.stats else None
                if args.rank:
                    result = ranked_results(index, args, wiki=True, stats=stats)
                else:
                    ids = index.search(args.query, stats=stats)
                    results = []
                    for doc_id in ids[:max(0, args.show)]:
                        article = index.document(doc_id)
                        row = {"doc_id": doc_id, "title": article.title}
                        url = wiki_source_url(article)
                        if url is not None:
                            row["source_url"] = url
                        results.append(row)
                    result = {"count": len(ids), "results": results}
                if stats is not None:
                    result["postings"] = {"decoded": stats.decoded_ids, "skipped": stats.skipped_ids, "jumps": stats.jumps}
    except (ImportError, OSError, EOFError, ValueError) as exc:
        print(f"Hata. {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
