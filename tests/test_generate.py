import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from poongfilter.blocks import transfer_sounds
from poongfilter.custom import apply_custom_filter, filter_id_from_input, resolve_filter
from poongfilter.sounds import connect_sound, list_filter_blocks
from poongfilter.generate import scan, update
from poongfilter.local import scan_existing_filters
from poongfilter.online import parse_header, scan_online_filters
from poongfilter.remote import (
    TRACKED_FILTERS,
    compare_versions,
    online_filter_bytes,
    recover_online_filters,
    sync_tracked_online_filters,
)


ONLINE = """#name: {name}
# version: 1.0.0c
# filterVersion: 1.0.3
# TYPE: {strictness}
Show # $type->currency $tier->t1
	Class Currency
	SetTextColor 255 255 255 255
	PlayAlertSound 3 300
Show # $type->uniques $tier->t1
	Rarity Unique
	SetFontSize 45
	PlayAlertSound 1 100
Show # $type->newrule $tier->added
	BaseType "Mirror of Kalandra"
	PlayAlertSound 2 300
"""

EXISTING = """#name: {name}
# version: 1.0.0c
# filterVersion: 1.0.2
# TYPE: {strictness}
Show # $type->currency $tier->t1
	Class Currency
	SetTextColor 1 1 1 255
	CustomAlertSound "풍1-3.mp3" 280
Show # $type->uniques $tier->t1
	Rarity Unique
	SetFontSize 32
	CustomAlertSound "풍1-1.mp3" 100
Show # $type->removed $tier->old
	BaseType "Old Item"
	CustomAlertSound "old.mp3" 90
"""


def write_online(folder: Path, file_name: str, name: str, strictness: str) -> None:
    (folder / file_name).write_text(
        ONLINE.format(name=name, strictness=strictness),
        encoding="utf-8",
    )


class GenerateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.online = self.root / "OnlineFilters"
        self.online.mkdir()
        write_online(self.online, "a8Kx2m", "NeverSink-5uberstr-PoE2", "5-UBER-STRICT")
        write_online(self.online, "Qp91zz", "NeverSink-4verystr-PoE2", "4-VERY-STRICT")
        write_online(self.online, "mm02aa", "NeverSink-3strict-PoE2", "3-STRICT")
        for strictness, name in (
            ("3-STRICT", "NeverSink-3strict-PoE2"),
            ("4-VERY-STRICT", "NeverSink-4verystr-PoE2"),
            ("5-UBER-STRICT", "NeverSink-5uberstr-PoE2"),
            ("6-UBER-PLUS-STRICT", "NeverSink-6uberplus-PoE2"),
        ):
            (self.root / f"풍1 - {strictness}.filter").write_text(
                EXISTING.format(name=name, strictness=strictness),
                encoding="utf-8",
            )
        (self.root / "풍1-3.mp3").write_bytes(b"ID3")
        (self.root / "풍1-1.mp3").write_bytes(b"ID3")
        self.templates = self.root / "pack-templates"
        self.template_patch = patch("poongfilter.generate.template_dir", return_value=self.templates)
        self.template_patch.start()

    def tearDown(self) -> None:
        self.template_patch.stop()
        self.tmp.cleanup()

    def test_reads_official_name_from_hashed_file(self) -> None:
        filters, warnings = scan_online_filters(self.online)
        names = [item.official_name for item in filters]
        self.assertEqual(
            names,
            [
                "NeverSink-3strict-PoE2",
                "NeverSink-4verystr-PoE2",
                "NeverSink-5uberstr-PoE2",
            ],
        )
        self.assertEqual(warnings, [])
        self.assertEqual(filters[2].strictness, "5-UBER-STRICT")

    def test_strictness_from_name_when_type_missing(self) -> None:
        official, strictness, version = parse_header("#name: NeverSink-4verystr-PoE2\nShow\n")
        self.assertEqual(official, "NeverSink-4verystr-PoE2")
        self.assertEqual(strictness, "4-VERY-STRICT")
        self.assertEqual(version, "")

    def test_reads_filter_version_and_ignores_game_version(self) -> None:
        _official, _strictness, version = parse_header(
            "# version: 1.0.0c\n# filterVersion: 1.0.2.2026.356.1\n# VERSION: 1.0.0c\nShow\n"
        )
        self.assertEqual(version, "1.0.2.2026.356.1")
        _official, _strictness, ignored = parse_header("# version: 1.0.0c\nShow\n")
        self.assertEqual(ignored, "")
        official, strictness, fubgun = parse_header(
            "#name:Endgame Mapping\n#version:1.0.0c\n#filterVersion:1.0.1a\n# TYPE: 4-VERY STRICT\nShow\n"
        )
        self.assertEqual(official, "Endgame Mapping")
        self.assertEqual(strictness, "fubgun-end")
        self.assertEqual(fubgun, "1.0.1a")
        _official, _strictness, header_only = parse_header("# VERSION: 1.0.1a\n#version:1.0.0c\nShow\n")
        self.assertEqual(header_only, "1.0.1a")

    def test_only_matching_existing_filters_are_planned(self) -> None:
        result = scan(self.online, [self.root], self.root)
        outputs = [item["outputName"] for item in result.planned]
        self.assertEqual(
            outputs,
            [
                "풍1 - 3-STRICT.filter",
                "풍1 - 4-VERY-STRICT.filter",
                "풍1 - 5-UBER-STRICT.filter",
            ],
        )
        self.assertTrue(any("6-UBER-PLUS-STRICT" in item for item in result.skipped))

    def test_online_content_keeps_existing_sound_links(self) -> None:
        body, stats = transfer_sounds(
            ONLINE.format(name="NeverSink-5uberstr-PoE2", strictness="5-UBER-STRICT"),
            EXISTING.format(name="NeverSink-5uberstr-PoE2", strictness="5-UBER-STRICT"),
        )
        self.assertIn("SetTextColor 255 255 255 255", body)
        self.assertIn("SetFontSize 45", body)
        self.assertNotIn("SetTextColor 1 1 1 255", body)
        self.assertNotIn("Old Item", body)
        self.assertIn('CustomAlertSound "풍1-3.mp3" 280', body)
        self.assertIn('CustomAlertSound "풍1-1.mp3" 100', body)
        self.assertIn("PlayAlertSound 2 300", body)
        self.assertNotIn("PlayAlertSound 3 300", body)
        self.assertEqual(stats["applied"], 2)
        self.assertEqual(stats["unmatched"], 1)

    def test_update_rewrites_existing_filters_from_online(self) -> None:
        result = update(self.online, [self.root], self.root, self.root)
        self.assertEqual(len(result.written), 3)
        text = (self.root / "풍1 - 5-UBER-STRICT.filter").read_text(encoding="utf-8")
        self.assertIn("# source: NeverSink-5uberstr-PoE2", text)
        self.assertIn("# filterVersion: 1.0.3", text)
        self.assertIn("# version: 1.0.0c", text)
        self.assertIn("Mirror of Kalandra", text)
        self.assertIn('CustomAlertSound "풍1-3.mp3" 280', text)
        self.assertIn("PlayAlertSound 2 300", text)
        self.assertNotIn("Old Item", text)
        again = update(self.online, [self.root], self.root, self.root)
        self.assertEqual(again.written, [])
        self.assertEqual(len(again.unchanged), 3)
        existing, _warnings = scan_existing_filters([self.root])
        versions = {item.file_name: item.version for item in existing}
        self.assertEqual(versions["풍1 - 5-UBER-STRICT.filter"], "1.0.3")
        self.assertNotEqual(versions["풍1 - 5-UBER-STRICT.filter"], "1.0.0c")

    def test_page_version_marks_local_filters_that_need_update(self) -> None:
        same = compare_versions("1.0.3", "1.0.3", ["1.0.3"])
        self.assertFalse(same["neverSinkUpdateNeeded"])
        self.assertFalse(same["poongUpdateNeeded"])
        stale = compare_versions("1.0.3", "1.0.2", ["1.0.2"])
        self.assertTrue(stale["neverSinkUpdateNeeded"])
        self.assertTrue(stale["poongUpdateNeeded"])
        missing = compare_versions("1.0.3", "", ["1.0.2"])
        self.assertFalse(missing["downloaded"])
        self.assertTrue(missing["neverSinkUpdateNeeded"])
        self.assertTrue(missing["poongUpdateNeeded"])

    def test_fubgun_end_files_use_endgame_mapping_not_very_strict(self) -> None:
        write_online(self.online, "vpoRlpHJ", "Endgame Mapping", "4-VERY STRICT")
        (self.online / "vpoRlpHJ").write_text(
            "#name:Endgame Mapping\n#version:1.0.0c\n#filterVersion:1.0.1a\n# TYPE: 4-VERY STRICT\n"
            "Show # fubgun\n\tBaseType \"Mirror of Kalandra\"\n\tPlayAlertSound 2 300\n",
            encoding="utf-8",
        )
        (self.root / "풍1 - fubgun-end.filter").write_text(
            EXISTING.format(name="Endgame Mapping", strictness="4-VERY STRICT"),
            encoding="utf-8",
        )
        result = scan(self.online, [self.root], self.root)
        planned = {item["existingFile"]: item["officialName"] for item in result.planned}
        self.assertEqual(planned["풍1 - fubgun-end.filter"], "Endgame Mapping")
        self.assertEqual(planned["풍1 - 4-VERY-STRICT.filter"], "NeverSink-4verystr-PoE2")
        self.assertNotEqual(planned["풍1 - fubgun-end.filter"], "NeverSink-4verystr-PoE2")

    def test_fubgun_early_and_uber_do_not_use_neversink_strictness(self) -> None:
        (self.online / "rXevKLIX").write_text(
            "#name:Early Mapping\n#version:1.0.0c\n#filterVersion:1.0.1a.2026.351.2\n# TYPE: 2-SEMI-STRICT\n"
            "Show # early\n\tBaseType \"Mirror of Kalandra\"\n\tPlayAlertSound 2 300\n",
            encoding="utf-8",
        )
        (self.online / "YP1pMltR").write_text(
            "#name:Uber-Strict Filter\n#version:1.0.0c\n#filterVersion:1.0.2.2026.356.21\n# TYPE: 5-UBER STRICT\n"
            "Show # uber\n\tBaseType \"Mirror of Kalandra\"\n\tPlayAlertSound 2 300\n",
            encoding="utf-8",
        )
        write_online(self.online, "semi", "NeverSink-2semistr-PoE2", "2-SEMI-STRICT")
        (self.root / "풍1 - 2-SEMI-STRICT.filter").write_text(
            EXISTING.format(name="NeverSink-2semistr-PoE2", strictness="2-SEMI-STRICT"),
            encoding="utf-8",
        )
        (self.root / "풍1 - fubgun-early.filter").write_text(
            EXISTING.format(name="Early Mapping", strictness="2-SEMI-STRICT"),
            encoding="utf-8",
        )
        (self.root / "풍1 - fubgun-uber.filter").write_text(
            EXISTING.format(name="Uber-Strict Filter", strictness="5-UBER STRICT"),
            encoding="utf-8",
        )
        result = scan(self.online, [self.root], self.root)
        planned = {item["existingFile"]: item["officialName"] for item in result.planned}
        self.assertEqual(planned["풍1 - fubgun-early.filter"], "Early Mapping")
        self.assertEqual(planned["풍1 - fubgun-uber.filter"], "Uber-Strict Filter")
        self.assertEqual(planned["풍1 - 2-SEMI-STRICT.filter"], "NeverSink-2semistr-PoE2")
        self.assertEqual(planned["풍1 - 5-UBER-STRICT.filter"], "NeverSink-5uberstr-PoE2")
        official, strictness, version = parse_header(
            "#name:Early Mapping\n#version:1.0.0c\n#filterVersion:1.0.1a.2026.351.2\n# TYPE: 2-SEMI-STRICT\nShow\n"
        )
        self.assertEqual((official, strictness, version), ("Early Mapping", "fubgun-early", "1.0.1a.2026.351.2"))

    def test_missing_local_poong_filter_is_created_from_online(self) -> None:
        (self.online / "YP1pMltR").write_text(
            "#name:Uber-Strict Filter\n#version:1.0.0c\n#filterVersion:1.0.2.2026.356.21\n# TYPE: 5-UBER STRICT\n"
            "Show # $type->currency $tier->t1\n\tClass Currency\n\tPlayAlertSound 3 300\n"
            "Show # uber-only\n\tBaseType \"Mirror of Kalandra\"\n\tPlayAlertSound 2 300\n",
            encoding="utf-8",
        )
        (self.root / "풍2 - 4-VERY-STRICT.filter").write_text(
            EXISTING.format(name="NeverSink-4verystr-PoE2", strictness="4-VERY-STRICT").replace("풍1-", "풍2-"),
            encoding="utf-8",
        )
        scanned = scan(self.online, [self.root], self.root)
        created = {item["outputName"]: item["officialName"] for item in scanned.planned if item["created"]}
        self.assertEqual(created["풍1 - fubgun-uber.filter"], "Uber-Strict Filter")
        self.assertEqual(created["풍2 - fubgun-uber.filter"], "Uber-Strict Filter")
        self.assertEqual(created["풍2 - 3-STRICT.filter"], "NeverSink-3strict-PoE2")
        self.assertNotIn("풍1 - 5-UBER-STRICT.filter", created)
        self.assertNotIn("풍1 - fubgun-end.filter", created)

        result = update(self.online, [self.root], self.root, self.root)
        self.assertIn("풍1 - fubgun-uber.filter", result.written)
        self.assertIn("풍2 - fubgun-uber.filter", result.written)
        text = (self.root / "풍1 - fubgun-uber.filter").read_text(encoding="utf-8")
        self.assertIn("# source: Uber-Strict Filter", text)
        self.assertIn("# strictness: fubgun-uber", text)
        self.assertIn("# filterVersion: 1.0.2.2026.356.21", text)
        self.assertIn('CustomAlertSound "풍1-3.mp3" 280', text)
        self.assertIn("uber-only", text)
        other = (self.root / "풍2 - fubgun-uber.filter").read_text(encoding="utf-8")
        self.assertIn('CustomAlertSound "풍2-3.mp3" 280', other)
        self.assertNotIn('CustomAlertSound "풍1-3.mp3" 280', other)
        again = scan(self.online, [self.root], self.root)
        self.assertFalse(any(item["created"] for item in again.planned))

    def _settings(self) -> dict:
        return {
            "gameDir": str(self.root),
            "onlineDir": str(self.online),
            "soundDir": str(self.root),
            "outputDir": str(self.root),
        }

    def test_custom_apply_uses_local_and_online_filters(self) -> None:
        local = self.root / "내커스텀.filter"
        local.write_text(
            ONLINE.format(name="My Custom Filter", strictness="CUSTOM"),
            encoding="utf-8",
        )
        (self.root / "풍2 - 4-VERY-STRICT.filter").write_text(
            EXISTING.format(name="NeverSink-4verystr-PoE2", strictness="4-VERY-STRICT").replace("풍1-", "풍2-"),
            encoding="utf-8",
        )
        local_result = apply_custom_filter(self._settings(), str(local))
        self.assertEqual(local_result["kind"], "local")
        self.assertEqual(
            local_result["written"],
            ["풍1 - My Custom Filter.filter", "풍2 - My Custom Filter.filter"],
        )
        local_text = (self.root / "풍1 - My Custom Filter.filter").read_text(encoding="utf-8")
        self.assertIn('CustomAlertSound "풍1-3.mp3" 280', local_text)
        self.assertIn("My Custom Filter", local_text)
        second = (self.root / "풍2 - My Custom Filter.filter").read_text(encoding="utf-8")
        self.assertIn('CustomAlertSound "풍2-3.mp3" 280', second)
        self.assertTrue(local.is_file())

        online_result = apply_custom_filter(self._settings(), "NeverSink-5uberstr-PoE2")
        self.assertEqual(online_result["kind"], "online")
        self.assertEqual(online_result["officialName"], "NeverSink-5uberstr-PoE2")
        self.assertIn("풍1 - NeverSink-5uberstr-PoE2.filter", online_result["written"])
        self.assertIn("풍2 - NeverSink-5uberstr-PoE2.filter", online_result["written"])
        online_text = (self.root / "풍1 - NeverSink-5uberstr-PoE2.filter").read_text(encoding="utf-8")
        self.assertIn('CustomAlertSound "풍1-3.mp3" 280', online_text)
        self.assertIn("# source: NeverSink-5uberstr-PoE2", online_text)

        by_id = resolve_filter("a8Kx2m", self._settings())
        self.assertEqual(by_id.kind, "online")
        self.assertEqual(by_id.official_name, "NeverSink-5uberstr-PoE2")
        self.assertEqual(
            filter_id_from_input("https://poe2.kakaogames.com/item-filter/YP1pMltR"),
            "YP1pMltR",
        )

    def test_connect_new_sound_to_local_filter_rule(self) -> None:
        target = self.root / "풍1 - filterA.filter"
        target.write_text(ONLINE.format(name="filterA", strictness="CUSTOM"), encoding="utf-8")
        sound = self.root / "새소리.mp3"
        sound.write_bytes(b"ID3")
        blocks = list_filter_blocks(str(target))
        self.assertGreaterEqual(len(blocks["blocks"]), 1)
        result = connect_sound(self._settings(), str(target), 0, str(sound), 240)
        self.assertEqual(result["sound"], 'CustomAlertSound "새소리.mp3" 240')
        text = target.read_text(encoding="utf-8")
        self.assertIn('CustomAlertSound "새소리.mp3" 240', text)
        self.assertTrue((self.root / "새소리.mp3").is_file())

    def test_deleted_filters_are_rebuilt_for_every_saved_pack(self) -> None:
        (self.root / "풍2 - 4-VERY-STRICT.filter").write_text(
            EXISTING.format(name="NeverSink-4verystr-PoE2", strictness="4-VERY-STRICT").replace("풍1-", "풍2-"),
            encoding="utf-8",
        )
        (self.root / "풍3 - 4-VERY-STRICT.filter").write_text(
            EXISTING.format(name="NeverSink-4verystr-PoE2", strictness="4-VERY-STRICT").replace("풍1-", "풍3-"),
            encoding="utf-8",
        )
        scan(self.online, [self.root], self.root)
        for path in self.root.glob("풍*.filter"):
            path.unlink()
        result = update(self.online, [self.root], self.root, self.root)
        written = set(result.written)
        self.assertIn("풍1 - 5-UBER-STRICT.filter", written)
        self.assertIn("풍2 - 4-VERY-STRICT.filter", written)
        self.assertIn("풍3 - 3-STRICT.filter", written)
        self.assertIn("풍2 - 5-UBER-STRICT.filter", written)
        text = (self.root / "풍3 - 5-UBER-STRICT.filter").read_text(encoding="utf-8")
        self.assertIn('CustomAlertSound "풍3-3.mp3" 280', text)
        self.assertNotIn('CustomAlertSound "풍1-3.mp3" 280', text)

    def test_downloaded_filter_without_local_poong_needs_update(self) -> None:
        missing_local = compare_versions("1.0.2.2026.356.21", "1.0.2.2026.356.21", [])
        self.assertTrue(missing_local["downloaded"])
        self.assertTrue(missing_local["poongUpdateNeeded"])

    def test_online_filter_file_keeps_page_body_and_game_header(self) -> None:
        body = (
            "# VERSION: 1.0.3\r\n"
            "# TYPE: 5-UBER-STRICT\r\n"
            "Show\r\n"
            "\tClass Currency\r\n"
        )
        raw = online_filter_bytes(
            {
                "filter_name": "NeverSink-5uberstr-PoE2",
                "filter": body,
                "version": "1.0.3",
                "lastValidVersion": "1.0.0c",
                "realm": "poe2",
                "type": "Normal",
                "lastUpdated": "2026-12-17T04:57:28+0000",
            }
        )
        text = raw.decode("utf-8")
        lines = text.split("\n")
        self.assertEqual(lines[0], "#Online Item Filter")
        self.assertEqual(lines[1], "#name:NeverSink-5uberstr-PoE2")
        self.assertEqual(lines[2], "#version:1.0.0c")
        self.assertEqual(lines[3], "#realm:poe2")
        self.assertEqual(lines[6], "#filterVersion:1.0.3")
        self.assertEqual(lines[8], "#lastUpdate:2026-12-17T04:57:28Z")
        self.assertTrue(raw.endswith(body.encode("utf-8")))
        official, strictness, version = parse_header(text)
        self.assertEqual(official, "NeverSink-5uberstr-PoE2")
        self.assertEqual(strictness, "5-UBER-STRICT")
        self.assertEqual(version, "1.0.3")

    def test_sync_writes_tracked_filter_when_local_copy_is_missing(self) -> None:
        body = "# VERSION: 1.0.9\n# TYPE: 0-SOFT\nShow\n\tClass Currency\n"
        payload = {
            "filter_name": "NeverSink-0toosoft-PoE2",
            "filter": body,
            "version": "1.0.9",
            "lastValidVersion": "1.0.0c",
            "realm": "poe2",
            "type": "Normal",
            "lastUpdated": "2026-12-17T04:57:28+0000",
        }

        def fake_fetch(filter_id: str) -> dict:
            if filter_id != "LnlDQocB":
                raise ValueError("skip")
            return payload

        cache = self.root / "online-filters"
        with patch("poongfilter.remote.fetch_filter_payload", side_effect=fake_fetch):
            result = sync_tracked_online_filters(self.online, cache_dir=cache)
        saved = self.online / "LnlDQocB"
        self.assertEqual(result["written"], ["LnlDQocB"])
        self.assertTrue(saved.is_file())
        text = saved.read_text(encoding="utf-8")
        self.assertIn("#filterVersion:1.0.9", text)
        self.assertTrue(text.endswith(body))
        self.assertEqual((cache / "LnlDQocB").read_bytes(), saved.read_bytes())
        with patch("poongfilter.remote.fetch_filter_payload", side_effect=fake_fetch):
            again = sync_tracked_online_filters(self.online, cache_dir=cache)
        self.assertEqual(again["unchanged"], ["LnlDQocB"])
        self.assertEqual(again["written"], [])

    def test_recover_restores_deleted_online_filter_from_cache(self) -> None:
        body = "# VERSION: 1.0.9\n# TYPE: 0-SOFT\nShow\n\tClass Currency\n"
        payload = {
            "filter_name": "NeverSink-0toosoft-PoE2",
            "filter": body,
            "version": "1.0.9",
            "lastValidVersion": "1.0.0c",
            "realm": "poe2",
            "type": "Normal",
            "lastUpdated": "2026-12-17T04:57:28+0000",
        }

        def fake_fetch(filter_id: str) -> dict:
            if filter_id != "LnlDQocB":
                raise ValueError("skip")
            return payload

        cache = self.root / "online-filters"
        with patch("poongfilter.remote.fetch_filter_payload", side_effect=fake_fetch):
            sync_tracked_online_filters(self.online, cache_dir=cache)
        saved = (self.online / "LnlDQocB").read_bytes()
        (self.online / "LnlDQocB").unlink()
        for filter_id, _official_name, _label in TRACKED_FILTERS:
            if filter_id != "LnlDQocB" and not (self.online / filter_id).is_file():
                write_online(self.online, filter_id, "placeholder", "CUSTOM")

        def fail_fetch(filter_id: str) -> dict:
            raise AssertionError(f"should not fetch {filter_id}")

        with patch("poongfilter.remote.fetch_filter_payload", side_effect=fail_fetch):
            recover_online_filters(self.online, cache_dir=cache)
        restored = self.online / "LnlDQocB"
        self.assertTrue(restored.is_file())
        self.assertEqual(restored.read_bytes(), saved)
        self.assertEqual((cache / "LnlDQocB").read_bytes(), saved)


if __name__ == "__main__":
    unittest.main()
