"""사운드 폴더에서 풍 사운드 묶음을 찾는다."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

AUDIO_EXTS = {".mp3", ".wav", ".ogg"}
SKIP_DIRS = {"onlinefilters", "screenshots", "minimap", "logs"}

# 풍1-3.mp3, 풍1_3.mp3, 풍1 3.mp3
INDEXED_RE = re.compile(
    r"^(?P<pack>.+?)[-_ ](?P<id>\d{1,2})\.(?P<ext>mp3|wav|ogg)$",
    re.IGNORECASE,
)
# 풍1.mp3
PLAIN_RE = re.compile(r"^(?P<pack>.+)\.(?P<ext>mp3|wav|ogg)$", re.IGNORECASE)
# 폴더 안의 3.mp3
BARE_ID_RE = re.compile(r"^(?P<id>\d{1,2})\.(?P<ext>mp3|wav|ogg)$", re.IGNORECASE)


@dataclass
class SoundPack:
    name: str
    fallback: str | None = None
    by_id: dict[int, str] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)

    def sound_for(self, sound_id: int) -> str | None:
        if sound_id in self.by_id:
            return self.by_id[sound_id]
        return self.fallback

    def summary(self) -> str:
        parts = []
        if self.by_id:
            ids = ", ".join(str(item) for item in sorted(self.by_id))
            parts.append(f"번호 {ids}")
        if self.fallback:
            parts.append(f"기본 {self.fallback}")
        return " · ".join(parts) if parts else "연결된 파일 없음"


def scan_sound_packs(sound_dir: Path) -> tuple[list[SoundPack], list[str], list[str]]:
    warnings: list[str] = []
    ignored: list[str] = []
    if not sound_dir.is_dir():
        return [], [f"사운드 폴더가 없습니다: {sound_dir}"], []

    packs: dict[str, SoundPack] = {}

    def pack(name: str) -> SoundPack:
        key = name.strip()
        if key not in packs:
            packs[key] = SoundPack(name=key)
        return packs[key]

    try:
        entries = list(sound_dir.iterdir())
    except OSError as exc:
        return [], [f"사운드 폴더를 읽지 못했습니다: {exc}"], []

    for entry in sorted(entries, key=lambda item: item.name.lower()):
        if entry.is_file() and entry.suffix.lower() in AUDIO_EXTS:
            _absorb_file(pack, entry.name, entry.name, ignored)
        elif entry.is_dir() and entry.name.lower() not in SKIP_DIRS and not entry.name.startswith("."):
            _absorb_folder(pack, entry, ignored)

    ready = [item for item in packs.values() if item.fallback or item.by_id]
    ready.sort(key=lambda item: _natural_key(item.name))
    if not ready:
        warnings.append(
            "사운드 묶음을 찾지 못했습니다. 예: 풍1-1.mp3 ~ 풍1-6.mp3, 또는 풍1.mp3, 또는 풍1 폴더."
        )
    return ready, warnings, ignored


def _absorb_folder(pack_factory, folder: Path, ignored: list[str]) -> None:
    try:
        files = [item for item in folder.iterdir() if item.is_file() and item.suffix.lower() in AUDIO_EXTS]
    except OSError:
        return
    if not files:
        return
    current = pack_factory(folder.name)
    for item in sorted(files, key=lambda path: path.name.lower()):
        relative = f"{folder.name}/{item.name}"
        bare = BARE_ID_RE.match(item.name)
        if bare:
            sound_id = int(bare.group("id"))
            if 1 <= sound_id <= 16:
                current.by_id[sound_id] = relative
                current.files.append(relative)
                continue
        indexed = INDEXED_RE.match(item.name)
        if indexed and indexed.group("pack").strip().lower() == folder.name.lower():
            sound_id = int(indexed.group("id"))
            if 1 <= sound_id <= 16:
                current.by_id[sound_id] = relative
                current.files.append(relative)
                continue
        plain = PLAIN_RE.match(item.name)
        if plain and plain.group("pack").strip().lower() == folder.name.lower():
            current.fallback = relative
            current.files.append(relative)
            continue
        if len(files) == 1 and current.fallback is None and not current.by_id:
            current.fallback = relative
            current.files.append(relative)
            continue
        ignored.append(relative)


def _absorb_file(pack_factory, file_name: str, relative: str, ignored: list[str]) -> None:
    indexed = INDEXED_RE.match(file_name)
    if indexed:
        sound_id = int(indexed.group("id"))
        pack_name = indexed.group("pack").strip()
        if pack_name and 1 <= sound_id <= 16:
            current = pack_factory(pack_name)
            # 같은 번호가 여러 확장자면 mp3를 우선한다.
            previous = current.by_id.get(sound_id)
            if previous is None or _ext_rank(relative) < _ext_rank(previous):
                current.by_id[sound_id] = relative
            if relative not in current.files:
                current.files.append(relative)
            return
    plain = PLAIN_RE.match(file_name)
    if plain:
        pack_name = plain.group("pack").strip()
        # 풍1.mp3처럼 이름 끝이 숫자인 파일만 단독 묶음으로 본다.
        if pack_name and pack_name[-1].isdigit():
            current = pack_factory(pack_name)
            previous = current.fallback
            if previous is None or _ext_rank(relative) < _ext_rank(previous):
                current.fallback = relative
            if relative not in current.files:
                current.files.append(relative)
            return
    ignored.append(relative)


def _ext_rank(name: str) -> int:
    ext = Path(name).suffix.lower()
    return {".mp3": 0, ".wav": 1, ".ogg": 2}.get(ext, 9)


def _natural_key(name: str) -> list:
    parts = re.split(r"(\d+)", name.lower())
    key: list = []
    for part in parts:
        if part.isdigit():
            key.append(int(part))
        else:
            key.append(part)
    return key
