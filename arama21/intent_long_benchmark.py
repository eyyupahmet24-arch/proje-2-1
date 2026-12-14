"""Uzun sorgu karşılaştırması. Sonuçlar sorgu başına diske yazılır."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter
from urllib.error import URLError

from .intent import compile_plan, compile_rules, normalize
from .intent_model import (
    BOOLEAN_PROMPT, COMPACT_PROMPT, EXAMPLES_PROMPT, HYBRID_PROMPT, PLAN_PROMPT, QWEN4_MODEL, GatewayRequestError,
    compile_boolean_response, compile_model_response, extract_constraints, request_plan, unpack_plan,
)
from .query import QuerySyntaxError
from .wiki import SegmentedIndex


GATEWAY_BOOLEAN_PROMPT = (BOOLEAN_PROMPT + "\nYalnızca q, x, u alanlarından oluşan tek satır JSON yaz. "
                          "Açıklama, ek alan ve Markdown ekleme.")
PROMPTS = {"compact": COMPACT_PROMPT, "examples": EXAMPLES_PROMPT, "original": PLAN_PROMPT,
           "boolean": BOOLEAN_PROMPT, "hybrid": HYBRID_PROMPT, "boolean-json": GATEWAY_BOOLEAN_PROMPT}
BOOLEAN_PROMPTS = {"boolean", "hybrid", "boolean-json"}


def evaluate_case(index, case, expected, plan, plan_ms):
    started = perf_counter()
    actual = set(index.search(plan.query))
    elapsed = (perf_counter() - started) * 1000
    overlap = len(expected & actual)
    union = len(expected | actual)
    condition = case["condition"]
    conditions_ok = len(plan.conditions) == bool(condition) and (
        not condition or any(normalize(condition.split()[0]) in normalize(row) for row in plan.conditions)
    )
    return {
        "query": plan.query, "conditions": plan.conditions, "plan_ms": round(plan_ms, 3),
        "search_ms": round(elapsed, 3), "candidate_count": len(actual), "expected_count": len(expected),
        "intersection": overlap, "jaccard": overlap / union if union else 1.0,
        "conditions_ok": conditions_ok, "exact": actual == expected and conditions_ok,
    }


def read_existing(path, metadata):
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as source:
        header = json.loads(source.readline())
        if header != metadata:
            raise ValueError("Mevcut çıktı farklı deney ayarlarıyla oluşturulmuş.")
        rows = {}
        for line in source:
            if line.endswith("\n"):
                row = json.loads(line)
                rows[row["id"]] = row
            else:
                # A stopped process can leave the last record incomplete.
                break
    with path.open("rb+") as source:
        source.seek(0, 2)
        end = source.tell()
        if end:
            source.seek(end - 1)
            if source.read(1) != b"\n":
                source.seek(max(0, end - 65536))
                start = source.tell()
                last = source.read().rfind(b"\n")
                if last < 0:
                    raise ValueError("Deney günlüğünde tamamlanmış satır bulunamadı.")
                source.truncate(start + last + 1)
    return rows


def summarize(rows):
    by_family = defaultdict(list)
    for row in rows:
        by_family[row["family"]].append(row)
    durations = [row["plan_ms"] for row in rows]
    return {
        "cases": len(rows), "exact": sum(row.get("exact", False) for row in rows),
        "errors": sum("error" in row for row in rows),
        "jaccard": sum(row.get("jaccard", 0) for row in rows) / len(rows),
        "median_plan_ms": median(durations),
        "p95_plan_ms": quantiles(durations, n=20, method="inclusive")[-1] if len(durations) > 1 else durations[0],
        "completion_tokens": sum(row.get("completion_tokens", 0) or 0 for row in rows),
        "prompt_tokens": sum(row.get("prompt_tokens", 0) or 0 for row in rows),
        "cached_prompt_tokens": sum(row.get("cached_prompt_tokens", 0) or 0 for row in rows),
        "by_family": {family: {"cases": len(items), "exact": sum(row.get("exact", False) for row in items)}
                      for family, items in by_family.items()},
    }


def infer(case, port, metadata, timeout, gateway_key=None):
    started = perf_counter()
    compact = metadata["prompt"] != "original"
    text = case["text"]
    constraints = None
    if metadata["prompt"] == "hybrid":
        text, constraints = extract_constraints(text)
    content, usage, finish = request_plan(
        text, port=port, gateway_key=gateway_key, timeout=timeout, prompt=PROMPTS[metadata["prompt"]],
        max_tokens=metadata["max_tokens"], compact=compact, boolean=metadata["prompt"] in BOOLEAN_PROMPTS,
    )
    tokens = {
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
        "cached_prompt_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
        "finish_reason": finish,
    }
    wait = usage.get("gateway_wait_seconds", 0)
    if usage.get("gateway_retries"):
        tokens.update(gateway_retries=usage["gateway_retries"], gateway_wait_ms=round(wait * 1000, 3))
    return content, tokens, constraints, (perf_counter() - started - wait) * 1000


def evaluate_python_pair(index, case, expected, content, finish, inference_ms):
    def evaluate(python_assist):
        started = perf_counter()
        try:
            plan, repair = compile_model_response(content, case["text"], index.analyzer, finish=finish,
                                                  python_assist=python_assist)
        except (QuerySyntaxError, json.JSONDecodeError) as exc:
            return {"error": str(exc), "plan_ms": round(inference_ms + (perf_counter() - started) * 1000, 3)}
        result = evaluate_case(index, case, expected, plan, inference_ms + (perf_counter() - started) * 1000)
        if repair:
            result["repair"] = repair
        return result

    direct = evaluate(False)
    assisted = evaluate(True) if "error" in direct else direct.copy()
    return {**direct, "raw_output": content, "inference_ms": round(inference_ms, 3), "python_assisted": assisted}


def summarize_python_comparison(rows):
    outcomes = Counter((bool(row.get("exact")), bool(row["python_assisted"].get("exact"))) for row in rows)
    direct = summarize(rows)
    assisted = summarize([{"family": row["family"], **row["python_assisted"]} for row in rows])
    for metrics in (direct, assisted):
        for field in ("completion_tokens", "prompt_tokens", "cached_prompt_tokens"):
            metrics.pop(field)
    return {
        "without_python_assistance": direct,
        "with_python_assistance": assisted,
        "both_exact": outcomes[True, True],
        "assisted_only": outcomes[False, True],
        "direct_only": outcomes[True, False],
        "neither_exact": outcomes[False, False],
        "repairs": dict(Counter(row["python_assisted"]["repair"] for row in rows if "repair" in row["python_assisted"])),
        "model_calls": len(rows),
        "additional_model_calls_for_assistance": 0,
    }


def run(index, cases, output, metadata, port, *, timeout, workers=1, gateway_key=None):
    existing = read_existing(output, metadata)
    expected_sets = {}
    pending = [case for case in cases if case["id"] not in existing]
    use_model = port is not None or gateway_key is not None
    compare_python = bool(metadata.get("compare_python_assist"))
    with ThreadPoolExecutor(max_workers=workers) as pool, output.open("a", encoding="utf-8", buffering=1) as target:
        if not existing and target.tell() == 0:
            target.write(json.dumps(metadata, ensure_ascii=False) + "\n")
        futures = {}
        for position, case in enumerate(pending):
            completed = len(cases) - len(pending) + position + 1
            if use_model:
                for other in pending[position:position + workers]:
                    if other["id"] not in futures:
                        futures[other["id"]] = pool.submit(infer, other, port, metadata, timeout, gateway_key)
            expression = case["expected"]
            if expression not in expected_sets:
                expected_sets[expression] = set(index.search(expression))
            row = {"id": case["id"], "family": case["family"]}
            started = perf_counter()
            plan_ms = None
            if compare_python:
                content, tokens, _, inference_ms = futures.pop(case["id"]).result()
                row.update(tokens)
                row.update(evaluate_python_pair(index, case, expected_sets[expression], content,
                                                tokens.get("finish_reason"), inference_ms))
            else:
                try:
                    if not use_model:
                        plan = compile_rules(case["text"], index.analyzer)
                    else:
                        content, tokens, constraints, plan_ms = futures.pop(case["id"]).result()
                        row.update(tokens)
                        if not isinstance(content, str):
                            raise QuerySyntaxError("Model yanıtı boş.")
                        try:
                            started = perf_counter()
                            if metadata["prompt"] in BOOLEAN_PROMPTS:
                                plan = compile_boolean_response(content, case["text"], index.analyzer,
                                                                constraints=constraints)
                            else:
                                plan = compile_plan(unpack_plan(content, compact=metadata["prompt"] != "original"),
                                                    case["text"], index.analyzer)
                        except (QuerySyntaxError, json.JSONDecodeError):
                            row["rejected_output"] = content[:1600]
                            raise
                except (URLError, TimeoutError):
                    # Unattempted requests must stay pending after a server interruption.
                    raise
                except (QuerySyntaxError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
                    row.update(error=str(exc), plan_ms=round((plan_ms or 0) + (perf_counter() - started) * 1000, 3))
                else:
                    duration = (plan_ms or 0) + (perf_counter() - started) * 1000
                    row.update(evaluate_case(index, case, expected_sets[expression], plan, duration))
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
            existing[case["id"]] = row
            if completed % 25 == 0 or completed == len(cases):
                print(f"{metadata['label']} {completed}/{len(cases)}", flush=True)
    rows = [existing[case["id"]] for case in cases]
    summary = summarize(rows)
    if compare_python:
        summary["python_comparison"] = summarize_python_comparison(rows)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("output", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--port", type=int)
    source.add_argument("--gateway-qwen4", action="store_true", help="Qwen4'ü Vercel AI Gateway üzerinden çalıştır")
    parser.add_argument("--label")
    parser.add_argument("--prompt", choices=PROMPTS, default="compact")
    parser.add_argument("--max-tokens", type=int, default=160)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--timeout", type=float, default=90)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--compare-python-assist", action="store_true", help="Aynı ham yanıtı iki modda yürüt")
    parser.add_argument("--model-sha256", help="Yerel ağırlık dosyasının özeti")
    args = parser.parse_args()
    if args.workers < 1 or args.max_tokens < 1:
        parser.error("İşçi ve token sınırı pozitif olmalı.")
    gateway_key = os.environ.get("AI_GATEWAY_API_KEY", "").strip() if args.gateway_qwen4 else None
    if args.gateway_qwen4 and not gateway_key:
        parser.error("Qwen4 için AI_GATEWAY_API_KEY ortam değişkeni gerekli.")
    use_model = args.port is not None or args.gateway_qwen4
    if args.compare_python_assist and (not use_model or args.prompt not in {"boolean", "boolean-json"}):
        parser.error("Python karşılaştırması için model ve boolean veya boolean-json istemi gerekli.")
    data = args.cases.read_bytes()
    cases = json.loads(data)[:args.limit]
    if not cases or len(cases) != len({case["id"] for case in cases}):
        parser.error("Sorgu listesi boş veya kimlikler tekrarlanıyor.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with SegmentedIndex(args.index) as index:
        metadata = {
            "label": args.label or (QWEN4_MODEL if args.gateway_qwen4 else "rules"),
            "cases": len(cases), "cases_sha256": sha256(data).hexdigest(),
            "documents": index.doc_count, "index": index.manifest["build"],
            "prompt": args.prompt if use_model else None,
            "prompt_sha256": sha256(PROMPTS[args.prompt].encode()).hexdigest() if use_model else None,
            "max_tokens": args.max_tokens if use_model else None,
            **({"workers": args.workers} if use_model else {}),
            **({"compare_python_assist": "grounded-exclusions-v1"} if args.compare_python_assist else {}),
            **({"model_sha256": args.model_sha256} if args.model_sha256 else {}),
            **({"provider": "vercel-ai-gateway", "model": QWEN4_MODEL, "reasoning_effort": "none"}
               if args.gateway_qwen4 else {}),
        }
        try:
            metrics = run(index, cases, args.output, metadata, args.port, timeout=args.timeout,
                          workers=args.workers, gateway_key=gateway_key)
        except GatewayRequestError as exc:
            parser.exit(2, f"{exc}\n")
    summary = {"experiment": metadata, "metrics": metrics}
    args.output.with_suffix(".summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
