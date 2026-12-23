import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from poongfilter.release import _extract, _fetch_release_page, is_newer, parse_author_link, version_key


class ReleaseTests(unittest.TestCase):
    def test_version_order(self) -> None:
        self.assertEqual(version_key("v1.0.0"), (1, 0, 0))
        self.assertTrue(is_newer("1.1.0", "1.0.0"))
        self.assertFalse(is_newer("1.0.0", "1.1.0"))
        self.assertFalse(is_newer("1.1.0", "1.1.0"))

    def test_author_link(self) -> None:
        readme = "# 풍필터\n\n게시글 링크: https://example.com/poong\n"
        self.assertEqual(parse_author_link(readme), "https://example.com/poong")
        self.assertEqual(parse_author_link("게시글 링크:\n"), "")
        self.assertEqual(
            parse_author_link("게시글 링크: [원작자 글](https://example.com/post)\n"),
            "https://example.com/post",
        )

    def test_release_page_fallback(self) -> None:
        release = _fetch_release_page()
        self.assertTrue(release["tag"])
        names = {item["name"] for item in release["assets"]}
        self.assertIn("PoongFilterUpdater.exe", names)
        self.assertIn("sounds.zip", names)

    def test_extract_rejects_parent_and_keeps_sounds(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            archive = root / "sounds.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("풍1-3.mp3", b"sound")
                zipped.writestr("../escape.mp3", b"bad")
                zipped.writestr("notes.txt", b"skip")
            archive.write_bytes(buffer.getvalue())
            dest = root / "out"
            dest.mkdir()
            with self.assertRaises(ValueError):
                _extract(archive, dest, {".mp3"}, None, "푸는 중")
            self.assertFalse((root / "escape.mp3").exists())

            safe = root / "safe.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("풍1-3.mp3", b"sound")
                zipped.writestr("notes.txt", b"skip")
            safe.write_bytes(buffer.getvalue())
            written = _extract(safe, dest, {".mp3"}, None, "푸는 중")
            self.assertEqual(written, ["풍1-3.mp3"])
            self.assertTrue((dest / "풍1-3.mp3").is_file())
            self.assertFalse((dest / "notes.txt").exists())


if __name__ == "__main__":
    unittest.main()
