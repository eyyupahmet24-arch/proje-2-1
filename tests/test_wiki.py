import bz2
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from arama21 import Document, IndexFormatError, InvertedIndex, TextAnalyzer, write_index
from arama21.desktop_search import search
from arama21.wiki import SegmentedIndex, build_collection, clean_wikitext

try:
    import lxml
    import mwparserfromhell
    import zstandard
except ImportError:
    WIKI_DEPS = False
else:
    WIKI_DEPS = True


WIKI_XML = b"""<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">
<page><title>D1</title><ns>0</ns><id>101</id><revision><id>202</id><text>kedi mama</text></revision></page>
<page><title>Template</title><ns>10</ns><revision><text>kedi</text></revision></page>
<page><title>Redirect</title><ns>0</ns><redirect title="D1"/><revision><text>kedi</text></revision></page>
<page><title>D2</title><ns>0</ns><revision><text>kedi oyuncak</text></revision></page>
<page><title>D3</title><ns>0</ns><revision><text>mama</text></revision></page>
<page><title>D4</title><ns>0</ns><revision><text/></revision></page>
</mediawiki>"""


@unittest.skipUnless(WIKI_DEPS, "Kur: pip install .[wiki]")
class WikiTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "wiki.bz2"
        self.payload = bz2.compress(WIKI_XML)
        self.source.write_bytes(self.payload)

    def test_import_counts_shards_and_search(self):
        target = self.root / "index"
        options = dict(sha256=sha256(self.payload).hexdigest(), batch_size=2, workers=1, codecs=("u32", "vb"))
        manifest = build_collection(self.source, target, **options)
        self.assertEqual(build_collection(self.source, target, **options), manifest)
        self.assertEqual(manifest["counts"], {
            "main_articles": 4, "other_namespace": 1, "redirect": 1, "missing_source_text": 1,
        })
        for codec in ("u32", "vb"):
            with SegmentedIndex(target, codec=codec) as index:
                self.assertEqual(index.search("kedi AND NOT mama"), [2])
                self.assertEqual(index.search("NOT (kedi OR mama)"), [4])
                self.assertEqual(index.search("kedi OR mama"), [1, 2, 3])
                self.assertEqual(index.document(3).title, "D3")
                self.assertEqual(index.document(1).source_page_id, 101)
                self.assertEqual(index.document(1).source_revision_id, 202)
                for shard in index.shards:
                    shard.verify()

    def test_bad_sha_and_truncated_source_do_not_publish(self):
        target = self.root / "index"
        with self.assertRaises(IndexFormatError):
            build_collection(self.source, target, sha256="0" * 64)
        self.assertFalse(target.exists())
        self.source.write_bytes(self.payload[:30])
        with self.assertRaises(EOFError):
            build_collection(self.source, target, limit=1)
        self.assertFalse((target / "collection.json").exists())

    def test_compressed_documents_are_random_access_and_verifiable(self):
        target = self.root / "index"
        build_collection(
            self.source, target, sha256=sha256(self.payload).hexdigest(), batch_size=2, workers=1,
            document_codec="zstd",
        )
        with SegmentedIndex(target) as index:
            self.assertEqual(index.search("kedi"), [1, 2])
            self.assertEqual(index.document(1).text, "kedi mama")
            self.assertEqual(index.document(4).text, "")
            self.assertEqual(index.document(1).source_revision_id, 202)
            self.assertIn("documents.zst", index.statistics()["files_bytes"])
            for shard in index.shards:
                shard.verify()

    def test_skips_collection_preserves_results_across_part_boundaries(self):
        from arama21.wiki import build_collection_skips

        target = self.root / "index"
        build_collection(
            self.source, target, sha256=sha256(self.payload).hexdigest(), batch_size=2, workers=1,
        )
        self.assertEqual(build_collection_skips(target)["parts"], 2)
        with SegmentedIndex(target, skips=True) as index:
            self.assertEqual(index.search("kedi OR mama"), [1, 2, 3])
            self.assertEqual(index.search("NOT (kedi OR mama)"), [4])
            self.assertEqual(index.document(3).title, "D3")

    def test_new_province_index_and_legacy_resume_keep_their_analyzers(self):
        xml = WIKI_XML.replace(b"<title>D1</title>", b"<title>Erzincan</title>")
        xml = xml.replace(b"<title>D2</title>", b"<title>Erzinca</title>")
        self.source.write_bytes(bz2.compress(xml))
        legacy, protected = self.root / "legacy", self.root / "protected"
        legacy.mkdir()
        (legacy / "build.json").write_text(json.dumps({
            "source": self.source.name, "source_bytes": self.source.stat().st_size,
            "source_sha256": None, "limit": 2, "batch_size": 1, "codecs": ["vb"],
        }), encoding="utf-8")
        first_shard = InvertedIndex(TextAnalyzer("tr", protect_provinces=False))
        first_shard.add(Document("Erzincan", "kedi mama", 101, 202))
        write_index(first_shard, legacy / "vb" / "part-00000", codec="vb")

        for target in (legacy, protected):
            manifest = build_collection(self.source, target, limit=2, batch_size=1, workers=1)
            self.assertEqual(build_collection(self.source, target, limit=2, batch_size=1, workers=1), manifest)
        with SegmentedIndex(legacy) as index:
            self.assertEqual(index.analyzer.analyze("Erzincan’da"), ["erzinca"])
            self.assertEqual(index.search("erzincan"), [1, 2])
        with SegmentedIndex(protected) as index:
            self.assertEqual(index.search("Erzincan’da"), [1])
            self.assertEqual(index.search("erzinca"), [2])
            run = search(index, "Erzincan’da", "text")
            self.assertEqual((run.tokens[0].output, run.tokens[0].treatment), ("erzincan", "İl adı korundu"))
            self.assertEqual([document.title for _, document in run.documents], ["Erzincan"])

    def test_markup_keeps_visible_text(self):
        text = clean_wikitext("A [[konu|bağlantı]] {{şablon|gizli}} <ref>kaynak</ref> [[Dosya:foo|başlık]] B")
        self.assertIn("bağlantı", text)
        self.assertTrue(text.endswith("B"))
        for excluded in ("gizli", "kaynak", "foo"):
            self.assertNotIn(excluded, text)
