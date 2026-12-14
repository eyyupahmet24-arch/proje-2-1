from hashlib import sha256
from math import isqrt
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from arama21 import DiskIndex, Document, IndexFormatError, InvertedIndex, QueryStats, QuerySyntaxError, TextAnalyzer, write_index
from arama21.codec import encode_doc_ids
from arama21.desktop_search import search as desktop_search
from arama21.skips import HEADER, MIN_DF, POINT, SKIP_FILE, TERM, encode_points, filter_with_skips
from arama21.storage import TermRecord


def compressed(docs):
    payload = encode_doc_ids(docs, "vb")
    entry = TermRecord(len(docs), 0, len(payload), 0, 0)
    return payload, encode_points(entry, payload, docs[-1])


class SkipCursorTests(unittest.TestCase):
    def test_checkpoint_layout_at_multi_byte_gaps(self):
        docs = [(position + 1) * 4000 for position in range(16)]
        payload, points = compressed(docs)
        self.assertEqual(len(payload), 32)
        self.assertEqual(list(POINT.iter_unpack(points)), [(16000, 8), (32000, 16), (48000, 24), (64000, 32)])

    def test_checkpoint_neighbors_and_end(self):
        docs = list(range(20, 520, 10))
        payload, points = compressed(docs)
        anchor = docs[isqrt(len(docs)) - 1]
        for target in (anchor - 1, anchor, anchor + 1, 1, docs[0], docs[-1], docs[-1] + 1):
            with self.subTest(target=target):
                for exclude in (False, True):
                    self.assertEqual(
                        filter_with_skips([target], payload, points, len(docs), 600, exclude=exclude, stats=None),
                        [target] if (target in docs) != exclude else [],
                    )

    def test_empty_fully_overlapping_and_disjoint(self):
        docs = list(range(2, 102, 2))
        payload, points = compressed(docs)
        for left in ([], docs, list(range(1, 102, 2)), [102, 103]):
            with self.subTest(left=left):
                for exclude in (False, True):
                    found = filter_with_skips(left, payload, points, len(docs), 200, exclude=exclude, stats=None)
                    self.assertEqual(found, [doc_id for doc_id in left if (doc_id in docs) != exclude])

    def test_seeded_1000_list_pairs_with_sparse_and_dense_gaps(self):
        rng = Random(212103)
        for trial in range(1000):
            span = rng.choice((400, 10000, 100000))
            left = set(rng.sample(range(1, span), rng.randrange(0, 200)))
            right = set(rng.sample(range(1, span), rng.randrange(MIN_DF, 350)))
            payload, points = compressed(sorted(right))
            with self.subTest(trial=trial, left=len(left), right=len(right)):
                for exclude, expected in ((False, left & right), (True, left - right)):
                    self.assertEqual(
                        filter_with_skips(sorted(left), payload, points, len(right), span, exclude=exclude, stats=None),
                        sorted(expected),
                    )


class SkipDiskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.memory = InvertedIndex(TextAnalyzer("tr"))
        for doc_id in range(1, 1201):
            words = ["enerji"] if doc_id <= 1100 else []
            if doc_id % 113 == 0:
                words.extend(("güneş", "panel"))
            if doc_id % 7 == 0:
                words.append("rüzgâr")
            if doc_id % 11 == 0:
                words.append("deprem")
            if doc_id % 19 == 0:
                words.append("İSTANBUL")
            cls.memory.add(Document("", " ".join(words)))
        cls.vb_path, cls.flat_path = cls.root / "vb", cls.root / "u32"
        write_index(cls.memory, cls.vb_path, codec="vb")
        write_index(cls.memory, cls.flat_path, codec="u32")
        with DiskIndex(cls.vb_path) as index:
            index.build_skips()

    def test_does_less_decoding_for_unbalanced_and(self):
        baseline, optimized = QueryStats(), QueryStats()
        query = "güneş AND enerji"
        with DiskIndex(self.vb_path) as plain, DiskIndex(self.vb_path, skips=True) as skips:
            self.assertEqual(skips.search(query, stats=optimized), plain.search(query, stats=baseline))
        self.assertEqual(baseline.decoded_ids, 1110)
        self.assertGreater(optimized.jumps, 0)
        self.assertGreater(optimized.skipped_ids, 0)
        self.assertLess(optimized.decoded_ids, baseline.decoded_ids // 4)

    def test_uses_skips_to_exclude_exact_matches(self):
        stats = QueryStats()
        with DiskIndex(self.vb_path, skips=True) as index:
            self.assertEqual(index.search("güneş AND NOT enerji", stats=stats), [1130])
        self.assertGreater(stats.jumps, 0)

    def test_observation_captures_real_skip_and_preserves_candidate_ids(self):
        query = "güneş AND NOT enerji"
        with DiskIndex(self.vb_path, skips=True) as index:
            observed = desktop_search(index, query, "auto", 20)
            baseline = index.search(query)
        trace = observed.stats.trace
        self.assertEqual(list(trace.candidate_ids), baseline)
        operation = trace.parts[0].operations[-1]
        self.assertEqual(operation.name, "AND NOT")
        self.assertTrue(operation.optimized)
        self.assertEqual(operation.result.ids, (1130,))
        self.assertEqual(operation.right.count, 1100)
        self.assertGreater(len(operation.jumps), 0)
        self.assertEqual(trace.parts[0].jumps, observed.stats.jumps)
        for target, previous, anchor, offset, skipped in operation.jumps:
            self.assertLess(previous, anchor)
            self.assertLessEqual(anchor, target)
            self.assertGreater(offset, 0)
            self.assertGreater(skipped, 0)

    def test_or_returns_all_results_and_does_not_skip(self):
        stats = QueryStats()
        with DiskIndex(self.vb_path, skips=True) as index:
            self.assertEqual(index.search("güneş OR enerji", stats=stats), list(range(1, 1101)) + [1130])
        self.assertEqual((stats.decoded_ids, stats.jumps), (1110, 0))

    def test_missing_positive_term_avoids_postings(self):
        stats = QueryStats()
        with DiskIndex(self.vb_path, skips=True) as index:
            self.assertEqual(index.search("enerji AND yokxyz AND (güneş OR NOT deprem)", stats=stats), [])
        self.assertEqual(stats.decoded_ids, 0)

    def test_1000_nested_queries_across_three_disk_modes_and_set_reference(self):
        rng = Random(373)
        words = ("enerji", "güneş", "panel", "rüzgâr", "deprem", "İSTANBUL", "yokxyz")
        samples = {
            word: {i for i in range(1, 1201) if self.memory.analyzer.analyze(word)[0] in
                   self.memory.analyzer.analyze(self.memory.document(i).text)}
            for word in words
        }
        universe = set(range(1, self.memory.doc_count + 1))

        def tree(depth):
            if not depth or rng.random() < 0.28:
                word = rng.choice(words)
                return word, samples[word]
            query, values = tree(depth - 1)
            operation = rng.choice(("AND", "OR", "NOT"))
            if operation == "NOT":
                return f"NOT ({query})", universe - values
            other, comparison = tree(depth - 1)
            result = values & comparison if operation == "AND" else values | comparison
            return f"({query} {operation} {other})", result

        with DiskIndex(self.flat_path) as flat, DiskIndex(self.vb_path) as base, DiskIndex(self.vb_path, skips=True) as skip:
            for trial in range(1000):
                query, expected = tree(5)
                with self.subTest(trial=trial, query=query):
                    self.assertEqual(skip.search(query), sorted(expected))
                    self.assertEqual(base.search(query), sorted(expected))
                    self.assertEqual(flat.search(query), sorted(expected))

    def test_extra_malformed_queries(self):
        queries = ('"güneş enerjisi"', "güneş && enerji", "enerji NOT güneş", "NOT ()", "((güneş)", "NOT " * 1300 + "enerji")
        with DiskIndex(self.vb_path, skips=True) as index:
            for query in queries:
                with self.subTest(query=query[:100]), self.assertRaises(QuerySyntaxError):
                    index.search(query)

    def test_cannot_activate_without_a_complete_sidecar_or_on_u32(self):
        with self.assertRaises(IndexFormatError), DiskIndex(self.flat_path, skips=True):
            pass
        with TemporaryDirectory() as folder:
            path = Path(folder) / "vb"
            write_index(InvertedIndex(TextAnalyzer("tr")), path)
            with self.assertRaises(IndexFormatError), DiskIndex(path, skips=True):
                pass
            with DiskIndex(path) as index:
                self.assertEqual(index.build_skips(), HEADER.size)
            with DiskIndex(path, skips=True) as index:
                index.verify()
                self.assertEqual(index.search("NOT güneş"), [])
                self.assertEqual(index.statistics()["files_bytes"][SKIP_FILE], HEADER.size)

    def test_invalid_sidecar_digest_and_inconsistent_point_detection(self):
        file = self.vb_path / SKIP_FILE
        original = file.read_bytes()
        self.addCleanup(file.write_bytes, original)
        corrupted = bytearray(original)
        corrupted[-1] ^= 1
        file.write_bytes(corrupted)
        with self.assertRaises(IndexFormatError), DiskIndex(self.vb_path, skips=True):
            pass
        corrupted = bytearray(original)
        offset = HEADER.size + TERM.size
        doc_id, byte = POINT.unpack_from(corrupted, offset)
        POINT.pack_into(corrupted, offset, doc_id + 1, byte)
        magic, source, _ = HEADER.unpack_from(corrupted)
        HEADER.pack_into(corrupted, 0, magic, source, sha256(corrupted[HEADER.size:]).digest())
        file.write_bytes(corrupted)
        with DiskIndex(self.vb_path, skips=True) as index, self.assertRaisesRegex(IndexFormatError, "Atlama noktaları"):
            index.verify()

    def test_sidecar_bound_to_source_and_reproducible(self):
        file = self.vb_path / SKIP_FILE
        original = file.read_bytes()
        with DiskIndex(self.vb_path) as index:
            self.assertEqual(index.build_skips(), len(original))
        self.assertEqual(file.read_bytes(), original)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "changed"
            tiny = InvertedIndex(TextAnalyzer("tr"))
            tiny.add(Document("", "güneş"))
            write_index(tiny, path)
            (path / SKIP_FILE).write_bytes(original)
            with self.assertRaises(IndexFormatError), DiskIndex(path, skips=True):
                pass
