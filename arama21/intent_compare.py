"""Aynı Türkçe sorgu kümesinde tamamlanan model koşularını karşılaştır."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import mean

from .intent_long_benchmark import evaluate_case, summarize
from .intent_model import recover_explicit_exclusion
from .query import QuerySyntaxError
from .wiki import SegmentedIndex


def compare(cases_path, run_paths):
    data = cases_path.read_bytes()
    cases = json.loads(data)
    unique = {case["id"]: case for case in cases}
    if len(unique) != len(cases):
        raise ValueError("Test kimlikleri tekrarlanıyor.")
    fingerprint = sha256(data).hexdigest()
    reference_index = None
    runs = {}
    results = {}
    for path in run_paths:
        with path.open(encoding="utf-8") as source:
            header = json.loads(source.readline())
            rows = [json.loads(line) for line in source]
        keyed = {row["id"]: row for row in rows}
        if len(rows) != len(cases) or keyed.keys() != unique.keys() or header["cases_sha256"] != fingerprint:
            raise ValueError(f"Koşu eksik veya başka bir sorgu kümesine ait. {path}")
        if reference_index is None:
            reference_index = header["index"]
        if reference_index != header["index"]:
            raise ValueError(f"Koşu farklı bir dizine ait. {path}")
        name = header["label"]
        if name in runs:
            raise ValueError(f"Tekrarlanan koşu etiketi. {name}")
        runs[name] = keyed
        detail = summarize(rows)
        detail["empty_candidates"] = sum(row.get("candidate_count") == 0 for row in rows)
        detail["finish_reasons"] = dict(Counter(row["finish_reason"] for row in rows if row.get("finish_reason")))
        detail["error_reasons"] = dict(Counter(row["error"] for row in rows if "error" in row))
        for family, stats in detail["by_family"].items():
            family_rows = [row for row in rows if row["family"] == family]
            stats["errors"] = sum("error" in row for row in family_rows)
            stats["jaccard"] = mean(row.get("jaccard", 0) for row in family_rows)
        results[name] = {"experiment": header, "metrics": detail}

    pairs = []
    for left, right in combinations(runs, 2):
        outcomes = Counter((bool(runs[left][key].get("exact")), bool(runs[right][key].get("exact"))) for key in unique)
        pairs.append({
            "left": left, "right": right, "both": outcomes[True, True],
            "left_only": outcomes[True, False], "right_only": outcomes[False, True],
            "neither": outcomes[False, False],
        })
    return {"cases": len(cases), "test_sha256": fingerprint, "runs": results, "paired": pairs}


def replay(index_path, cases_path, raw_path, destination):
    """Re-evaluate recorded output without requesting new model tokens."""
    data = cases_path.read_bytes()
    cases = {case["id"]: case for case in json.loads(data)}
    with raw_path.open(encoding="utf-8") as source:
        header = json.loads(source.readline())
        rows = [json.loads(line) for line in source]
    if (header["cases_sha256"] != sha256(data).hexdigest()
            or len(rows) != len(cases) or {row["id"] for row in rows} != cases.keys()):
        raise ValueError("Ham model koşusu eksik veya farklı bir test kümesine ait.")
    expected = {}
    with SegmentedIndex(index_path) as index:
        if index.manifest["build"] != header["index"]:
            raise ValueError("Yeniden yürütme dizini kaynak koşudan farklı.")
        for row in rows:
            if "rejected_output" not in row:
                continue
            case = cases[row["id"]]
            try:
                plan = recover_explicit_exclusion(row["rejected_output"], case["text"], index.analyzer)
            except (QuerySyntaxError, json.JSONDecodeError):
                continue
            expression = case["expected"]
            if expression not in expected:
                expected[expression] = set(index.search(expression))
            row["original_error"] = row.pop("error")
            row.update(evaluate_case(index, case, expected[expression], plan, row["plan_ms"]))
    header["label"] += "-replay"
    header["replay"] = "verified_top_level_not"
    with destination.open("w", encoding="utf-8") as target:
        for row in [header, *rows]:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--replay-index", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.replay_index:
        if len(args.runs) != 1:
            parser.error("Yeniden yürütme için bir ham koşu gerekli.")
        replay(args.replay_index, args.cases, args.runs[0], args.output)
        return
    result = compare(args.cases, args.runs)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
