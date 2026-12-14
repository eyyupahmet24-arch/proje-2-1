from hashlib import sha256
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from arama21 import DiskIndex, Document, IndexFormatError, InvertedIndex, TextAnalyzer, write_index
from arama21.codec import UINT32_MAX, decode_doc_ids, decode_vb, encode_doc_ids, encode_vb


ROOT = Path(__file__).resolve().parents[1]
WORDS = ("cat", "dog", "fish", "sky", "train", "unknown")


class CodecTests(unittest.TestCase):
    def test_vb_boundary_and_known_bytes(self):
        values = [0, 1, 127, 128, 16_383, 16_384, UINT32_MAX]
        payload = bytes.fromhex("80 81 ff 01 80 7f ff 01 00 80 0f 7f 7f 7f ff")
        self.assertEqual(encode_vb(values), payload)
        self.assertEqual(list(decode_vb(payload)), values)
        self.assertEqual(list(decode_vb(b"")), [])

    def test_rejects_invalid_vb(self):
        for payload in (b"\x01", b"\x00\x81", b"\x1f\x7f\x7f\x7f\xff"):
            with self.subTest(payload=payload), self.assertRaises(IndexFormatError):
                list(decode_vb(payload))
        for value in (-1, UINT32_MAX + 1):
            with self.assertRaises(ValueError):
                encode_vb([value])

    def test_gap_encoding_and_invalid_order(self):
        for codec in ("u32", "vb"):
            for docs in ([], [1], [81, 86, 90, 101], [1, 129, UINT32_MAX]):
                self.assertEqual(list(decode_doc_ids(encode_doc_ids(docs, codec), codec, UINT32_MAX)), docs)
            for docs in ([0], [1, 1], [4, 2]):
                with self.assertRaises(ValueError):
                    encode_doc_ids(docs, codec)
        self.assertEqual(encode_doc_ids([81, 86, 90, 101], "vb"), bytes.fromhex("d1 85 84 8b"))
        for payload, codec in ((b"\x80", "vb"), (b"\x81\x80", "vb"), (b"\x01", "u32")):
            with self.assertRaises(IndexFormatError):
                list(decode_doc_ids(payload, codec, 100))


class DiskTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.index = InvertedIndex(TextAnalyzer("en", stemming=False, stop_words=False))
        self.index.extend([
            Document("Cat", "cat cat and"),
            Document("Fish", "cat dog fish"),
            Document("", ""),
            Document("Sun", "cat"),
        ])

    def write(self, codec="vb"):
        path = self.root / codec
        write_index(self.index, path, codec=codec)
        return path

    def change_manifest(self, path, change):
        file = path / "manifest.json"
        manifest = json.loads(file.read_bytes())
        change(manifest)
        file.write_text(json.dumps(manifest), encoding="utf-8")

    def test_reopen_and_statistics(self):
        for codec in ("u32", "vb"):
            path = self.write(codec)
            with DiskIndex(path) as disk:
                disk.verify()
                self.assertEqual(disk.doc_count, 4)
                self.assertEqual(disk.term_frequencies("cat"), ((1, 3), (2, 1), (4, 1)))
                self.assertEqual([disk.document_length(i) for i in range(1, 5)], [4, 4, 0, 2])
                self.assertEqual(disk.document(1), self.index.document(1))
                with self.assertRaises(KeyError):
                    disk.document(0)
                self.assertEqual(disk.postings("missing"), ())
                self.assertEqual(disk.analyzer.analyze("the running"), ["the", "running"])
                self.assertEqual(disk.statistics()["total_bytes"], sum(item.stat().st_size for item in path.iterdir()))

    def test_same_results_in_memory_and_disk_for_300_queries(self):
        rng = random.Random(201)
        self.index.extend(Document("", " ".join(rng.choices(WORDS[:-1], k=rng.randrange(8)))) for _ in range(160))
        flat_dir = self.write("u32")
        vb_dir = self.write()
        with DiskIndex(flat_dir) as flat, DiskIndex(vb_dir) as compressed:
            oracle = {
                word: {doc_id for doc_id in range(1, self.index.doc_count + 1)
                       if word in (self.index.document(doc_id).title + " " + self.index.document(doc_id).text).lower().split()}
                for word in WORDS
            }
            universe = set(range(1, self.index.doc_count + 1))
            queries = [
                ("NOT missing", sorted(universe)),
                ("cat AND NOT fish", sorted(oracle["cat"] - oracle["fish"])),
                ("cat OR (fish AND NOT dog)", sorted(oracle["cat"] | (oracle["fish"] - oracle["dog"]))),
            ]
            for _ in range(300):
                a, b, c = rng.choices(WORDS, k=3)
                queries.append((f"({a} OR {b}) AND NOT {c}", sorted((oracle[a] | oracle[b]) - oracle[c])))
            for query, expected in queries:
                with self.subTest(query=query):
                    self.assertEqual(self.index.search(query), expected)
                    self.assertEqual(flat.search(query), expected)
                    self.assertEqual(compressed.search(query), expected)
            self.assertLess(compressed.statistics()["files_bytes"]["postings.bin"], flat.statistics()["files_bytes"]["postings.bin"])

    def test_empty_index(self):
        self.index = InvertedIndex(TextAnalyzer())
        for codec in ("u32", "vb"):
            with DiskIndex(self.write(codec)) as disk:
                disk.verify()
                self.assertEqual(disk.search("NOT kedi"), [])
                self.assertEqual(disk.statistics()["posting_count"], 0)

    def test_rejects_format_version_and_truncated_file(self):
        path = self.write()
        self.change_manifest(path, lambda info: info.update(version=99))
        with self.assertRaisesRegex(IndexFormatError, "sürüm"):
            DiskIndex(path)
        flat = self.write("u32")
        payload = flat / "postings.bin"
        payload.write_bytes(payload.read_bytes()[:-1])
        with self.assertRaisesRegex(IndexFormatError, "boyutu"):
            DiskIndex(flat)

    def test_detects_corrupted_offsets_and_vb_before_returning_result(self):
        path = self.write()
        payload = path / "postings.bin"
        original = payload.read_bytes()
        payload.write_bytes(b"\x01" + original[1:])
        with DiskIndex(path) as disk:
            with self.assertRaisesRegex(IndexFormatError, "Kesik VB"):
                disk.search("and")
            with self.assertRaisesRegex(IndexFormatError, "SHA-256"):
                disk.verify()

        terms = path / "terms.jsonl"
        rows = [json.loads(row) for row in terms.read_bytes().splitlines()]
        rows[0][2] = 1
        corrupted = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
        terms.write_bytes(corrupted)
        self.change_manifest(
            path, lambda info: info["files"]["terms.jsonl"].update(bytes=len(corrupted), sha256=sha256(corrupted).hexdigest())
        )
        with self.assertRaisesRegex(IndexFormatError, "ofset"):
            DiskIndex(path)

    def test_verify_rejects_zero_tf_even_when_digest_matches(self):
        path = self.write()
        file = path / "frequencies.bin"
        data = b"\x80" + file.read_bytes()[1:]
        file.write_bytes(data)
        self.change_manifest(path, lambda info: info["files"][file.name].update(sha256=sha256(data).hexdigest()))
        with DiskIndex(path) as disk, self.assertRaisesRegex(IndexFormatError, "TF"):
            disk.verify()

    def test_existing_index_and_failed_write_are_preserved(self):
        existing = self.write()
        with self.assertRaises(FileExistsError):
            write_index(self.index, existing)
        with DiskIndex(existing) as disk:
            self.assertEqual(disk.search("cat"), [1, 2, 4])
        interrupted = self.root / "interrupted"
        with patch("arama21.storage.encode_doc_ids", side_effect=OSError("test interruption")):
            with self.assertRaisesRegex(OSError, "test interruption"):
                write_index(self.index, interrupted)
        self.assertFalse(interrupted.exists())
        self.assertEqual(list(self.root.iterdir()), [existing])

    def test_new_process_queries_persisted_index(self):
        for codec in ("u32", "vb"):
            path = self.write(codec)
            def run(*args):
                result = subprocess.run(
                    [sys.executable, "-X", "utf8", "-m", "arama21", *args],
                    cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
                )
                return json.loads(result.stdout)
            result = run("search", str(path), "cat AND NOT fish")
            self.assertEqual([doc["doc_id"] for doc in result["results"]], [1, 4])
            self.assertTrue(run("inspect", str(path), "--verify")["verified"])
