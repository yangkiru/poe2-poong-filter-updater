import tempfile
import unittest
from pathlib import Path

from pungfilter.generate import apply_sounds, output_name, scan, update
from pungfilter.online import parse_header, scan_online_filters
from pungfilter.sounds import scan_sound_packs


FILTER_BODY = """#name: {name}
# VERSION: 1.0.2
# TYPE: {strictness}
Show
	PlayAlertSound 3 300
Show
	PlayAlertSound 1 100
# PlayAlertSound 6 300
Show
	PlayAlertSound None
"""


def write_online(folder: Path, file_name: str, name: str, strictness: str) -> None:
    (folder / file_name).write_text(
        FILTER_BODY.format(name=name, strictness=strictness),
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
        for index in range(1, 7):
            (self.root / f"풍1-{index}.mp3").write_bytes(b"ID3")
        (self.root / "풍2.mp3").write_bytes(b"ID3")
        (self.root / "readme-sound.mp3").write_bytes(b"ID3")

    def tearDown(self) -> None:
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

    def test_only_present_filters_are_planned(self) -> None:
        result = scan(self.online, self.root)
        outputs = [item["outputName"] for item in result.planned]
        self.assertEqual(
            outputs,
            [
                "풍1 - 3-STRICT.filter",
                "풍1 - 4-VERY-STRICT.filter",
                "풍1 - 5-UBER-STRICT.filter",
                "풍2 - 3-STRICT.filter",
                "풍2 - 4-VERY-STRICT.filter",
                "풍2 - 5-UBER-STRICT.filter",
            ],
        )
        self.assertNotIn("풍1 - 6-UBER-PLUS-STRICT.filter", outputs)
        self.assertIn("readme-sound.mp3", result.ignored_sounds)

    def test_numbered_sounds_replace_matching_alert_ids(self) -> None:
        packs, _, _ = scan_sound_packs(self.root)
        pack = next(item for item in packs if item.name == "풍1")
        text = "Show\n\tPlayAlertSound 3 300\n\tPlayAlertSound 6 120\n# PlayAlertSound 1 300\n"
        body, stats = apply_sounds(text, pack, 300)
        self.assertIn('CustomAlertSound "풍1-3.mp3" 300', body)
        self.assertIn('CustomAlertSound "풍1-6.mp3" 120', body)
        self.assertIn("# PlayAlertSound 1 300", body)
        self.assertEqual(stats["replaced"], 2)

    def test_single_sound_pack_covers_every_alert(self) -> None:
        packs, _, _ = scan_sound_packs(self.root)
        pack = next(item for item in packs if item.name == "풍2")
        body, stats = apply_sounds("\tPlayAlertSoundPositional 4 80\n", pack, 300)
        self.assertIn('CustomAlertSound "풍2.mp3" 80', body)
        self.assertEqual(stats["replaced"], 1)

    def test_update_writes_local_filters_and_skips_missing_strictness(self) -> None:
        result = update(self.online, self.root, self.root)
        self.assertEqual(len(result.written), 6)
        written = self.root / "풍1 - 5-UBER-STRICT.filter"
        text = written.read_text(encoding="utf-8")
        self.assertIn("# source: NeverSink-5uberstr-PoE2", text)
        self.assertIn('CustomAlertSound "풍1-3.mp3" 300', text)
        self.assertIn('CustomAlertSound "풍1-1.mp3" 100', text)
        self.assertIn("# PlayAlertSound 6 300", text)
        self.assertFalse((self.root / "풍1 - 6-UBER-PLUS-STRICT.filter").exists())
        again = update(self.online, self.root, self.root)
        self.assertEqual(again.written, [])
        self.assertEqual(len(again.unchanged), 6)

    def test_output_name_uses_pack_and_strictness(self) -> None:
        filters, _ = scan_online_filters(self.online)
        target = next(item for item in filters if item.official_name.endswith("5uberstr-PoE2"))
        self.assertEqual(output_name("풍1", target), "풍1 - 5-UBER-STRICT.filter")


if __name__ == "__main__":
    unittest.main()
