from io import BytesIO
import json
import unittest
from unittest.mock import patch

from arama21.index import Document, InvertedIndex
from arama21.intent import compile_plan, compile_rules
from arama21.intent_model import PLAN_SCHEMA, model_plan
from arama21.query import QuerySyntaxError
from arama21.text import TextAnalyzer


class TurkishIntentTests(unittest.TestCase):
    def setUp(self):
        self.index = InvertedIndex(TextAnalyzer("tr"))
        self.index.extend([
            Document("Balık", "Türkiye balık memeli karşılaştırma"),
            Document("Amfibi", "Türkiye amfibi"),
            Document("Rüzgâr", "enerji türbin"),
            Document("Güneş", "enerji panel"),
            Document("Güneş", "güneş"),
        ])

    def run_text(self, text):
        plan = compile_rules(text, self.index.analyzer)
        return plan, self.index.search(plan.query)

    def test_alternative_branches(self):
        _, ids = self.run_text("rüzgâr ve türbin veya güneş ve panel")
        self.assertEqual(ids, [3, 4])

    def test_only_not_means_both(self):
        plan, _ = self.run_text("Sadece rüzgâr değil, güneş de")
        self.assertEqual(plan.query, "rüzgâr AND güneş")

    def test_literal_exclusion(self):
        plan, ids = self.run_text('Türkiye ve balık veya Türkiye ve amfibi, metninde "memeli" sözcüğü geçmeyen')
        self.assertIn("AND NOT memeli", plan.query)
        self.assertEqual(ids, [2])
        self.assertIn("başlık ve metin", plan.notes[0])

    def test_uses_requested_topic_instead_of_document_word(self):
        plan, _ = self.run_text("Metninde biyoloji sözcüğü geçmeyen fizik makaleleri")
        self.assertEqual(plan.query, "fizik AND NOT biyoloji")

    def test_subject_negation_keeps_documents_mentioning_excluded_word(self):
        plan, ids = self.run_text("Türkiyedeki memeli olmayan su canlıları")
        self.assertEqual(ids, [1, 2])
        self.assertIn("Koşul uygulanmadı", plan.conditions[0])
        self.assertNotIn("NOT", plan.query)

    def test_haric_subject_exclusion_is_visible(self):
        plan, _ = self.run_text("Kömür hariç enerji")
        self.assertEqual(plan.query, "enerji")
        self.assertTrue(plan.conditions)

    def test_undecidable_polarity_is_rejected(self):
        with self.assertRaises(QuerySyntaxError):
            self.run_text("Değil")

    def test_country_name_stays_inside_its_branch(self):
        plan, _ = self.run_text("Türkiye veya Almanya")
        self.assertEqual(plan.query, "(Türkiye OR almanya)")

    def test_model_plan_compiles_alternatives_and_explicit_exclusion(self):
        payload = {
            "branches": [{"required_groups": [["Türkiye"], ["balık", "amfibi"]]}],
            "text_exclusions": ["memeli"], "unapplied_conditions": [],
        }
        plan = compile_plan(payload, "Türkiye su canlıları, metninde memeli geçmeyen", self.index.analyzer)
        self.assertEqual(self.index.search(plan.query), [2])

    def test_model_cannot_turn_taxonomy_into_word_filter_or_hide_constraint(self):
        payload = {
            "branches": [{"required_groups": [["Türkiye"], ["balık", "amfibi"]]}],
            "text_exclusions": ["memeli"], "unapplied_conditions": [],
        }
        question = "Türkiye'deki memeli olmayan su canlıları"
        for exclusions in (["memeli"], []):
            payload["text_exclusions"] = exclusions
            with self.assertRaises(QuerySyntaxError):
                compile_plan(payload, question, self.index.analyzer)
        payload["unapplied_conditions"] = ["memeli olmayan"]
        plan = compile_plan(payload, question, self.index.analyzer)
        self.assertEqual(self.index.search(plan.query), [1, 2])

    def test_model_cannot_insert_raw_expression_in_a_term(self):
        payload = {"branches": [{"required_groups": [["güneş OR rüzgâr"]]}],
                   "text_exclusions": [], "unapplied_conditions": []}
        with self.assertRaises(QuerySyntaxError):
            compile_plan(payload, "güneş ve rüzgâr", self.index.analyzer)

    def test_model_branches_preserve_grouping(self):
        payload = {
            "branches": [{"required_groups": [["rüzgâr"], ["türbin"]]},
                         {"required_groups": [["güneş"], ["panel"]]}],
            "text_exclusions": [], "unapplied_conditions": [],
        }
        plan = compile_plan(payload, "rüzgâr ve türbin veya güneş ve panel", self.index.analyzer)
        self.assertEqual(self.index.search(plan.query), [3, 4])

    def test_model_adapter_uses_local_schema_and_validates_response(self):
        generated = {"branches": [{"required_groups": [["enerji"]]}],
                     "text_exclusions": [], "unapplied_conditions": []}
        response = {"choices": [{"message": {"content": json.dumps(generated)}}]}
        with patch("arama21.intent_model.urlopen", return_value=BytesIO(json.dumps(response).encode())) as send:
            self.assertEqual(model_plan("enerji", self.index.analyzer, port=8080).query, "enerji")
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:8080/v1/chat/completions")
        payload = json.loads(request.data)
        self.assertEqual(payload["response_format"]["json_schema"]["schema"], PLAN_SCHEMA)
        self.assertEqual(payload["messages"][-1]["content"], "enerji")
