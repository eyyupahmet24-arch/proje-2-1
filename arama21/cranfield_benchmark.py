"""Cranfield koleksiyonunda AND ve terim birleşimi tabanlarını karşılaştır."""

import argparse
from collections import Counter
from hashlib import file_digest
import json
from math import ceil, log2
from pathlib import Path
import re
from statistics import fmean, median
from tarfile import TarError, open as open_tar
from tempfile import TemporaryDirectory
from time import perf_counter

from . import DiskIndex, Document, InvertedIndex, TextAnalyzer, rank_expression, write_index
from .query import And, Or, Term
from .ranking import B, K1


CRANFIELD_SHA256 = "8c48a8412e4a7e6e0dd5af99c959f8d75fdf88135602adc1a56aa22770652d64"
SYSTEMS = ("and_docid", "and_bm25", "union_bm25")
SECTION = re.compile(r"^\.([ITABW])(?: ([^\r\n]*))?\r?$", re.MULTILINE)


def _records(text):
    fields = {}
    markers = list(SECTION.finditer(text))
    for position, marker in enumerate(markers):
        field, value = marker.groups()
        if field == "I":
            if fields:
                yield fields
            fields = {"I": value.strip()}
        else:
            end = markers[position + 1].start() if position + 1 < len(markers) else len(text)
            fields[field] = text[marker.end():end].strip()
    if fields:
        yield fields


def _load(path):
    with path.open("rb") as source:
        digest = file_digest(source, "sha256").hexdigest()
    if digest != CRANFIELD_SHA256:
        raise ValueError("Cranfield arşivi SHA-256 doğrulamasını geçemedi.")
    with open_tar(path, "r:gz") as archive:
        documents = list(_records(archive.extractfile("cran.all.1400").read().decode("utf-8")))
        queries = list(_records(archive.extractfile("cran.qry").read().decode("utf-8")))
        qrel_rows = archive.extractfile("cranqrel").read().decode("utf-8").splitlines()

    document_ids = {row["I"] for row in documents}
    expected_qids = {str(number) for number in range(1, len(queries) + 1)}
    qrels = {qid: {} for qid in expected_qids}
    grades = Counter()
    for row in qrel_rows:
        qid, doc_id, grade = row.split()
        grade = int(grade)
        if qid not in expected_qids or doc_id not in document_ids or doc_id in qrels[qid]:
            raise ValueError("Cranfield ilgililik etiketi bir belgeye ve sorguya tekil olarak bağlanamadı.")
        qrels[qid][doc_id] = max(0, grade)
        grades[grade] += 1
    if len(documents) != len(document_ids) or len(documents) != 1400 or len(queries) != 225 or grades != {
        -1: 225, 1: 128, 2: 387, 3: 734, 4: 363,
    } or not all(qrels.values()):
        raise ValueError("Cranfield belge, sorgu veya etiket sayısı beklenen koleksiyonla uyuşmuyor.")
    return sorted(documents, key=lambda row: int(row["I"])), queries, qrels, grades


def _metrics(doc_ids, qrels):
    relevant = sum(grade > 0 for grade in qrels.values())
    retrieved = 0
    precision_sum = 0.0
    for position, doc_id in enumerate(doc_ids, 1):
        if qrels.get(doc_id, 0) > 0:
            retrieved += 1
            precision_sum += retrieved / position
    gains = [qrels.get(doc_id, 0) for doc_id in doc_ids[:10]]
    ideal = sorted(qrels.values(), reverse=True)[:10]

    def dcg(grades):
        return sum((2 ** grade - 1) / log2(position + 1) for position, grade in enumerate(grades, 1))

    ideal_dcg = dcg(ideal)
    return precision_sum / relevant if relevant else 0.0, dcg(gains) / ideal_dcg if ideal_dcg else 0.0


def _query_rows(index, queries, qrels, external_ids):
    for number, query in enumerate(queries, 1):
        qid = str(number)
        terms = tuple(Term(term) for term in dict.fromkeys(index.analyzer.analyze(query["W"])))
        if not terms:
            raise ValueError(f"Cranfield sorgusunda aranabilir terim yok. Sorgu {qid}.")
        and_query = And(terms)

        started = perf_counter()
        baseline = index.evaluate(and_query)
        baseline_ms = (perf_counter() - started) * 1000
        narrowed = rank_expression(index, and_query, limit=index.doc_count)
        union = rank_expression(index, Or(terms), limit=index.doc_count)
        if set(baseline) != {hit.doc_id for hit in narrowed.hits}:
            raise ValueError(f"BM25 ve Boole AND adayları farklı. Sorgu {qid}.")

        runs = (
            (baseline, baseline_ms, 0.0, None),
            ([hit.doc_id for hit in narrowed.hits], narrowed.candidate_ms, narrowed.ranking_ms, narrowed.hits),
            ([hit.doc_id for hit in union.hits], union.candidate_ms, union.ranking_ms, union.hits),
        )
        for system, (ids, candidate_ms, ranking_ms, hits) in zip(SYSTEMS, runs, strict=True):
            doc_ids = [external_ids[doc_id] for doc_id in ids]
            ap, ndcg = _metrics(doc_ids, qrels[qid])
            yield {
                "system": system, "query_id": qid, "original_query_id": query["I"], "ap": ap, "ndcg_at_10": ndcg,
                "candidate_count": len(ids), "candidate_ms": candidate_ms, "ranking_ms": ranking_ms,
                "adjacent_score_ties": sum(a.score == b.score for a, b in zip(hits, hits[1:])) if hits else 0,
                "top_10_doc_ids": doc_ids[:10],
            }


def _summary(rows):
    candidate_times = sorted(row["candidate_ms"] for row in rows)
    ranking_times = sorted(row["ranking_ms"] for row in rows)
    p95_index = ceil(0.95 * len(rows)) - 1
    return {
        "map": fmean(row["ap"] for row in rows), "ndcg_at_10": fmean(row["ndcg_at_10"] for row in rows),
        "zero_results": sum(row["candidate_count"] == 0 for row in rows),
        "mean_candidate_count": fmean(row["candidate_count"] for row in rows),
        "adjacent_score_ties": sum(row["adjacent_score_ties"] for row in rows),
        "candidate_ms_p50": median(candidate_times), "candidate_ms_p95": candidate_times[p95_index],
        "ranking_ms_p50": median(ranking_times), "ranking_ms_p95": ranking_times[p95_index],
    }


def benchmark(path):
    documents, queries, qrels, grades = _load(path)
    memory = InvertedIndex(TextAnalyzer("en"))
    external_ids = {}
    for row in documents:
        internal_id = memory.add(Document(row["T"], row["W"]))
        external_ids[internal_id] = row["I"]
    with TemporaryDirectory(prefix="arama21-cranfield-") as temporary:
        directory = Path(temporary) / "index"
        write_index(memory, directory)
        with DiskIndex(directory) as index:
            rows = list(_query_rows(index, queries, qrels, external_ids))
    return {
        "dataset": "Cranfield", "archive_sha256": CRANFIELD_SHA256, "documents": len(documents),
        "queries": len(queries), "qrel_grade_counts": dict(sorted(grades.items())),
        "settings": {
            "index_codec": "vb", "analyzer": "en / Snowball / stop words", "fields": ["title", "text"],
            "k1": K1, "b": B, "qrel_conversion": "-1 -> 0", "ap_relevant": "grade >= 1",
            "ndcg_gain": "2^grade - 1", "score_ties": "ascending internal DocID",
        },
        "document_id_map": external_ids,
        "systems": {system: _summary([row for row in rows if row["system"] == system]) for system in SYSTEMS},
        "per_query": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = benchmark(args.archive)
        args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, TarError) as exc:
        parser.exit(2, f"Hata. {exc}\n")
    print(json.dumps(result["systems"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
