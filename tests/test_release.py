import hashlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from poongfilter.launcher import clean_child_env, pid_alive, replace_program, wait_for_pids
from poongfilter.release import (
    _extract,
    _fetch_release_page,
    apply_package_update,
    is_newer,
    package_state,
    parse_author_link,
    restore_missing_assets,
    version_key,
)


class ReleaseTests(unittest.TestCase):
    def test_version_order(self) -> None:
        self.assertEqual(version_key("v1.0.0"), (1, 0, 0))
        self.assertTrue(is_newer("1.1.0", "1.0.0"))
        self.assertFalse(is_newer("1.0.0", "1.1.0"))
        self.assertFalse(is_newer("1.1.0", "1.1.0"))
        self.assertFalse(is_newer("1.1.0", "1.1.1"))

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

    def test_local_version_ahead_is_not_a_program_update(self) -> None:
        release = {
            "tag": "1.1.0",
            "name": "1.1.0",
            "publishedAt": "",
            "htmlUrl": "",
            "assets": [],
        }
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            with (
                patch("poongfilter.release.settings_path", return_value=root / "settings.json"),
                patch("poongfilter.release.fetch_latest_release", return_value=release),
                patch("poongfilter.release.fetch_author_link", return_value=""),
                patch("poongfilter.release.__version__", "1.1.1"),
                patch("poongfilter.release._CACHE", {"at": 0.0, "release": None, "link": ""}),
            ):
                state = package_state({"soundDir": str(root), "outputDir": str(root)})
        self.assertFalse(state["programUpdate"])
        self.assertTrue(state["localAhead"])
        self.assertEqual(state["currentVersion"], "1.1.1")

    def test_current_sounds_are_not_an_update_without_marker(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            sound_dir = root / "sounds"
            sound_dir.mkdir()
            payload = b"same-sound"
            (sound_dir / "풍1-3.mp3").write_bytes(payload)
            archive = root / "sounds.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("풍1-3.mp3", payload)
            archive.write_bytes(buffer.getvalue())
            digest = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
            settings_file = root / "settings.json"
            release = {
                "tag": "1.3.14",
                "name": "1.3.14",
                "publishedAt": "",
                "htmlUrl": "",
                "assets": [
                    {
                        "name": "sounds.zip",
                        "url": "https://github.com/yangkiru/poe2-poong-filter-updater/releases/download/1.3.14/sounds.zip",
                        "size": archive.stat().st_size,
                        "digest": digest,
                    }
                ],
            }

            def fake_download(asset, dest, progress, start, end, label):
                dest.write_bytes(archive.read_bytes())

            with (
                patch("poongfilter.release.settings_path", return_value=settings_file),
                patch("poongfilter.release.fetch_latest_release", return_value=release),
                patch("poongfilter.release.fetch_author_link", return_value=""),
                patch("poongfilter.release._download", side_effect=fake_download),
                patch("poongfilter.release._CACHE", {"at": 0.0, "release": None, "link": ""}),
            ):
                state = package_state({"soundDir": str(sound_dir), "outputDir": str(sound_dir)})
            self.assertFalse(state["programUpdate"])
            self.assertFalse(state["localAhead"])
            self.assertFalse(state["soundUpdate"])
            self.assertFalse(state["filterUpdate"])
            saved = (root / ".poong-package.json").read_text(encoding="utf-8")
            self.assertIn(digest, saved)

    def test_missing_sound_file_needs_update(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            sound_dir = root / "sounds"
            sound_dir.mkdir()
            archive = root / "sounds.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("풍1-3.mp3", b"same-sound")
            archive.write_bytes(buffer.getvalue())
            digest = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
            release = {
                "tag": "1.3.14",
                "name": "1.3.14",
                "publishedAt": "",
                "htmlUrl": "",
                "assets": [
                    {
                        "name": "sounds.zip",
                        "url": "https://github.com/yangkiru/poe2-poong-filter-updater/releases/download/1.3.14/sounds.zip",
                        "size": archive.stat().st_size,
                        "digest": digest,
                    }
                ],
            }

            def fake_download(asset, dest, progress, start, end, label):
                dest.write_bytes(archive.read_bytes())

            with (
                patch("poongfilter.release.settings_path", return_value=root / "settings.json"),
                patch("poongfilter.release.fetch_latest_release", return_value=release),
                patch("poongfilter.release.fetch_author_link", return_value=""),
                patch("poongfilter.release._download", side_effect=fake_download),
                patch("poongfilter.release._CACHE", {"at": 0.0, "release": None, "link": ""}),
            ):
                state = package_state({"soundDir": str(sound_dir), "outputDir": str(sound_dir)})
            self.assertTrue(state["soundUpdate"])

    def test_missing_sounds_are_restored_from_release(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            sound_dir = root / "sounds"
            sound_dir.mkdir()
            archive = root / "sounds.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("mario-1.mp3", b"one")
                zipped.writestr("002-s1.mp3", b"two")
            archive.write_bytes(buffer.getvalue())
            digest = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
            release = {
                "tag": "1.3.14",
                "name": "1.3.14",
                "publishedAt": "",
                "htmlUrl": "",
                "assets": [
                    {
                        "name": "sounds.zip",
                        "url": "https://github.com/yangkiru/poe2-poong-filter-updater/releases/download/1.3.14/sounds.zip",
                        "size": archive.stat().st_size,
                        "digest": digest,
                    }
                ],
            }

            def fake_download(asset, dest, progress, start, end, label):
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.read_bytes())

            with (
                patch("poongfilter.release.settings_path", return_value=root / "settings.json"),
                patch("poongfilter.release.fetch_latest_release", return_value=release),
                patch("poongfilter.release._download", side_effect=fake_download),
            ):
                result = restore_missing_assets({"soundDir": str(sound_dir), "outputDir": str(sound_dir)})
                again = restore_missing_assets({"soundDir": str(sound_dir), "outputDir": str(sound_dir)})
            self.assertEqual(sorted(result["sounds"]), ["002-s1.mp3", "mario-1.mp3"])
            self.assertEqual((sound_dir / "mario-1.mp3").read_bytes(), b"one")
            self.assertEqual(again["sounds"], [])

    def test_digest_marker_without_files_needs_update_when_sounds_are_gone(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            sound_dir = root / "sounds"
            sound_dir.mkdir()
            archive = root / "sounds.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("풍1-3.mp3", b"same-sound")
            archive.write_bytes(buffer.getvalue())
            digest = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
            (root / ".poong-package.json").write_text(
                '{"release": "1.3.14", "soundsDigest": "%s", "filtersDigest": ""}' % digest,
                encoding="utf-8",
            )
            release = {
                "tag": "1.3.14",
                "name": "1.3.14",
                "publishedAt": "",
                "htmlUrl": "",
                "assets": [
                    {
                        "name": "sounds.zip",
                        "url": "https://github.com/yangkiru/poe2-poong-filter-updater/releases/download/1.3.14/sounds.zip",
                        "size": archive.stat().st_size,
                        "digest": digest,
                    }
                ],
            }

            def fake_download(asset, dest, progress, start, end, label):
                dest.write_bytes(archive.read_bytes())

            with (
                patch("poongfilter.release.settings_path", return_value=root / "settings.json"),
                patch("poongfilter.release.fetch_latest_release", return_value=release),
                patch("poongfilter.release.fetch_author_link", return_value=""),
                patch("poongfilter.release._download", side_effect=fake_download),
                patch("poongfilter.release._CACHE", {"at": 0.0, "release": None, "link": ""}),
            ):
                state = package_state({"soundDir": str(sound_dir), "outputDir": str(sound_dir)})
            self.assertTrue(state["soundUpdate"])

    def test_package_update_writes_only_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            sound_dir = root / "sounds"
            output_dir = root / "filters"
            sound_dir.mkdir()
            output_dir.mkdir()
            (sound_dir / "풍1-3.mp3").write_bytes(b"keep-sound")
            (output_dir / "풍1.filter").write_text("keep-filter", encoding="utf-8")
            sounds_archive = root / "sounds.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("풍1-3.mp3", b"release-sound")
                zipped.writestr("풍2.mp3", b"new-sound")
            sounds_archive.write_bytes(buffer.getvalue())
            filters_archive = root / "filters.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("풍1.filter", "release-filter")
                zipped.writestr("풍2.filter", "new-filter")
            filters_archive.write_bytes(buffer.getvalue())
            sounds_digest = "sha256:" + hashlib.sha256(sounds_archive.read_bytes()).hexdigest()
            filters_digest = "sha256:" + hashlib.sha256(filters_archive.read_bytes()).hexdigest()
            release = {
                "tag": "1.3.14",
                "name": "1.3.14",
                "publishedAt": "",
                "htmlUrl": "",
                "assets": [
                    {
                        "name": "sounds.zip",
                        "url": "https://github.com/yangkiru/poe2-poong-filter-updater/releases/download/1.3.14/sounds.zip",
                        "size": sounds_archive.stat().st_size,
                        "digest": sounds_digest,
                    },
                    {
                        "name": "filters.zip",
                        "url": "https://github.com/yangkiru/poe2-poong-filter-updater/releases/download/1.3.14/filters.zip",
                        "size": filters_archive.stat().st_size,
                        "digest": filters_digest,
                    },
                ],
            }

            def fake_download(asset, dest, progress, start, end, label):
                dest.parent.mkdir(parents=True, exist_ok=True)
                if asset["name"] == "sounds.zip":
                    dest.write_bytes(sounds_archive.read_bytes())
                elif asset["name"] == "filters.zip":
                    dest.write_bytes(filters_archive.read_bytes())
                else:
                    dest.write_bytes(b"")

            with (
                patch("poongfilter.release.settings_path", return_value=root / "settings.json"),
                patch("poongfilter.release.fetch_latest_release", return_value=release),
                patch("poongfilter.release._download", side_effect=fake_download),
            ):
                result = apply_package_update({"soundDir": str(sound_dir), "outputDir": str(output_dir)})
            self.assertEqual((sound_dir / "풍1-3.mp3").read_bytes(), b"keep-sound")
            self.assertEqual((sound_dir / "풍2.mp3").read_bytes(), b"new-sound")
            self.assertEqual((output_dir / "풍1.filter").read_text(encoding="utf-8"), "keep-filter")
            self.assertEqual((output_dir / "풍2.filter").read_text(encoding="utf-8"), "new-filter")
            self.assertEqual(result["sounds"], ["풍2.mp3"])
            self.assertEqual(result["filters"], ["풍2.filter"])

    def test_size_marker_does_not_force_update_when_files_match(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            sound_dir = root / "sounds"
            sound_dir.mkdir()
            payload = b"same-sound"
            (sound_dir / "풍1-3.mp3").write_bytes(payload)
            archive = root / "sounds.zip"
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr("풍1-3.mp3", payload)
            archive.write_bytes(buffer.getvalue())
            digest = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
            (root / ".poong-package.json").write_text(
                '{"release": "1.0.0", "soundsDigest": "size:%d", "filtersDigest": ""}' % archive.stat().st_size,
                encoding="utf-8",
            )
            release = {
                "tag": "1.3.14",
                "name": "1.3.14",
                "publishedAt": "",
                "htmlUrl": "",
                "assets": [
                    {
                        "name": "sounds.zip",
                        "url": "https://github.com/yangkiru/poe2-poong-filter-updater/releases/download/1.3.14/sounds.zip",
                        "size": archive.stat().st_size,
                        "digest": digest,
                    }
                ],
            }

            def fake_download(asset, dest, progress, start, end, label):
                dest.write_bytes(archive.read_bytes())

            with (
                patch("poongfilter.release.settings_path", return_value=root / "settings.json"),
                patch("poongfilter.release.fetch_latest_release", return_value=release),
                patch("poongfilter.release.fetch_author_link", return_value=""),
                patch("poongfilter.release._download", side_effect=fake_download),
                patch("poongfilter.release._CACHE", {"at": 0.0, "release": None, "link": ""}),
            ):
                state = package_state({"soundDir": str(sound_dir), "outputDir": str(sound_dir)})
            self.assertFalse(state["soundUpdate"])
            self.assertFalse(state["programUpdate"])

    def test_launcher_keeps_a_renamed_program_path(self) -> None:
        env = clean_child_env(
            {
                "PATH": "keep",
                "_PYI_APPLICATION_HOME_DIR": "drop",
                "_MEIPASS2": "drop",
                "KEEP": "1",
            }
        )
        self.assertEqual(env["PATH"], "keep")
        self.assertEqual(env["KEEP"], "1")
        self.assertNotIn("_PYI_APPLICATION_HOME_DIR", env)
        self.assertNotIn("_MEIPASS2", env)

        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            source = root / "PoongFilterUpdater.exe"
            target = root / "내필터.exe"
            source.write_bytes(b"new-updater")
            target.write_bytes(b"old-updater")
            replace_program(source, target, timeout=2)
            self.assertEqual(target.name, "내필터.exe")
            self.assertEqual(target.read_bytes(), b"new-updater")
            self.assertTrue(target.is_file())
            self.assertFalse((root / "내필터.new.exe").exists())

        missing = 2**31 - 3
        self.assertFalse(pid_alive(missing))
        wait_for_pids([missing], timeout=1)


if __name__ == "__main__":
    unittest.main()
