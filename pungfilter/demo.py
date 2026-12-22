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
        (online / file_name).write_text(
            "\n".join(
                [
                    f"#name: {official}",
                    "# VERSION: 1.0.2.demo",
                    f"# TYPE: {strictness}",
                    "Show",
                    "\tClass Currency",
                    "\tPlayAlertSound 3 300",
                    "Show",
                    "\tRarity Unique",
                    "\tPlayAlertSound 1 100",
                    "Show",
                    "\tWaystoneTier >= 15",
                    "\tPlayAlertSound 6 300",
                    "",
                ]
            ),
            encoding="utf-8",
        )
    for index in range(1, 7):
        (game / f"풍1-{index}.mp3").write_bytes(b"ID3demo")
    (game / "풍2.mp3").write_bytes(b"ID3demo")
    return game
