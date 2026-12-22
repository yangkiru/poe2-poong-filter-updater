"""미리보기용 가짜 게임 폴더를 만든다."""

from __future__ import annotations

from pathlib import Path

SAMPLES = (
    ("k3Qm8A", "NeverSink-3strict-PoE2", "3-STRICT"),
    ("p0Lw2C", "NeverSink-4verystr-PoE2", "4-VERY-STRICT"),
    ("Zx91Vn", "NeverSink-5uberstr-PoE2", "5-UBER-STRICT"),
)


def write_demo(root: Path) -> Path:
    game = root / "Path of Exile 2"
    online = game / "OnlineFilters"
    online.mkdir(parents=True, exist_ok=True)
    for file_name, official, strictness in SAMPLES:
        (online / file_name).write_text(_online_filter(official, strictness), encoding="utf-8")
        (game / f"풍1 - {strictness}.filter").write_text(
            _existing_filter(official, strictness, "풍1"),
            encoding="utf-8",
        )
        (game / f"풍2 - {strictness}.filter").write_text(
            _existing_filter(official, strictness, "풍2"),
            encoding="utf-8",
        )
    (game / "풍1 - 6-UBER-PLUS-STRICT.filter").write_text(
        _existing_filter("NeverSink-6uberplus-PoE2", "6-UBER-PLUS-STRICT", "풍1"),
        encoding="utf-8",
    )
    for name in ("풍1-1.mp3", "풍1-3.mp3", "풍1-6.mp3", "풍2.mp3"):
        (game / name).write_bytes(b"ID3demo")
    return game


def _online_filter(official: str, strictness: str) -> str:
    return "\n".join(
        [
            f"#name: {official}",
            "# version: 1.0.0c",
            "# filterVersion: 1.0.3.demo",
            f"# TYPE: {strictness}",
            "Show # $type->currency $tier->t1",
            "\tClass Currency",
            "\tSetTextColor 255 255 255 255",
            "\tPlayAlertSound 3 300",
            "Show # $type->uniques $tier->t1",
            "\tRarity Unique",
            "\tSetFontSize 45",
            "\tPlayAlertSound 1 100",
            "Show # $type->waystones $tier->t15",
            "\tWaystoneTier >= 15",
            "\tPlayAlertSound 6 300",
            "Show # $type->newrule $tier->added",
            "\tBaseType \"Mirror of Kalandra\"",
            "\tPlayAlertSound 2 300",
            "",
        ]
    )


def _existing_filter(official: str, strictness: str, pack: str) -> str:
    if pack == "풍1":
        currency = 'CustomAlertSound "풍1-3.mp3" 280'
        unique = 'CustomAlertSound "풍1-1.mp3" 100'
        waystone = 'CustomAlertSound "풍1-6.mp3" 250'
    else:
        currency = 'CustomAlertSound "풍2.mp3" 300'
        unique = 'CustomAlertSound "풍2.mp3" 180'
        waystone = 'CustomAlertSound "풍2.mp3" 220'
    return "\n".join(
        [
            f"#name: {official}",
            "# version: 1.0.0c",
            "# filterVersion: 1.0.2.old",
            f"# TYPE: {strictness}",
            "Show # $type->currency $tier->t1",
            "\tClass Currency",
            "\tSetTextColor 1 1 1 255",
            f"\t{currency}",
            "Show # $type->uniques $tier->t1",
            "\tRarity Unique",
            "\tSetFontSize 32",
            f"\t{unique}",
            "Show # $type->waystones $tier->t15",
            "\tWaystoneTier >= 15",
            f"\t{waystone}",
            "",
        ]
    )
