"""Bellekte veya kalıcı bir dizinde Boole araması."""

import argparse
import json
from pathlib import Path
import sys

from . import DiskIndex, Document, InvertedIndex, TextAnalyzer, write_index
from .codec import CODECS
from .ranking_cli import add_ranking_options, ranked_results


def read_documents(path: Path):
    with path.open(encoding="utf-8-sig") as source:
        for line_no, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                title, text = record["title"], record["text"]
            except (json.JSONDecodeError, KeyError, TypeError):
                raise ValueError(f"{path.name}, satır {line_no}. 'title' ve 'text' alanları gerekli.") from None
            if not isinstance(title, str) or not isinstance(text, str):
                raise ValueError(f"{path.name}, satır {line_no}. 'title' ve 'text' metin olmalı.")
            yield Document(title, text)


def _analyzer_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--language", choices=("tr", "en"), default="tr")
    parser.add_argument("--no-stemming", action="store_true")


def _build_memory(args) -> InvertedIndex:
    index = InvertedIndex(TextAnalyzer(args.language, stemming=not args.no_stemming))
    index.extend(read_documents(args.collection))
    return index


def _results(index, args) -> dict:
    if args.rank:
        return ranked_results(index, args)
    matches = index.search(args.query)
    shown = matches if args.show is None else matches[:args.show]
    return {
        "count": len(matches),
        "results": [{"doc_id": doc_id, "title": index.document(doc_id).title} for doc_id in shown],
    }


def _memory_search(args) -> dict:
    return _results(_build_memory(args), args)


def _build_disk(args) -> dict:
    write_index(_build_memory(args), args.directory, codec=args.codec)
    with DiskIndex(args.directory) as index:
        return index.statistics()


def _search_disk(args) -> dict:
    with DiskIndex(args.directory, skips=args.skips) as index:
        return _results(index, args)


def _build_skips(args) -> dict:
    with DiskIndex(args.directory) as index:
        return {"skip_bytes": index.build_skips()}


def _inspect_disk(args) -> dict:
    with DiskIndex(args.directory, skips=args.skips) as index:
        if args.verify:
            index.verify()
        return {**index.statistics(), "verified": args.verify}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    commands = ("memory", "build", "search", "inspect", "build-skips")
    # Faz 1 yazımını koru: arama21 koleksiyon.jsonl "sorgu"
    if argv and argv[0] not in commands and argv[0] not in ("-h", "--help") and (
        len(argv) >= 2 and argv[1] != "-h" and argv[1] != "--help"
    ):
        argv.insert(0, "memory")

    parser = argparse.ArgumentParser(description="Yerel belgelerde Boole araması.")
    sub = parser.add_subparsers(dest="command", required=True)
    memory = sub.add_parser("memory", help="JSONL koleksiyonunda bellek içi ara")
    memory.add_argument("collection", type=Path)
    memory.add_argument("query")
    _analyzer_options(memory)
    memory.set_defaults(run=_memory_search)

    build = sub.add_parser("build", help="JSONL koleksiyonundan kalıcı dizin kur")
    build.add_argument("collection", type=Path)
    build.add_argument("directory", type=Path)
    build.add_argument("--codec", choices=CODECS, default="vb")
    _analyzer_options(build)
    build.set_defaults(run=_build_disk)

    search = sub.add_parser("search", help="Kalıcı dizini aç ve sorgula")
    search.add_argument("directory", type=Path)
    search.add_argument("query")
    search.add_argument("--skips", action="store_true")
    search.set_defaults(run=_search_disk)
    for command in (memory, search):
        command.add_argument("--show", type=int, help="En fazla bu kadar belge göster (BM25 varsayılanı 10)")
        add_ranking_options(command)

    inspect = sub.add_parser("inspect", help="Dizin boyutlarını ve bütünlüğünü incele")
    inspect.add_argument("directory", type=Path)
    inspect.add_argument("--verify", action="store_true", help="SHA-256 ve bütün kayıtları denetle")
    inspect.add_argument("--skips", action="store_true")
    inspect.set_defaults(run=_inspect_disk)

    skips = sub.add_parser("build-skips", help="Var olan VB dizinine atlama tablosu ekle")
    skips.add_argument("directory", type=Path)
    skips.set_defaults(run=_build_skips)

    try:
        args = parser.parse_args(argv)
        if args.command in ("memory", "search"):
            if args.explain and not args.rank:
                parser.error("--explain için --rank gerekli.")
            if args.show is not None and args.show < 0:
                parser.error("--show sıfır veya pozitif olmalı.")
            if args.rank and args.show is None:
                args.show = 10
        result = args.run(args)
    except (OSError, ValueError) as exc:
        print(f"Hata. {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
