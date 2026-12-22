"""온라인 필터에 사운드 파일을 연결해 로컬 풍필터를 만든다."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .online import OnlineFilter, safe_filename, scan_online_filters
from .sounds import SoundPack, scan_sound_packs
from .textio import write_filter_text

SOUND_LINE = re.compile(
    r"^(?P<indent>\s*)(?P<cmd>PlayAlertSoundPositional|PlayAlertSound)\s+"
    r"(?P<id>None|\d+)(?:\s+(?P<volume>\d+))?\s*(?P<comment>#.*)?$",
    re.IGNORECASE,
)
MANIFEST_NAME = ".pungfilter-manifest.json"
OUTPUT_MARK = "pungfilter-generated"


@dataclass
class ScanResult:
    filters: list[OnlineFilter]
    packs: list[SoundPack]
    warnings: list[str]
    ignored_sounds: list[str]
    planned: list[dict] = field(default_factory=list)


@dataclass
class UpdateResult:
    written: list[str]
    unchanged: list[str]
    removed: list[str]
    copied: list[str]
    warnings: list[str]
    planned: list[dict]


def scan(online_dir: Path, sound_dir: Path) -> ScanResult:
    filters, filter_warnings = scan_online_filters(online_dir)
    packs, pack_warnings, ignored = scan_sound_packs(sound_dir)
    planned = []
    for pack in packs:
        for item in filters:
            planned.append(
                {
                    "pack": pack.name,
                    "officialName": item.official_name,
                    "strictness": item.strictness,
                    "version": item.version,
                    "sourceFile": item.file_name,
                    "outputName": output_name(pack.name, item),
                }
            )
    return ScanResult(
        filters=filters,
        packs=packs,
        warnings=filter_warnings + pack_warnings,
        ignored_sounds=ignored,
        planned=planned,
    )


def output_name(pack_name: str, item: OnlineFilter) -> str:
    label = item.strictness or item.official_name
    return f"{safe_filename(pack_name)} - {safe_filename(label)}.filter"


def apply_sounds(text: str, pack: SoundPack, volume_fallback: int) -> tuple[str, dict]:
    replaced = 0
    kept = 0
    missing_ids: set[int] = set()
    used: set[str] = set()
    out_lines: list[str] = []
    for line in text.splitlines():
        match = SOUND_LINE.match(line)
        if not match or match.group("id").lower() == "none":
            out_lines.append(line)
            continue
        sound_id = int(match.group("id"))
        filename = pack.sound_for(sound_id)
        if not filename:
            kept += 1
            missing_ids.add(sound_id)
            out_lines.append(line)
            continue
        volume = match.group("volume") or str(volume_fallback)
        comment = f" {match.group('comment')}" if match.group("comment") else ""
        quoted = filename.replace('"', "")
        out_lines.append(
            f'{match.group("indent")}CustomAlertSound "{quoted}" {volume}{comment}'
        )
        replaced += 1
        used.add(filename)
    body = "\n".join(out_lines)
    if text.endswith("\n") or text.endswith("\r\n"):
        body += "\n"
    return body, {
        "replaced": replaced,
        "kept": kept,
        "missingIds": sorted(missing_ids),
        "used": sorted(used),
    }


def update(
    online_dir: Path,
    sound_dir: Path,
    output_dir: Path,
    *,
    remove_stale: bool = True,
    volume_fallback: int = 300,
) -> UpdateResult:
    scanned = scan(online_dir, sound_dir)
    warnings = list(scanned.warnings)
    if not scanned.filters:
        warnings.append("적용할 온라인 필터가 없습니다. 게임을 한 번 실행해 필터를 받은 뒤 다시 시도하세요.")
    if not scanned.packs:
        warnings.append("연결할 사운드 묶음이 없습니다.")
    if not scanned.filters or not scanned.packs:
        return UpdateResult([], [], [], [], warnings, scanned.planned)

    output_dir.mkdir(parents=True, exist_ok=True)
    previous = _read_manifest(output_dir)
    written: list[str] = []
    unchanged: list[str] = []
    copied: list[str] = []
    produced: list[str] = []
    used_sounds: set[str] = set()

    for pack in scanned.packs:
        for item in scanned.filters:
            name = output_name(pack.name, item)
            produced.append(name)
            body, stats = apply_sounds(item.text, pack, volume_fallback)
            used_sounds.update(stats["used"])
            if stats["missingIds"]:
                ids = ", ".join(str(value) for value in stats["missingIds"])
                warnings.append(
                    f"{name}: 사운드 번호 {ids}에 맞는 파일이 없어 원래 알림음을 유지했습니다."
                )
            if stats["replaced"] == 0:
                warnings.append(f"{name}: 바꾼 알림음이 없습니다.")
            header = _header(pack, item, stats)
            content = header + body
            target = output_dir / name
            if target.is_file():
                try:
                    existing = target.read_text(encoding="utf-8")
                except OSError:
                    existing = ""
                if _without_stamp(existing) == _without_stamp(content):
                    unchanged.append(name)
                    continue
            write_filter_text(target, content, "\r\n")
            written.append(name)

    for relative in sorted(used_sounds):
        source = sound_dir / relative
        dest = output_dir / relative
        if not source.is_file():
            warnings.append(f"사운드 파일이 없습니다: {relative}")
            continue
        if source.resolve() == dest.resolve():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file() and dest.stat().st_size == source.stat().st_size and dest.stat().st_mtime >= source.stat().st_mtime:
            continue
        shutil.copy2(source, dest)
        copied.append(relative)

    removed: list[str] = []
    if remove_stale:
        stale = [name for name in previous if name not in produced]
        for name in stale:
            target = output_dir / name
            if target.is_file() and _is_generated(target):
                target.unlink()
                removed.append(name)

    _write_manifest(output_dir, produced)
    return UpdateResult(written, unchanged, removed, copied, _unique(warnings), scanned.planned)


def _header(pack: SoundPack, item: OnlineFilter, stats: dict) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# {OUTPUT_MARK}",
        f"# pack: {pack.name}",
        f"# source: {item.official_name}",
        f"# strictness: {item.strictness}",
        f"# version: {item.version or '-'}",
        f"# sounds: {stats['replaced']}",
        f"# generated: {stamp}",
        "",
    ]
    return "\n".join(lines) + "\n"


def _without_stamp(text: str) -> str:
    lines = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("# generated:"):
            continue
        lines.append(line)
    return "\n".join(lines)


def _is_generated(path: Path) -> bool:
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:200]
    except OSError:
        return False
    return OUTPUT_MARK in head


def _read_manifest(output_dir: Path) -> list[str]:
    path = output_dir / MANIFEST_NAME
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(files, list):
        return []
    return [str(item) for item in files if isinstance(item, str)]


def _write_manifest(output_dir: Path, files: list[str]) -> None:
    path = output_dir / MANIFEST_NAME
    payload = {"files": files, "updated": datetime.now(timezone.utc).isoformat()}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
