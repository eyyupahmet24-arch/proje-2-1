from contextlib import redirect_stdout
from io import StringIO
import json
from math import log
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from arama21 import DiskIndex, Document, InvertedIndex, QuerySyntaxError, TextAnalyzer, rank, write_index
from arama21.cranfield_benchmark import _metrics, _records
from arama21.wiki import COLLECTION_FILE, SegmentedIndex, main as wiki_main


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.analyzer = TextAnalyzer("en", stemming=False)
        self.documents = [
            Document("", "alpha alpha beta", 10, 100),
            Document("", "alpha gamma gamma gamma"),
            Document("", "beta"),
            Document("", ""),
        ]
        self.index = InvertedIndex(self.analyzer)
        self.index.extend(self.documents)

    def test_known_tf_df_and_length_scores(self):
        result = rank(self.index, "alpha OR beta", explain=True)
        self.assertEqual(result.count, 3)
        self.assertEqual(result.avgdl, 2.0)
        self.assertEqual([hit.doc_id for hit in result.hits], [1, 3, 2])
        scores = [
            log(2) * (4.4 / 3.65 + 2.2 / 2.65),
            log(2) * 2.2 / 1.75,
            log(2) * 2.2 / 3.1,
        ]
        for hit, score in zip(result.hits, scores, strict=True):
            self.assertAlmostEqual(hit.score, score)
            self.assertAlmostEqual(sum(term.score for term in hit.explanation.terms), score)
        first = result.hits[0].explanation
        self.assertEqual(first.document_length, 3)
        self.assertAlmostEqual(first.length_norm, 1.375)
        self.assertEqual([(term.term, term.tf, term.df) for term in first.terms], [("alpha", 2, 2), ("beta", 1, 2)])
        self.assertAlmostEqual(first.terms[0].idf, log(2))

    def test_negation_filters_and_double_negation_contributes(self):
        negative = rank(self.index, "alpha AND NOT beta", explain=True)
        self.assertEqual(negative.count, 1)
        self.assertEqual(negative.hits[0], rank(self.index, "alpha", limit=2, explain=True).hits[1])
        self.assertEqual(rank(self.index, "NOT NOT alpha").hits, rank(self.index, "alpha").hits)
        nested = rank(self.index, "NOT (alpha AND NOT beta)", explain=True)
        self.assertEqual([hit.doc_id for hit in nested.hits], [3, 1, 4])
        self.assertEqual([term.term for term in nested.hits[0].explanation.terms], ["beta"])
        self.assertEqual(nested.hits[-1].score, 0)

        only_not = rank(self.index, "NOT (alpha OR gamma)", limit=1, explain=True)
        self.assertEqual((only_not.count, only_not.ranking, only_not.ranking_ms), (2, "boolean", 0.0))
        self.assertEqual((only_not.hits[0].doc_id, only_not.hits[0].score, only_not.hits[0].explanation), (3, None, None))

    def test_union_normalizes_and_deduplicates(self):
        text = rank(self.index, "ALPHA, alpha and beta!", mode="text")
        self.assertEqual(text.hits, rank(self.index, "alpha OR beta").hits)
        self.assertEqual(text.count, 3)
        self.assertEqual(rank(self.index, "alpha AND beta").count, 1)
        self.assertEqual(rank(self.index, "the", mode="text").count, 0)
        self.assertEqual(rank(self.index, "missing").hits, ())
        self.assertEqual(rank(self.index, "alpha", limit=0).count, 2)
        self.assertEqual(rank(self.index, "alpha", limit=0).hits, ())
        with self.assertRaises(ValueError):
            rank(self.index, "alpha", limit=-1)
        with self.assertRaises(QuerySyntaxError):
            rank(self.index, "alpha AND")

    def test_empty_and_updated_index(self):
        index = InvertedIndex(self.analyzer)
        self.assertEqual(rank(index, "alpha").hits, ())
        self.assertEqual(rank(index, "NOT alpha").count, 0)
        index.add(Document("", "alpha"))
        original = rank(index, "alpha", explain=True)
        index.add(Document("", "alpha"))
        updated = rank(index, "alpha", explain=True)
        self.assertEqual([hit.doc_id for hit in updated.hits], [1, 2])
        self.assertNotEqual(original.hits[0].score, updated.hits[0].score)

    def test_disk_codecs_shards_ties_and_cli_source(self):
        extra = Document("", "beta")
        self.index.add(extra)
        batches = (self.documents[:3], [self.documents[3], extra])
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            shards = [{"name": f"part-{i:05}", "document_count": len(batch)} for i, batch in enumerate(batches)]
            (root / COLLECTION_FILE).write_text(json.dumps({
                "format": "arama21-segments", "version": 1, "build": {"codecs": ["vb", "u32"]},
                "shards": shards, "counts": {"main_articles": self.index.doc_count},
            }), encoding="utf-8")
            for codec in ("vb", "u32"):
                write_index(self.index, root / f"solo-{codec}", codec=codec)
                for entry, batch in zip(shards, batches, strict=True):
                    shard = InvertedIndex(self.analyzer)
                    shard.extend(batch)
                    write_index(shard, root / codec / entry["name"], codec=codec)
                with (
                    DiskIndex(root / f"solo-{codec}") as disk,
                    SegmentedIndex(root, codec=codec) as segmented,
                ):
                    for query in ("alpha OR beta", "alpha AND NOT beta", "NOT (gamma OR alpha)"):
                        for limit in (1, 2, 10):
                            expected = rank(self.index, query, limit=limit, explain=True)
                            for reader in (disk, segmented):
                                actual = rank(reader, query, limit=limit, explain=True)
                                self.assertEqual(actual.avgdl, expected.avgdl)
                                self.assertEqual(actual.count, expected.count)
                                self.assertEqual(actual.hits, expected.hits)
                    ties = rank(segmented, "beta", limit=2)
                    self.assertEqual([hit.doc_id for hit in ties.hits], [3, 5])
            with redirect_stdout(StringIO()) as out:
                code = wiki_main(["search", str(root), "alpha", "--rank", "boolean", "--explain", "--show", "1"])
            self.assertEqual(code, 0)
            data = json.loads(out.getvalue())
            self.assertEqual((data["count"], data["shown"], data["ranking"]), (2, 1, "bm25"))
            self.assertEqual(data["bm25"]["N"], 5)
            row = data["results"][0]
            self.assertEqual(row["source_revision_id"], 100)
            self.assertTrue(row["source_url"].endswith("?oldid=100"))
            self.assertEqual(row["snippet"], "alpha alpha beta")

    def test_graded_metrics_and_unretrieved_relevant_documents(self):
        ap, ndcg = _metrics(["b", "a", "c"], {"a": 3, "b": 0, "d": 1})
        self.assertEqual(ap, 0.25)
        self.assertAlmostEqual(ndcg, (7 / log(3, 2)) / (7 + 1 / log(3, 2)))
        self.assertEqual(_metrics([], {"a": 1}), (0.0, 0.0))

    def test_cranfield_preserves_original_ids_with_crlf(self):
        data = ".I 002\r\n.W\r\none\r\n.I 004\r\n.W\r\ntwo\r\n"
        self.assertEqual(list(_records(data)), [{"I": "002", "W": "one"}, {"I": "004", "W": "two"}])
