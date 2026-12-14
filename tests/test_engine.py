from pathlib import Path
from random import Random
import unittest

from arama21 import Document, InvertedIndex, QuerySyntaxError, TextAnalyzer
from arama21.__main__ import read_documents
from arama21.postings import difference, intersect, union
from arama21.text import TURKISH_PROVINCES


ROOT = Path(__file__).resolve().parents[1]


class AnalyzerTests(unittest.TestCase):
    def test_turkish_case_apostrophes_and_stopwords(self):
        analyzer = TextAnalyzer("tr", stemming=False)
        self.assertEqual(analyzer.analyze("IŞIK, I\u0307ZMİR ve Ankara’da!"), ["ışık", "izmir", "ankara'da"])

    def test_turkish_snowball(self):
        analyzer = TextAnalyzer("tr")
        self.assertEqual(analyzer.analyze("evde evler evlerden"), ["ev", "ev", "ev"])

    def test_turkish_provinces_keep_their_names_with_and_without_suffixes(self):
        analyzer = TextAnalyzer("tr")
        self.assertEqual(len(TURKISH_PROVINCES), 81)
        for name in TURKISH_PROVINCES:
            with self.subTest(name=name):
                self.assertEqual(analyzer.analyze(f"{name} {name}’dan"), [name, name])
        self.assertEqual(analyzer.analyze("Erzincan’da İZMİR IĞDIR arabalar"),
                         ["erzincan", "izmir", "ığdır", "araba"])
        self.assertEqual(TextAnalyzer("tr", protect_provinces=False).analyze("Erzincan’da"), ["erzinca"])

    def test_turkish_snowball_discards_empty_stems(self):
        self.assertEqual(TextAnalyzer("tr").analyze("siniz evlerde"), ["ev"])

    def test_english_snowball_and_stopwords(self):
        self.assertEqual(TextAnalyzer("en").analyze("The runners were RUNNING and runs"), ["runner", "were", "run", "run"])

    def test_unknown_language(self):
        with self.assertRaises(ValueError):
            TextAnalyzer("xx")


class PostingsTests(unittest.TestCase):
    def test_intersection_from_course_example(self):
        left = [2, 4, 8, 11, 17, 21, 31, 42]
        right = [4, 7, 11, 21, 35, 42]
        self.assertEqual(intersect(left, right), [4, 11, 21, 42])

    def test_sorted_set_operations_against_python_sets(self):
        random = Random(21)
        for _ in range(250):
            left = set(random.sample(range(1, 201), random.randrange(75)))
            right = set(random.sample(range(1, 201), random.randrange(75)))
            a, b = sorted(left), sorted(right)
            self.assertEqual(intersect(a, b), sorted(left & right))
            self.assertEqual(union(a, b), sorted(left | right))
            self.assertEqual(difference(a, b), sorted(left - right))


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.index = InvertedIndex(TextAnalyzer("tr"))
        self.index.extend(read_documents(ROOT / "examples" / "uc-belge.jsonl"))

    def test_expected_results(self):
        for query, result in (
            ("kedi", [1, 2]),
            ("kedi AND mama", [1]),
            ("kedi OR mama", [1, 2, 3]),
            ("kedi AND NOT mama", [2]),
            ("NOT kedi", [3]),
            ("(kedi OR köpek) AND mama", [1, 3]),
            ("kedi OR köpek AND mama", [1, 2, 3]),
            ("NOT (kedi OR mama)", []),
            ("NOT NOT kedi", [1, 2]),
            ("gezegen AND kedi", []),
            ("NOT gezegen", [1, 2, 3]),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.index.search(query), result)

    def test_invalid_queries(self):
        for query in ("", "kedi mama", "AND kedi", "(kedi OR mama", "kedi AND", "kedi)", "kedi $ mama", "ve"):
            with self.subTest(query=query), self.assertRaises(QuerySyntaxError):
                self.index.search(query)

    def test_empty_index_and_negation(self):
        empty = InvertedIndex(TextAnalyzer("en"))
        self.assertEqual(empty.search("NOT dog"), [])

    def test_updates_and_duplicate_terms(self):
        doc_id = self.index.add(Document("D4", "KEDİ kedi kedi"))
        self.assertEqual(doc_id, 4)
        self.assertEqual(self.index.postings("kedi"), (1, 2, 4))
        self.assertEqual(self.index.search("NOT mama"), [2, 4])
        self.assertEqual(self.index.document(4).title, "D4")
        with self.assertRaises(KeyError):
            self.index.document(0)

    def test_stemming_matches_queries_and_documents(self):
        index = InvertedIndex(TextAnalyzer("tr"))
        index.add(Document("", "evlerde"))
        self.assertEqual(index.search("EVLERDEN"), [1])

    def test_generated_boolean_queries_against_python_sets(self):
        random = Random(2121)
        words = ("apple", "dog", "fish", "sky", "train")
        index = InvertedIndex(TextAnalyzer("en", stemming=False))
        by_word = {word: set() for word in (*words, "unknown")}
        universe = set(range(1, 81))
        for doc_id in sorted(universe):
            document_words = random.sample(words, random.randrange(len(words) + 1))
            index.add(Document("", " ".join(document_words)))
            for word in document_words:
                by_word[word].add(doc_id)

        def expression(depth):
            operator = random.choice(("term", "AND", "OR", "NOT")) if depth else "term"
            if operator == "term":
                word = random.choice((*words, "unknown"))
                return word, by_word[word]
            left, left_set = expression(depth - 1)
            if operator == "NOT":
                return f"NOT ({left})", universe - left_set
            right, right_set = expression(depth - 1)
            expected = left_set & right_set if operator == "AND" else left_set | right_set
            return f"({left}) {operator} ({right})", expected

        for _ in range(200):
            query, expected = expression(4)
            with self.subTest(query=query):
                self.assertEqual(index.search(query), sorted(expected))


if __name__ == "__main__":
    unittest.main()
