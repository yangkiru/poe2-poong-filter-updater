"""게임 폴더에 이미 있는 풍필터를 찾는다."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .blocks import parse_filter, sound_files
from .online import parse_header, strictness_from_name
from .textio import read_filter_text

FILE_RE = re.compile(r"^(?P<pack>.+?)\s+-\s+(?P<label>.+)\.filter$", re.IGNORECASE)
PACK_RE = re.compile(r"^#\s*pack\s*:\s*(.+?)\s*$", re.IGNORECASE)
STRICT_RE = re.compile(r"^#\s*strictness\s*:\s*(.+?)\s*$", re.IGNORECASE)
SOURCE_RE = re.compile(r"^#\s*source\s*:\s*(.+?)\s*$", re.IGNORECASE)


@dataclass
class ExistingFilter:
    path: Path
    file_name: str
    pack: str
    strictness: str
    source_name: str
    links: list[str]
    files: list[str]
    text: str
    mtime: float
    version: str


def scan_existing_filters(folders: list[Path]) -> tuple[list[ExistingFilter], list[str]]:
    warnings: list[str] = []
    found: dict[str, ExistingFilter] = {}
    seen_dirs: set[Path] = set()

    for folder in folders:
        if not folder:
            continue
        resolved = folder.expanduser()
        try:
            key = resolved.resolve()
        except OSError:
            key = resolved
        if key in seen_dirs:
            continue
        seen_dirs.add(key)
        if not resolved.is_dir():
            continue
        try:
            entries = sorted(resolved.iterdir(), key=lambda item: item.name.lower())
        except OSError as exc:
            warnings.append(f"기존 필터 폴더를 읽지 못했습니다: {exc}")
            continue
        for entry in entries:
            if not entry.is_file() or entry.suffix.lower() != ".filter":
                continue
            item = _read_existing(entry, warnings)
            if item is None:
                continue
            previous = found.get(item.file_name.lower())
            if previous is None or entry.stat().st_mtime >= previous.path.stat().st_mtime:
                found[item.file_name.lower()] = item

    ordered = sorted(found.values(), key=lambda item: (item.pack.lower(), item.strictness, item.file_name.lower()))
    if not ordered:
        warnings.append("사운드 링크가 들어 있는 기존 필터가 없습니다. 예: 풍1 - 4-VERY-STRICT.filter")
    return ordered, warnings


def _read_existing(path: Path, warnings: list[str]) -> ExistingFilter | None:
    try:
        text, _newline = read_filter_text(path)
    except OSError as exc:
        warnings.append(f"{path.name}: 읽기 실패 ({exc})")
        return None
    parsed = parse_filter(text)
    links = [sound.strip() for block in parsed.blocks for sound in block.sounds]
    if not links:
        return None

    pack = ""
    strictness = ""
    source_name = ""
    for line in text.splitlines()[:20]:
        stripped = line.strip()
        if not pack:
            match = PACK_RE.match(stripped)
            if match:
                pack = match.group(1).strip()
        if not strictness:
            match = STRICT_RE.match(stripped)
            if match:
                strictness = match.group(1).strip()
        if not source_name:
            match = SOURCE_RE.match(stripped)
            if match:
                source_name = match.group(1).strip()

    file_match = FILE_RE.match(path.name)
    if file_match:
        pack = pack or file_match.group("pack").strip()
        strictness = strictness or file_match.group("label").strip()
    _official, header_strictness, version = parse_header(text)
    if not strictness:
        strictness = header_strictness or strictness_from_name(path.stem)
    if not pack:
        pack = path.stem
    if not strictness:
        warnings.append(f"{path.name}: 엄격도를 읽지 못해 온라인 필터와 맞추지 못했습니다.")
        return None

    files: list[str] = []
    for link in links:
        for name in sound_files(link):
            if name not in files:
                files.append(name)
    return ExistingFilter(
        path=path,
        file_name=path.name,
        pack=pack,
        strictness=strictness,
        source_name=source_name,
        links=links,
        files=files,
        text=text,
        mtime=path.stat().st_mtime,
        version=version,
    )
