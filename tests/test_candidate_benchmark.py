from pathlib import Path
import json
import unittest

from arama21 import Document, InvertedIndex, TextAnalyzer
from arama21.candidate_benchmark import contains_phrase, run
from arama21.query import parse_query
from arama21.wiki_benchmark import HARD_CASES, evaluate_reference, workload


ROOT = Path(__file__).resolve().parents[1]


class CandidateTests(unittest.TestCase):
    def test_phrase_requires_adjacent_words_in_correct_order(self):
        phrase = ["güneş", "enerjisi"]
        self.assertTrue(contains_phrase(["evde", "güneş", "enerjisi"], phrase))
        self.assertFalse(contains_phrase(["güneş", "ve", "enerjisi"], phrase))
        self.assertFalse(contains_phrase(["enerjisi", "güneş"], phrase))
        self.assertFalse(contains_phrase(["güneş"], phrase))

    def test_anchors_expansion_and_separate_title_body_fields(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.extend([
            Document("Güneş enerjisi", "paneller sıcaklıkla değişir"),
            Document("Güneş", "enerjisi panelde tutulur"),
            Document("Elektrik", "Kolektör güneş enerjisi toplar"),
            Document("Güneş araştırması", "enerji uzakta dönüşür"),
            Document("Güneş ve enerji", "Başka konu"),
        ])
        scenario = {
            "id": "fixture",
            "request": "Güneş enerjisi hakkında bilgi arıyorum",
            "baseline": "güneş AND enerji",
            "expanded": "güneş AND (enerji OR enerjisi)",
            "anchors": ["Güneş enerjisi", "Elektrik", "Dökümde yok"],
            "phrases": ["güneş enerjisi"],
        }
        result = run(index, [scenario])
        self.assertEqual(result["totals"]["available_anchors"], 2)
        row, = result["scenarios"]
        self.assertEqual(row["anchors_missing_from_snapshot"], ["Dökümde yok"])
        self.assertEqual(row["baseline"]["anchors_found"], [])
        self.assertEqual(row["expanded"]["anchors_found"], ["Güneş enerjisi", "Elektrik"])
        self.assertEqual(row["expanded"]["title_phrase_hits"], 1)
        self.assertEqual(row["expanded"]["title_or_body_phrase_hits"], 2)
        self.assertEqual(row["added_by_expanded"], 3)
        self.assertEqual(row["removed_by_expanded"], 0)

    def test_all_corpus_fixtures_have_unique_ids_and_parse(self):
        analyzer = TextAnalyzer("tr")
        scenarios = json.loads((ROOT / "examples/turkce-sorgu-senaryolari.json").read_text(encoding="utf-8"))
        self.assertEqual(len(scenarios), len({row["id"] for row in scenarios}))
        queries = [query for _, query, _ in workload()] + [query for _, query, _ in HARD_CASES]
        self.assertEqual(len(queries), len(set(queries)))
        for row in scenarios:
            with self.subTest(scenario=row["id"]):
                self.assertTrue(row["anchors"] and row["phrases"])
                parse_query(row["baseline"], analyzer)
                parse_query(row["expanded"], analyzer)
        for _, query, _ in HARD_CASES:
            with self.subTest(query=query):
                parse_query(query, analyzer)

    def test_independent_reference_handles_nested_negation(self):
        sets = {"a": {1, 2}, "b": {2, 3}, "c": {3, 4}}
        self.assertEqual(evaluate_reference("a b OR c NOT AND".split(), sets, {1, 2, 3, 4, 5}), {1, 2})
