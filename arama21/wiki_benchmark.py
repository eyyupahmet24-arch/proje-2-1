"""Gerçek koleksiyonda bağımsız Boole doğrulaması ve sıcak sorgu ölçümü."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import platform
from random import Random
from statistics import median, quantiles
import sys
from time import perf_counter_ns

from .postings import QueryStats
from .storage import DiskIndex
from .wiki import SegmentedIndex


TERMS = (
    "güneş", "enerji", "rüzgar", "tarih", "bilim", "teknoloji", "Türkiye", "İstanbul",
    "müzik", "spor", "matematik", "okyanus", "ansiklopedi", "ülke", "köpek", "kedi",
    "bulunamayanxyzq", "astronomi", "üniversite", "yapay",
)

# Reference programs use postfix set operations independently of the engine's parser.
HARD_CASES = (
    ("İç içe", "(iklim OR küresel) AND (ısınma OR değişikliği)", "iklim küresel OR ısınma değişikliği OR AND"),
    ("İç içe", "((güneş OR rüzgâr) AND enerji) AND (elektrik OR fotovoltaik)", "güneş rüzgâr OR enerji AND elektrik fotovoltaik OR AND"),
    ("İç içe", "(deprem AND (marmara OR izmit)) OR (gölcük AND 1999)", "deprem marmara izmit OR AND gölcük 1999 AND OR"),
    ("İç içe", "(kuantum AND bilgisayar) OR (kübit AND (algoritma OR şifreleme))", "kuantum bilgisayar AND kübit algoritma şifreleme OR AND OR"),
    ("İç içe", "((roma OR bizans) AND istanbul) AND (fetih OR kuşatma)", "roma bizans OR istanbul AND fetih kuşatma OR AND"),
    ("İç içe", "(kedi AND (bakım OR beslenme)) AND NOT (köpek OR aslan)", "kedi bakım beslenme OR AND köpek aslan OR NOT AND"),
    ("NOT", "NOT NOT (müzik AND (tarih OR opera))", "müzik tarih opera OR AND NOT NOT"),
    ("NOT", "matematik AND NOT (cebir OR geometri)", "matematik cebir geometri OR NOT AND"),
    ("NOT", "NOT (NOT (güneş OR rüzgar) OR fosil)", "güneş rüzgar OR NOT fosil OR NOT"),
    ("NOT", "güneş AND NOT NOT enerji", "güneş enerji NOT NOT AND"),
    ("NOT", "NOT (kuantum OR fotovoltaik)", "kuantum fotovoltaik OR NOT"),
    ("NOT", "NOT (NOT astronomi AND NOT fizik)", "astronomi NOT fizik NOT AND NOT"),
    ("Dengesiz AND", "Türkiye AND fotovoltaik", "Türkiye fotovoltaik AND"),
    ("Dengesiz AND", "tarih AND kübit", "tarih kübit AND"),
    ("Dengesiz AND", "ülke AND gölcük AND deprem", "ülke gölcük AND deprem AND"),
    ("Dengesiz AND", "istanbul AND laparoskopi", "istanbul laparoskopi AND"),
    ("Dengesiz AND", "tarih AND kriyovolkanizma", "tarih kriyovolkanizma AND"),
    ("Dengesiz AND", "teknoloji AND senkrotron", "teknoloji senkrotron AND"),
    ("Türkçe", "İSTANBUL AND (Boğaziçi OR boğazı)", "İSTANBUL Boğaziçi boğazı OR AND"),
    ("Türkçe", "Ankara’da OR Ankara'da", "Ankara’da Ankara'da OR"),
    ("Türkçe", "güneş AND (enerji OR enerjisi)", "güneş enerji enerjisi OR AND"),
    ("Türkçe", "IŞIK AND (foton OR fotonlar)", "IŞIK foton fotonlar OR AND"),
    ("Türkçe", "(rüzgar OR rüzgâr) AND (türbin OR türbinleri)", "rüzgar rüzgâr OR türbin türbinleri OR AND"),
    ("Sınır", "bulunamayanxyzq AND (enerji OR NOT güneş)", "bulunamayanxyzq enerji güneş NOT OR AND"),
    ("Sınır", "enerji AND NOT enerji", "enerji enerji NOT AND"),
    ("Sınır", "güneş OR güneş", "güneş güneş OR"),
    ("Sınır", "(enerji AND güneş) OR (enerji AND güneş)", "enerji güneş AND enerji güneş AND OR"),
)
OPS = frozenset({"AND", "OR", "NOT"})


def workload(seed=21):
    queries = [
        ("TERİM", "enerji", ("enerji",)),
        ("AND", "güneş AND enerji", ("güneş", "enerji")),
        ("OR", "müzik OR spor", ("müzik", "spor")),
        ("AND NOT", "enerji AND NOT rüzgar", ("enerji", "rüzgar")),
        ("PARANTEZ", "(güneş OR rüzgar) AND enerji", ("güneş", "rüzgar", "enerji")),
        ("NOT", "NOT bulunamayanxyzq", ("bulunamayanxyzq",)),
    ]
    random = Random(seed)
    templates = {
        "AND": "{} AND {}", "OR": "{} OR {}", "AND NOT": "{} AND NOT {}",
        "PARANTEZ": "({} OR {}) AND {}", "NOT": "NOT {}",
    }
    for family in ("AND", "OR", "AND NOT", "PARANTEZ"):
        combinations = set()
        count = 3 if family == "PARANTEZ" else 2
        while len(combinations) < 75:
            combinations.add(tuple(random.sample(TERMS, count)))
        queries.extend((family, templates[family].format(*terms), terms) for terms in sorted(combinations))
    return queries


def scan_shard(shard, base, verify, oracle_enabled, terms=TERMS):
    if verify:
        shard.verify()
    if not oracle_enabled:
        return {}
    # Arama motorunun postings dosyalarını kullanmadan saklanan metinleri baştan oku.
    analyzer = shard.analyzer
    normalized = {label: analyzer.analyze(label)[0] for label in terms}
    by_token = {token: set() for token in normalized.values()}
    wanted = by_token.keys()
    for doc_id in range(1, shard.doc_count + 1):
        doc = shard.document(doc_id)
        unique = set(analyzer.analyze(f"{doc.title}\n{doc.text}"))
        for token in wanted & unique:
            by_token[token].add(base + doc_id)
    return {label: by_token[token] for label, token in normalized.items()}


def inspect_shard(job):
    path, base, verify, oracle_enabled, terms, skips = job
    with DiskIndex(path, skips=skips) as shard:
        return scan_shard(shard, base, verify, oracle_enabled, terms)


def validate_indexes(indexes, first, *, verify, oracle_enabled, workers, terms=TERMS):
    oracle = {term: set() for term in terms}
    jobs = [
        (shard, end - shard.doc_count, verify, oracle_enabled and index is first)
        for index in indexes.values() if verify or index is first and oracle_enabled
        for shard, end in zip(index.shards, index.ends, strict=True)
    ]
    if len(jobs) > workers > 1:
        arguments = ((shard.root, base, check, scan, terms, shard.skips) for shard, base, check, scan in jobs)
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for completed, partial in enumerate(pool.map(inspect_shard, arguments), 1):
                for term, values in partial.items():
                    oracle[term].update(values)
                if len(jobs) >= 10 and (completed % 10 == 0 or completed == len(jobs)):
                    print(f"Dizin doğrulama ve metin taraması · {completed}/{len(jobs)} parça", file=sys.stderr, flush=True)
    else:
        for job in jobs:
            for term, values in scan_shard(*job, terms).items():
                oracle[term].update(values)
    return oracle


def expected(family, terms, oracle, universe):
    a, *rest = [oracle[term] for term in terms]
    if family == "TERİM":
        return a
    if family == "NOT":
        return universe - a
    b = rest[0]
    if family == "AND":
        return a & b
    if family == "OR":
        return a | b
    if family == "AND NOT":
        return a - b
    return (a | b) & rest[1]


def evaluate_reference(program, oracle, universe):
    stack = []
    for token in program:
        if token == "NOT":
            stack.append(universe - stack.pop())
        elif token in OPS:
            right, left = stack.pop(), stack.pop()
            stack.append(left & right if token == "AND" else left | right)
        else:
            stack.append(oracle[token])
    result, = stack
    return result


def benchmark(directory, *, codecs=("u32", "vb"), repeats=5, oracle_enabled=True, verify=True, workers=1, extended=False):
    if repeats < 1 or workers < 1:
        raise ValueError("Tekrar ve işçi sayısı en az 1 olmalı.")
    with ExitStack() as stack:
        indexes = {
            codec: stack.enter_context(SegmentedIndex(
                directory, codec="vb" if codec == "vb-skip" else codec, skips=codec == "vb-skip",
            ))
            for codec in codecs
        }
        first = next(iter(indexes.values()))
        programs = {query: tuple(program.split()) for _, query, program in HARD_CASES} if extended else {}
        terms = tuple(sorted(set(TERMS).union(*(set(program) - OPS for program in programs.values()))))
        oracle = validate_indexes(indexes, first, verify=verify, oracle_enabled=oracle_enabled, workers=workers, terms=terms)
        universe = set(range(1, first.doc_count + 1)) if oracle_enabled else None
        queries = workload()
        example_queries = set(queries[:6])
        queries.extend((family, query, programs[query]) for family, query, _ in HARD_CASES if query in programs)
        random = Random(22)
        random.shuffle(queries)
        elapsed = {codec: {} for codec in codecs}
        query_results = {}
        examples = []
        result_fingerprint = hashlib.sha256()
        for completed, (family, query, terms) in enumerate(queries, 1):
            if not oracle_enabled:
                target = first.search(query)
            elif query in programs:
                target = sorted(evaluate_reference(terms, oracle, universe))
            else:
                target = sorted(expected(family, terms, oracle, universe))
            counters = {}
            for codec, index in indexes.items():
                stats = QueryStats()
                if index.search(query, stats=stats) != target:
                    raise ValueError(f"Sonuçlar farklı. {codec}, {query!r}.")
                elapsed[codec][query] = []
                counters[codec] = asdict(stats)
            query_results[query] = {"family": family, "hits": len(target), "postings": counters}
            for _ in range(repeats):
                for codec in random.sample(list(codecs), len(codecs)):
                    start = perf_counter_ns()
                    actual = indexes[codec].search(query)
                    duration = (perf_counter_ns() - start) / 1_000_000
                    if actual != target:
                        raise ValueError(f"Tekrarlanan sorgu sonucu değişti. {codec}, {query!r}.")
                    elapsed[codec][query].append(duration)
            result_fingerprint.update(json.dumps([query, target], ensure_ascii=False).encode())
            if (family, query, terms) in example_queries:
                examples.append({"query": query, "count": len(target), "first_titles": [
                    first.document(doc_id).title for doc_id in target[:3]
                ]})
            if first.doc_count >= 100_000 and (completed % 50 == 0 or completed == len(queries)):
                print(f"Boole testi · {completed}/{len(queries)} sorgu", file=sys.stderr, flush=True)
        report = {}
        for codec, index in indexes.items():
            query_medians = [median(durations) for durations in elapsed[codec].values()]
            group_medians = {}
            for family, query, _ in queries:
                group_medians.setdefault(family, []).append(median(elapsed[codec][query]))
            report[codec] = {
                **index.statistics(), "p50_ms": median(query_medians),
                "p95_ms": quantiles(query_medians, n=100, method="inclusive")[94],
                "p50_ms_by_query_family": {family: median(durations) for family, durations in group_medians.items()},
                "decoded_ids": sum(row["postings"][codec]["decoded_ids"] for row in query_results.values()),
                "skipped_ids": sum(row["postings"][codec]["skipped_ids"] for row in query_results.values()),
                "jumps": sum(row["postings"][codec]["jumps"] for row in query_results.values()),
            }
        return {
            "build": first.manifest["build"], "counts": first.manifest["counts"], "query_count": len(queries),
            "environment": {"platform": platform.platform(), "python": platform.python_version()},
            "oracle": "independent_text_scan" if oracle_enabled else "cross_codec",
            "verified_shards": verify, "metric": "p50/p95 of per-query warm-run medians, candidate DocIDs only",
            "repeats": repeats, "results_sha256": result_fingerprint.hexdigest(), "codecs": report,
            "examples": examples, "queries": query_results, "measurements_ms": elapsed,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--codec", nargs="+", choices=("u32", "vb", "vb-skip"), default=["u32", "vb"])
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--skip-oracle", action="store_true")
    parser.add_argument("--skip-verify", action="store_true")
    parser.add_argument("--extended", action="store_true")
    args = parser.parse_args()
    result = benchmark(
        args.directory, codecs=tuple(args.codec), repeats=args.repeats,
        oracle_enabled=not args.skip_oracle, verify=not args.skip_verify, workers=args.workers, extended=args.extended,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key not in {"queries", "measurements_ms"}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
