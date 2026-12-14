import runpy
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from arama21.wiki import SegmentedIndex


class DesktopDemoTests(unittest.TestCase):
    def test_builds_searchable_demo_once(self):
        repository = Path(__file__).resolve().parents[1]
        script = runpy.run_path(str(repository / "scripts/start-desktop.py"))
        prepare_demo = script["prepare_demo"]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "examples").mkdir()
            shutil.copyfile(repository / "examples/demo-wiki.xml", root / "examples/demo-wiki.xml")
            with patch.dict(prepare_demo.__globals__, {"ROOT": root}):
                index_path = prepare_demo(Path(sys.executable))
                self.assertEqual(prepare_demo(Path(sys.executable)), index_path)

            with SegmentedIndex(index_path, skips=True) as index:
                self.assertEqual(index.doc_count, 3)
                self.assertEqual(index.search("güneş AND enerji"), [1, 2])
                self.assertEqual(index.search("kömür"), [3])
                self.assertEqual(index.search("Erzincan"), [])
