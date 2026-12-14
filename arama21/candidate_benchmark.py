"""Elle yazılmış Türkçe sorgu senaryolarında aday kapsamını karşılaştır."""

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from .text import TextAnalyzer
from .wiki import SegmentedIndex


def contains_phrase(tokens, phrase):
    """Aynı alan içinde, bitişik ve aynı sıradaki sözcükleri ara."""
    size = len(phrase)
    return any(tokens[start:start + size] == phrase for start in range(len(tokens) - size + 1))


def evaluate_scenario(index, scenario, title_ids, analyzer):
    variants = {}
    for name in ("baseline", "expanded"):
        query = scenario[name]
        start = perf_counter_ns()
        ids = index.search(query)
        variants[name] = {"query": query, "ids": set(ids), "duration_ms": (perf_counter_ns() - start) / 1_000_000}
    original = variants["baseline"]["ids"]
    expanded = variants["expanded"]["ids"]
    phrases = [analyzer.analyze(phrase) for phrase in scenario["phrases"]]
    if any(not phrase for phrase in phrases):
        raise ValueError(f"Boş ifade. Senaryo {scenario['id']}")
    hits = {}
    for doc_id in original | expanded:
        doc = index.document(doc_id)
        title = analyzer.analyze(doc.title)
        title_hit = any(contains_phrase(title, phrase) for phrase in phrases)
        body_hit = title_hit
        if not title_hit:
            tokens = analyzer.analyze(doc.text)
            body_hit = any(contains_phrase(tokens, phrase) for phrase in phrases)
        hits[doc_id] = title_hit, body_hit

    missing = [title for title in scenario["anchors"] if title not in title_ids]
    for variant in variants.values():
        ids = variant.pop("ids")
        variant["candidates"] = len(ids)
        variant["title_phrase_hits"] = sum(hits[i][0] for i in ids)
        variant["title_or_body_phrase_hits"] = sum(hits[i][1] for i in ids)
        variant["anchors_found"] = [title for title in scenario["anchors"] if title_ids.get(title) in ids]
    return {
        **{key: scenario[key] for key in ("id", "request", "phrases", "anchors")},
        "anchors_missing_from_snapshot": missing, "added_by_expanded": len(expanded - original),
        "removed_by_expanded": len(original - expanded), **variants,
    }


def run(index, scenarios):
    wanted = {title for scenario in scenarios for title in scenario["anchors"]}
    title_ids = {}
    for doc_id in range(1, index.doc_count + 1):
        title = index.document(doc_id).title
        if title in wanted:
            title_ids[title] = doc_id
            if title_ids.keys() == wanted:
                break
    analyzer = TextAnalyzer("tr", stemming=False, stop_words=False)
    rows = [evaluate_scenario(index, scenario, title_ids, analyzer) for scenario in scenarios]
    totals = Counter()
    for row in rows:
        totals["available_anchors"] += len(row["anchors"]) - len(row["anchors_missing_from_snapshot"])
        for name in ("baseline", "expanded"):
            totals[f"{name}_anchors_found"] += len(row[name]["anchors_found"])
            totals[f"{name}_candidates"] += row[name]["candidates"]
    return {
        "documents": index.doc_count, "scenarios": rows, "totals": dict(totals),
        "method": "Manually drafted candidate queries and anchor titles; exact normalized phrase diagnostics; no ranked output or exhaustive relevance labels.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("scenarios", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    scenarios = json.loads(args.scenarios.read_text(encoding="utf-8"))
    with SegmentedIndex(args.index) as index:
        result = run(index, scenarios)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result["totals"], ensure_ascii=False))


if __name__ == "__main__":
    main()
