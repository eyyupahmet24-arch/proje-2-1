"""Faz 6A sabit Türkçe sorgu örneklerinde planları ve adayları karşılaştır."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from urllib.error import URLError

from .intent import compile_rules
from .intent_model import model_plan
from .query import QuerySyntaxError
from .wiki import SegmentedIndex


def run_cases(index, cases, planner):
    rows = []
    for case in cases:
        expected = set(index.search(case["expected"]))
        started = perf_counter()
        row = dict(case)
        try:
            plan = planner(case["text"], index.analyzer)
        except (QuerySyntaxError, URLError, TimeoutError, json.JSONDecodeError, KeyError, IndexError) as exc:
            row.update(error=str(exc), plan_ms=round((perf_counter() - started) * 1000, 3))
        else:
            row["plan_ms"] = round((perf_counter() - started) * 1000, 3)
            actual = set(index.search(plan.query))
            row.update(
                query=plan.query,
                conditions=plan.conditions,
                notes=plan.notes,
                candidates=len(actual),
                expected_candidates=len(expected),
                same_candidates=actual == expected,
                expected_only=len(expected - actual),
                actual_only=len(actual - expected),
                condition_status_matches=bool(plan.conditions) == case["unapplied"],
            )
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model-port", type=int, help="Yerelde açık llama-server portu")
    parser.add_argument("--model-label", help="Ağırlık sürümü ve niceleme adı")
    args = parser.parse_args()
    if args.model_port is not None and not args.model_label:
        parser.error("--model-port ile --model-label gerekli")

    def planner(text, analyzer):
        if args.model_port is not None:
            return model_plan(text, analyzer, port=args.model_port)
        return compile_rules(text, analyzer)

    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    with SegmentedIndex(args.index) as index:
        rows = run_cases(index, cases, planner)
        metadata = index.manifest["build"]
    pilot = [row for row in rows if row["split"] == "pilot"]
    result = {
        "variant": args.model_label or "rules",
        "index": metadata,
        "pilot_cases": len(pilot),
        "matching_pilot_cases": sum(row.get("same_candidates", False) and row.get("condition_status_matches", False)
                                    for row in pilot),
        "rows": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
