from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.resume_trwiki import Chunk, download, recover_pending


class WikiDownloadTests(unittest.TestCase):
    def test_interrupted_range_is_reused_on_retry(self):
        payload = b"abcdefghijklmnopqrstuvwxyz" * 8
        total = len(payload)
        calls = []

        def curl(arguments, **kwargs):
            range_value = arguments[arguments.index("--range") + 1]
            start, end = map(int, range_value.split("-"))
            headers = Path(arguments[arguments.index("--dump-header") + 1])
            output = Path(arguments[arguments.index("--output") + 1])
            headers.write_text(f"HTTP/1.1 206 Partial Content\nContent-Range: bytes {start}-{end}/{total}\n")
            calls.append(start)
            cutoff = (start + end) // 2 if start == 5 else end
            output.write_bytes(payload[start:cutoff + 1])
            return SimpleNamespace(returncode=28 if cutoff < end else 0)

        with TemporaryDirectory() as temporary:
            raw = Path(temporary) / "wiki.bz2"
            raw.with_suffix(".bz2.part").write_bytes(payload[:5])
            result = raw.with_suffix(".assembling")
            with patch("scripts.resume_trwiki.subprocess.run", side_effect=curl):
                download("https://dumps.wikimedia.org/wiki.bz2", raw, total, result)
            self.assertEqual(result.read_bytes(), payload)
            self.assertIn(5, calls)
            self.assertIn(38, calls)

    def test_invalid_content_range_is_not_appended(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            part = root / "chunk"
            part.write_bytes(b"ab")
            (root / "chunk.incoming").write_bytes(b"cd")
            (root / "chunk.incoming.headers").write_text("Content-Range: bytes 3-9/10")
            self.assertEqual(recover_pending(Chunk(part, 0, 9), 10), 2)
            self.assertEqual(part.read_bytes(), b"ab")
