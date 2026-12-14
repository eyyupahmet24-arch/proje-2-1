from hashlib import sha256
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from arama21 import Document, InvertedIndex, TextAnalyzer
from arama21.intent import IntentPlan
from arama21.intent_compare import compare
from arama21.intent_long_benchmark import evaluate_case, read_existing, run, summarize
from arama21.intent_long_cases import scenarios
from arama21.intent_model import (
    BOOLEAN_PROMPT, BOOLEAN_SCHEMA, GATEWAY_URL, QWEN4_MODEL, GatewayRequestError,
    RETRY_BOOLEAN_PROMPT, compile_boolean_response, compile_grounded_model_response, compile_model_response,
    compile_short_explicit_query, extract_constraints, recover_explicit_exclusion, request_plan, unpack_plan,
    verify_grounded_model_plan,
)
from arama21.query import QuerySyntaxError, parse_query
from arama21.wiki_console import run_console


class LongQueryTests(unittest.TestCase):
    def test_gateway_uses_same_boolean_prompt_and_measures_candidate_results(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.extend([Document("", text) for text in ("güneş enerji", "güneş enerji kömür", "rüzgâr")])
        case = {"id": "1", "text": "Güneş ve enerji, metninde kömür geçmeyen makaleler.",
                "family": "metin-dışlama", "expected": "güneş AND enerji AND NOT kömür", "condition": ""}
        metadata = {"label": QWEN4_MODEL, "prompt": "boolean", "max_tokens": 80}
        plan = {"q": "güneş AND enerji", "x": ["kömür"], "u": []}
        response = {"choices": [{"message": {"content": json.dumps(plan)}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 320, "completion_tokens": 22}}
        key = "fixture-key-not-real"
        with TemporaryDirectory() as folder:
            output = Path(folder) / "gateway.jsonl"
            with patch("arama21.intent_model.urlopen", return_value=BytesIO(json.dumps(response).encode())) as send:
                metrics = run(index, [case], output, metadata, None, gateway_key=key, timeout=5)
            request = send.call_args.args[0]
            body = json.loads(request.data)
            self.assertEqual(request.full_url, GATEWAY_URL)
            self.assertEqual(request.get_header("Authorization"), f"Bearer {key}")
            self.assertEqual(body["model"], QWEN4_MODEL)
            self.assertEqual(body["messages"], [{"role": "system", "content": BOOLEAN_PROMPT},
                                                {"role": "user", "content": case["text"]}])
            self.assertEqual(body["response_format"]["json_schema"]["schema"], BOOLEAN_SCHEMA)
            self.assertEqual(body["max_tokens"], 80)
            self.assertEqual(body["reasoning"], {"effort": "none"})
            self.assertNotIn("chat_template_kwargs", body)
            self.assertEqual((metrics["exact"], metrics["completion_tokens"]), (1, 22))
            self.assertNotIn(key, output.read_text(encoding="utf-8"))

    def test_gateway_auth_failure_is_not_scored_as_a_model_result(self):
        forbidden = HTTPError(GATEWAY_URL, 401, "unauthorized", {}, None)
        with patch("arama21.intent_model.urlopen", side_effect=forbidden):
            with self.assertRaises(GatewayRequestError) as error:
                request_plan("güneş", gateway_key="fixture-key-not-real")
        self.assertEqual(error.exception.status, 401)

    def test_gateway_retries_a_rate_limited_request_after_waiting(self):
        limited = HTTPError(GATEWAY_URL, 429, "limited", {"Retry-After": "8"}, None)
        response = BytesIO(b'{"choices":[{"message":{"content":"{}"}}]}')
        with patch("arama21.intent_model.urlopen", side_effect=[limited, response]) as send, \
                patch("arama21.intent_model.sleep") as wait, patch("arama21.intent_model.uniform", return_value=0):
            content, usage, _ = request_plan("güneş", gateway_key="fixture-key-not-real")
        self.assertEqual(content, "{}")
        self.assertEqual(usage["gateway_retries"], 1)
        self.assertEqual(send.call_count, 2)
        wait.assert_called_once_with(8)

    def test_case_counts_labels_and_split(self):
        dev, test = scenarios()
        self.assertEqual((len(dev), len(test)), (80, 1000))
        self.assertEqual(len({row["text"] for row in dev + test}), 1080)
        self.assertTrue(all(len(row["text"].split()) >= 20 for row in test))
        self.assertFalse({row["expected"] for row in dev} & {row["expected"] for row in test})
        self.assertEqual(test, scenarios()[1])
        analyzer = TextAnalyzer("tr")
        for expression in {row["expected"] for row in dev + test}:
            parse_query(expression, analyzer)

    def test_exact_candidate_metric_and_condition_check(self):
        class Index:
            def search(self, query):
                return [1, 2]

        case = {"condition": "kömür hariç"}
        plan = IntentPlan("enerji", ("Uygulanmayan koşul · kömür hariç",))
        result = evaluate_case(Index(), case, {1, 3}, plan, 10)
        self.assertEqual(result["jaccard"], 1 / 3)
        self.assertFalse(result["exact"])
        self.assertTrue(evaluate_case(Index(), case, {1, 2}, plan, 10)["exact"])
        self.assertFalse(evaluate_case(Index(), case, {1, 2}, IntentPlan("enerji"), 10)["exact"])

    def test_resume_rejects_different_settings(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "result.jsonl"
            path.write_text('{"label":"rules"}\n{"id":"item-1"}\n', encoding="utf-8")
            self.assertEqual(read_existing(path, {"label": "rules"}), {"item-1": {"id": "item-1"}})
            with self.assertRaises(ValueError):
                read_existing(path, {"label": "model"})

    def test_summary_counts_failures_as_zero(self):
        result = summarize([
            {"family": "AND", "plan_ms": 4, "exact": True, "jaccard": 1, "completion_tokens": 20},
            {"family": "AND", "plan_ms": 6, "error": "invalid JSON"},
        ])
        self.assertEqual((result["exact"], result["errors"], result["median_plan_ms"]), (1, 1, 5))
        self.assertEqual((result["jaccard"], result["completion_tokens"]), (0.5, 20))

    def test_resume_truncates_only_an_incomplete_line(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "result.jsonl"
            complete = b'{"label":"rules"}\n{"id":"item-1"}\n'
            path.write_bytes(complete + b'{"id":"item-')
            self.assertEqual(read_existing(path, {"label": "rules"}), {"item-1": {"id": "item-1"}})
            self.assertEqual(path.read_bytes(), complete)

    def test_compact_plan_uses_same_semantics(self):
        self.assertEqual(
            unpack_plan('{"b":[[["tarih"],["ankara","izmir"]]],"x":["osmanlı"],"u":[]}', compact=True),
            {"branches": [{"required_groups": [["tarih"], ["ankara", "izmir"]]}],
             "text_exclusions": ["osmanlı"], "unapplied_conditions": []},
        )

    def test_boolean_protocol_preserves_groups_and_exclusion(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.extend([Document("", text) for text in ("cam sanat", "metal sanayi", "cam müze sanat", "cam sanayi")])
        text = "Ya cam ve sanat ya da metal ve sanayi olsun, metninde müze geçmeyen belgeleri bul."
        output = '{"q":"(cam AND sanat) OR (metal AND sanayi)","x":["müze"],"u":[]}'
        self.assertEqual(index.search(compile_boolean_response(output, text, index.analyzer).query), [1, 2])
        with self.assertRaises(QuerySyntaxError):
            compile_boolean_response('{"q":"cam AND NOT müze","x":["müze"],"u":[]}', text, index.analyzer)

    def test_hybrid_keeps_model_separate_from_exclusions(self):
        analyzer = TextAnalyzer("tr")
        text = "Kömür hariç güneş ve enerji, metninde petrol geçmeyen makaleler."
        surface, constraints = extract_constraints(text)
        self.assertNotIn("petrol", surface)
        self.assertNotIn("kömür", surface)
        plan = compile_boolean_response('{"q":"güneş AND enerji","x":[],"u":[]}', text, analyzer, constraints=constraints)
        self.assertEqual(plan.query, "güneş AND enerji AND NOT petrol")
        self.assertIn("kömür hariç", plan.conditions[0])

    def test_recovers_only_grounded_top_level_word_exclusion(self):
        analyzer = TextAnalyzer("tr")
        text = "Güneş veya enerji, metninde kömür geçmeyen belgeler."
        content = '{"q":"(güneş OR enerji) AND NOT kömür","x":[],"u":[]}'
        plan = recover_explicit_exclusion(content, text, analyzer)
        self.assertEqual(plan.query, "(güneş OR enerji) AND NOT kömür")
        for question, response in (
            ("Kömür hariç güneş veya enerji", content),
            (text, '{"q":"güneş OR (enerji AND NOT kömür)","x":[],"u":[]}'),
        ):
            with self.assertRaises(QuerySyntaxError):
                recover_explicit_exclusion(response, question, analyzer)

    def test_python_assist_uses_one_response_for_both_modes(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.extend([Document("", text) for text in ("güneş enerji", "güneş enerji kömür", "rüzgâr")])
        case = {"id": "1", "text": "Kömür hariç güneş ve enerji üzerine kaynaklar arıyorum.",
                "family": "konu-dışlama", "expected": "güneş AND enerji", "condition": "kömür hariç"}
        content = '{"q":"güneş AND enerji","x":["kömür"],"u":[]}'
        metadata = {"label": "sft", "prompt": "boolean", "max_tokens": 80, "compare_python_assist": "test"}
        with TemporaryDirectory() as folder:
            output = Path(folder) / "paired.jsonl"
            with patch("arama21.intent_long_benchmark.request_plan", return_value=(content, {}, "stop")) as request:
                metrics = run(index, [case], output, metadata, 8080, timeout=5)
            request.assert_called_once()
            self.assertEqual(request.call_args.args, (case["text"],))
            row = json.loads(output.read_text(encoding="utf-8").splitlines()[1])
        self.assertEqual(row["raw_output"], content)
        self.assertIn("error", row)
        self.assertEqual(row["python_assisted"]["query"], "güneş AND enerji")
        self.assertEqual(row["python_assisted"]["candidate_count"], 2)
        result = metrics["python_comparison"]
        self.assertEqual((result["assisted_only"], result["direct_only"]), (1, 0))
        self.assertEqual((result["model_calls"], result["additional_model_calls_for_assistance"]), (1, 0))

    def test_python_assist_preserves_a_valid_model_plan(self):
        analyzer = TextAnalyzer("tr")
        text = "Güneş veya rüzgâr enerjisi, metninde kömür geçmeyen makaleler."
        content = '{"q":"enerji AND (güneş OR rüzgâr)","x":["kömür"],"u":[]}'
        self.assertEqual(compile_model_response(content, text, analyzer, python_assist=True),
                         compile_model_response(content, text, analyzer))

    def test_python_assist_keeps_model_boolean_groups(self):
        analyzer = TextAnalyzer("tr")
        text = "Ya güneş ve panel ya da rüzgâr ve türbin, metninde kömür geçmeyen belgeler."
        content = '{"q":"((güneş AND panel) OR (rüzgâr AND türbin)) AND NOT kömür","x":[],"u":[]}'
        plan, repair = compile_model_response(content, text, analyzer, python_assist=True)
        self.assertEqual(repair, "sözcük-dışlaması")
        expected = "((güneş AND panel) OR (rüzgâr AND türbin)) AND NOT kömür"
        self.assertEqual(parse_query(plan.query, analyzer), parse_query(expected, analyzer))

    def test_python_assist_refuses_guessed_or_branch_local_scope(self):
        analyzer = TextAnalyzer("tr")
        for text, content, finish in (
            ("Kömür hariç güneş enerjisi", '{"q":"güneş AND enerji","x":["petrol"],"u":[]}', "stop"),
            ("Kömür hariç güneş enerjisi", '{"q":"güneş AND enerji AND kömür","x":["kömür"],"u":[]}', "stop"),
            ("Güneş enerjisi, başlığında kömür olmayan", '{"q":"güneş AND enerji","x":["kömür"],"u":[]}', "stop"),
            ("Güneş veya metninde kömür geçmeyen rüzgâr", '{"q":"güneş OR rüzgâr","x":["kömür"],"u":[]}', "stop"),
            ("Kömür hariç güneş enerjisi", '{"q":"güneş AND enerji","x":["kömür"],"u":[]}', "length"),
        ):
            with self.subTest(text=text, content=content, finish=finish), self.assertRaises(QuerySyntaxError):
                compile_model_response(content, text, analyzer, finish=finish, python_assist=True)

    def test_console_exposes_both_sft_modes_without_a_rules_fallback(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.add(Document("Güneş ve enerji", "Kömürle karşılaştırma"))
        text = "Kömür hariç güneş enerjisi üzerine makaleler."
        row = ('{"q":"güneş AND enerji","x":["kömür"],"u":[]}', {}, "stop")
        for assisted in (False, True):
            stdout = StringIO()
            with patch("builtins.input", side_effect=[text, ":çıkış"]), redirect_stdout(stdout), \
                 patch("arama21.wiki_console.request_plan", return_value=row) as request:
                run_console(index, model_port=8080, model_first=True, turkish_sft=True, python_assist=assisted)
            request.assert_called_once()
            output = stdout.getvalue()
            if assisted:
                self.assertIn("Bulunan belge sayısı = 1 / 1", output)
                self.assertIn("Uygulanmayan koşul · kömür hariç", output)
            else:
                self.assertIn("Model planı çalıştırılamadı", output)
                self.assertNotIn("Bulunan belge sayısı", output)

    def test_standard_console_rejects_ungrounded_plans_and_keeps_subject_notice(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.add(Document("Güneş ve enerji", "Kömürle karşılaştırma"))
        stdout = StringIO()
        questions = ["Güneş enerjisi hakkında makale ara.", ":model Kömür hariç güneş enerjisi", ":çıkış"]
        copied = ('{"q":"güneş OR ejderha","x":[],"u":[]}', {}, "stop")
        responses = [copied, copied,
                     ('{"q":"güneş AND enerjisi","x":["kömür"],"u":[]}', {}, "stop")]
        with patch("builtins.input", side_effect=questions), redirect_stdout(stdout), \
             patch("arama21.wiki_console.request_plan", side_effect=responses), \
             patch.object(index, "search", wraps=index.search) as search:
            run_console(index, model_port=8080, model_first=True)
        search.assert_called_once_with("güneş AND enerjisi")
        output = stdout.getvalue()
        self.assertIn("dayanağı olmayan terimler: ejderha", output)
        self.assertIn("Kısmi sonuçlar", output)
        self.assertIn("Uygulanmayan koşul · kömür hariç", output)

    def test_standard_console_retries_copied_example_with_same_input(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.extend([Document("Küresel ısınma", "Türkiye"), Document("Küresel soğuma", "")])
        text = "türkiye harici küresel ısınma"
        responses = [('{"q":"tarih AND (müzik OR dans)","x":[],"u":[]}', {}, "stop"),
                     ('{"q":"küresel ısınma","x":["Türkiye"],"u":[]}', {}, "stop")]
        stdout = StringIO()
        with patch("builtins.input", side_effect=[text, ":çıkış"]), redirect_stdout(stdout), \
             patch("arama21.wiki_console.request_plan", side_effect=responses) as request, \
             patch.object(index, "search", wraps=index.search) as search:
            run_console(index, model_port=8080, model_first=True)
        self.assertEqual([call.args for call in request.call_args_list], [(text,), (text,)])
        self.assertEqual(request.call_args.kwargs["prompt"], RETRY_BOOLEAN_PROMPT)
        search.assert_called_once_with("küresel AND ısınma")
        self.assertIn("Uygulanmayan koşul · türkiye harici", stdout.getvalue())
        self.assertIn("Bulunan belge sayısı = 1 / 2", stdout.getvalue())

    def test_grounded_model_repairs_only_an_exact_two_word_search_core(self):
        analyzer = TextAnalyzer("tr")
        text = "türkiye hariç dünyada küresel ısınma"
        content = '{"q":"küresel ısınma","x":[],"u":["türkiye hariç dünyada küresel ısınma"]}'
        plan, _ = compile_grounded_model_response(content, text, analyzer)
        self.assertEqual(plan.query, "küresel AND ısınma")
        self.assertEqual(plan.conditions, ("Uygulanmayan koşul · türkiye hariç",))
        with self.assertRaises(QuerySyntaxError):
            compile_grounded_model_response('{"q":"küresel ısınma","x":[],"u":[]}',
                                            "Küresel ısınma ve kentler", analyzer)
        with self.assertRaises(QuerySyntaxError):
            compile_grounded_model_response('{"q":"dünyada AND küresel AND ısınma","x":[],"u":[]}',
                                            text, analyzer)
        plan, _ = compile_grounded_model_response('{"q":"harici AND disk","x":[],"u":[]}',
                                                  "SSD harici disk", analyzer)
        self.assertEqual(plan.query, "harici AND disk")
        self.assertFalse(plan.conditions)
        quoted = json.dumps({"q": '("küresel ısınma")', "x": [], "u": ["türkiye hariç"]})
        self.assertEqual(compile_grounded_model_response(quoted, text, analyzer)[0].query, "küresel AND ısınma")

    def test_short_query_fallback_keeps_geographic_and_word_exclusions_distinct(self):
        analyzer = TextAnalyzer("tr")
        plan = compile_short_explicit_query("Türkiye harici dünyada küresel ısınma", analyzer)
        self.assertEqual(plan.query, "küresel AND ısınma")
        self.assertEqual(plan.conditions, ("Uygulanmayan koşul · türkiye harici",))
        plan = compile_short_explicit_query("Küresel ısınma. Metninde kömür geçmesin.", analyzer)
        self.assertEqual(plan.query, "küresel AND ısınma AND NOT kömür")
        self.assertIsNone(compile_short_explicit_query("Türkiye hariç küresel ısınma veya kuraklık", analyzer))
        self.assertIsNone(compile_short_explicit_query("Türkiye'nin harici disk piyasası", analyzer))

    def test_standard_console_only_uses_grounded_short_fallback_after_two_invalid_plans(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.add(Document("Küresel ısınma", "Türkiye"))
        copied = ('{"q":"tarih AND (müzik OR dans)","x":[],"u":[]}', {}, "stop")
        stdout = StringIO()
        with patch("builtins.input", side_effect=["türkiye hariç dünyada küresel ısınma", ":çıkış"]), \
             redirect_stdout(stdout), patch("arama21.wiki_console.request_plan", return_value=copied) as request, \
             patch.object(index, "search", wraps=index.search) as search:
            run_console(index, model_port=8080, model_first=True)
        self.assertEqual(request.call_count, 2)
        search.assert_called_once_with("küresel AND ısınma")
        self.assertIn("Cümlenin açık terimleriyle oluşturulan Boole", stdout.getvalue())
        self.assertIn("Kısmi sonuçlar", stdout.getvalue())

    def test_grounding_detects_missing_required_terms_and_wrong_scope(self):
        analyzer = TextAnalyzer("tr")
        for text, query, missing in (
            ("Hem güneş hem rüzgâr enerjisini işleyen makaleler.", "güneş AND rüzgâr", "enerji"),
            ("Enerji sözcüğünün de geçtiği, güneş veya rüzgâr makaleleri.", "güneş OR rüzgâr AND enerji", "enerji"),
            ("Her makalede sadece İstanbul değil, İzmir de yer alsın.", "İstanbul OR İzmir", "izmir"),
        ):
            with self.subTest(text=text), self.assertRaisesRegex(QuerySyntaxError, missing):
                verify_grounded_model_plan(IntentPlan(query), text, analyzer)
        verify_grounded_model_plan(IntentPlan("güneş AND rüzgâr AND enerji"),
                                   "Hem güneş hem rüzgâr enerjisini işleyen makaleler.", analyzer)
        verify_grounded_model_plan(IntentPlan("güneş OR (rüzgâr AND enerji)"),
                                   "Güneş makaleleri veya enerji sözcüğünün geçtiği rüzgâr makaleleri.", analyzer)

    def test_grounding_rejects_positive_topic_marked_as_exclusion(self):
        analyzer = TextAnalyzer("tr")
        text = "Sadece İstanbul değil, İzmir de yer alsın. Ulaşımın tarihini inceliyorum."
        content = '{"q":"İstanbul OR İzmir","x":[],"u":["Ulaşımın tarihini inceliyorum"]}'
        plan, _ = compile_model_response(content, text, analyzer)
        with self.assertRaisesRegex(QuerySyntaxError, "olumlu bir isteği"):
            verify_grounded_model_plan(plan, text, analyzer)

    def test_grounding_rejects_introduction_terms_outside_marked_criteria(self):
        analyzer = TextAnalyzer("tr")
        text = "Ödevdeki kaynakları inceleyeceğim. Şu koşulu aramada kullan, kuantum ve fizik içeren makaleler."
        with self.assertRaisesRegex(QuerySyntaxError, "makale, ödev"):
            verify_grounded_model_plan(IntentPlan("ödev AND kuantum AND fizik AND makale"), text, analyzer)
        verify_grounded_model_plan(IntentPlan("ödev AND eğitim"),
                                   "Şu koşulu aramada kullan, ödev ve eğitim üzerine belgeler.", analyzer)
        with self.assertRaisesRegex(QuerySyntaxError, "kaynak"):
            verify_grounded_model_plan(IntentPlan("Roma AND imparatorluk AND kaynak"),
                                       "Roma ve imparatorluk üzerine kaynaklar arıyorum.", analyzer)
        verify_grounded_model_plan(IntentPlan("makale AND türleri"), "Makale türleri hakkında makale ara.", analyzer)

    def test_grounding_refuses_to_make_both_explicit_alternatives_mandatory(self):
        analyzer = TextAnalyzer("tr")
        text = "Arı veya karınca sözcüğünü içeren ve metninde uçak geçmeyen belgeler."
        with self.assertRaisesRegex(QuerySyntaxError, "iki zorunlu terime"):
            verify_grounded_model_plan(IntentPlan("arı AND karınca AND NOT uçak"), text, analyzer)
        verify_grounded_model_plan(IntentPlan("(arı OR karınca) AND NOT uçak"), text, analyzer)

    def test_explicit_text_exclusion_accepts_gecmesin(self):
        text = "Güneş enerjisi. Metninde kömür geçmesin."
        content = '{"q":"güneş AND enerjisi","x":["kömür"],"u":[]}'
        plan, _ = compile_model_response(content, text, TextAnalyzer("tr"))
        self.assertEqual(plan.query, "güneş AND enerjisi AND NOT kömür")

    def test_comparison_requires_same_cases_and_reports_paired_counts(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            cases = root / "cases.json"
            cases.write_text('[{"id":"a"},{"id":"b"}]', encoding="utf-8")
            fingerprint = sha256(cases.read_bytes()).hexdigest()
            left, right = root / "left.jsonl", root / "right.jsonl"

            def write_run(path, label, case_ids):
                header = {"label": label, "cases_sha256": fingerprint, "index": {"name": "fixture"}}
                rows = [{"id": key, "family": "test", "exact": key == label, "plan_ms": 1} for key in case_ids]
                path.write_text("\n".join(map(json.dumps, [header, *rows])) + "\n", encoding="utf-8")

            write_run(left, "a", ("a", "b"))
            write_run(right, "b", ("b", "a"))
            report = compare(cases, [left, right])
            self.assertEqual(report["paired"], [{"left": "a", "right": "b", "both": 0,
                                                 "left_only": 1, "right_only": 1, "neither": 0}])
            write_run(right, "b", ("a", "a"))
            with self.assertRaises(ValueError):
                compare(cases, [left, right])
