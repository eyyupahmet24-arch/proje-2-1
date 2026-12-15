import hashlib
from io import BytesIO
import json
import runpy
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from arama21.wiki import SegmentedIndex


START_DESKTOP = Path(__file__).resolve().parents[1] / "scripts/start-desktop.py"


class DesktopDemoTests(unittest.TestCase):
    def test_builds_searchable_demo_once(self):
        repository = START_DESKTOP.parents[1]
        script = runpy.run_path(str(START_DESKTOP))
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


class DesktopFullIndexTests(unittest.TestCase):
    def test_launch_enables_card_images_for_real_indexes(self):
        launch = runpy.run_path(str(START_DESKTOP))["main"]
        with TemporaryDirectory() as directory:
            index = Path(directory).resolve()
            (index / "collection.json").write_text("{}", encoding="utf-8")
            overrides = {
                "prepare_python": Mock(return_value=Path(sys.executable)),
                "prepare_demo": Mock(return_value=index),
                "prepare_full_index": Mock(return_value=index),
            }
            with patch.dict(launch.__globals__, overrides), patch("subprocess.run") as run:
                run.return_value.returncode = 0
                for options, images in (([], True), (["--index", str(index)], True), (["--demo"], False)):
                    with self.subTest(options=options), patch.object(sys, "argv", [str(START_DESKTOP), *options]):
                        self.assertEqual(launch(), 0)
                        command = run.call_args.args[0]
                        self.assertIn(str(index), command)
                        self.assertEqual("--no-images" not in command, images)

    def test_retries_after_corrupt_download_and_reuses_valid_index(self):
        prepare_full_index = runpy.run_path(str(START_DESKTOP))["prepare_full_index"]
        manifest = {
            "format": "arama21-segments",
            "counts": {"main_articles": 709_174},
            "shards": [{"name": f"part-{number:05}"} for number in range(89)],
        }
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("full-index/collection.json", json.dumps(manifest))
        archive_bytes = stream.getvalue()
        bad_bytes = archive_bytes[:-1] + bytes([archive_bytes[-1] ^ 1])
        responses = [BytesIO(bad_bytes), BytesIO(archive_bytes)]
        for response in responses:
            response.status = 206
            response.headers = {"Content-Range": f"bytes 0-{len(archive_bytes) - 1}/{len(archive_bytes)}"}
        open_download = Mock(side_effect=[TimeoutError(), *responses])

        with TemporaryDirectory() as directory:
            root = Path(directory)
            overrides = {
                "ROOT": root,
                "INDEX_BYTES": len(archive_bytes),
                "INDEX_SHA256": hashlib.sha256(archive_bytes).hexdigest(),
                "urlopen": open_download,
            }
            with patch.dict(prepare_full_index.__globals__, overrides):
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    prepare_full_index()
                self.assertEqual(list((root / ".local/desktop-full").iterdir()), [])
                index = prepare_full_index()
                self.assertEqual(json.loads((index / "collection.json").read_bytes()), manifest)
                self.assertEqual(prepare_full_index(), index)
                self.assertEqual(open_download.call_count, 3)
