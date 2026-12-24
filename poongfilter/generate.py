"""온라인 필터 내용에 기존 풍필터의 사운드 링크만 다시 붙인다."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .blocks import transfer_sounds
from .local import ExistingFilter, _read_existing, scan_existing_filters
from .online import (
    OnlineFilter,
    canonical_fubgun_label,
    fubgun_label_for_name,
    is_fubgun_name,
    scan_online_filters,
)
from .paths import settings_path
from .textio import write_filter_text

MANIFEST_NAME = ".poongfilter-manifest.json"
OUTPUT_MARK = "poongfilter-generated"


@dataclass
class ScanResult:
    filters: list[OnlineFilter]
    existing: list[ExistingFilter]
    warnings: list[str]
    skipped: list[str]
    planned: list[dict] = field(default_factory=list)


@dataclass
class UpdateResult:
    written: list[str]
    unchanged: list[str]
    removed: list[str]
    copied: list[str]
    warnings: list[str]
    planned: list[dict]


def scan(online_dir: Path, existing_dirs: list[Path], sound_dir: Path | None = None) -> ScanResult:
    filters, filter_warnings = scan_online_filters(online_dir)
    existing, existing_warnings = scan_existing_filters(existing_dirs)
    if existing:
        remember_pack_templates(existing)
    sources = existing or load_pack_templates()
    if not existing and sources:
        existing_warnings = [
            warning
            for warning in existing_warnings
            if "기존 필터가 없습니다" not in warning
        ]
    planned: list[dict] = []
    skipped: list[str] = []
    warnings = filter_warnings + existing_warnings
    if not existing and sources:
        warnings.append("기존 풍필터가 없어 이전에 쓰던 사운드 묶음으로 다시 만듭니다.")

    for item in existing:
        matched = match_online(item, filters)
        if matched is None:
            skipped.append(f"{item.file_name}: 같은 엄격도의 온라인 필터가 없어 건너뜁니다.")
            continue
        planned.append(
            {
                "pack": item.pack,
                "officialName": matched.official_name,
                "strictness": matched.strictness,
                "version": matched.version,
                "sourceFile": matched.file_name,
                "existingFile": item.file_name,
                "soundFrom": item.file_name,
                "outputName": item.file_name,
                "links": item.links,
                "created": False,
            }
        )
    planned.extend(_missing_local_plans(filters, sources, planned))
    if sound_dir is not None:
        warnings.extend(_missing_sounds(existing, sound_dir, existing_dirs))
    return ScanResult(filters, existing, warnings, skipped, planned)


def _missing_local_plans(
    filters: list[OnlineFilter],
    existing: list[ExistingFilter],
    planned: list[dict],
) -> list[dict]:
    packs = _packs(existing)
    covered = {
        (item["pack"], item["officialName"])
        for item in planned
    }
    created: list[dict] = []
    for online in filters:
        label = online.strictness or online.label
        if not label:
            continue
        for pack in packs:
            if (pack, online.official_name) in covered:
                continue
            donor = _sound_donor(pack, existing)
            created.append(
                {
                    "pack": pack,
                    "officialName": online.official_name,
                    "strictness": label,
                    "version": online.version,
                    "sourceFile": online.file_name,
                    "existingFile": "",
                    "soundFrom": donor.file_name if donor else "",
                    "outputName": f"{pack} - {label}.filter",
                    "links": donor.links if donor else [],
                    "created": True,
                }
            )
            covered.add((pack, online.official_name))
    return created


def _packs(existing: list[ExistingFilter]) -> list[str]:
    packs: list[str] = []
    for item in existing:
        if item.pack and item.pack not in packs:
            packs.append(item.pack)
    return packs


def _sound_donor(pack: str, existing: list[ExistingFilter]) -> ExistingFilter | None:
    same = [item for item in existing if item.pack == pack]
    pool = same or existing
    if not pool:
        return None
    return max(pool, key=lambda item: (len(item.links), item.mtime, item.file_name))


def _fubgun_key(official_name: str, label: str) -> str:
    return fubgun_label_for_name(official_name) or canonical_fubgun_label(label)


def match_online(item: ExistingFilter, filters: list[OnlineFilter]) -> OnlineFilter | None:
    wanted_fubgun = _fubgun_key(item.source_name, item.strictness)
    if wanted_fubgun:
        for candidate in filters:
            if _fubgun_key(candidate.official_name, candidate.strictness) == wanted_fubgun:
                return candidate
        return None
    if item.source_name:
        for candidate in filters:
            if candidate.official_name.lower() == item.source_name.lower():
                return candidate
    wanted = item.strictness.lower()
    matches = [
        candidate
        for candidate in filters
        if candidate.strictness.lower() == wanted and not is_fubgun_name(candidate.official_name)
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return matches[0]
    return None


def update(
    online_dir: Path,
    existing_dirs: list[Path],
    output_dir: Path,
    sound_dir: Path | None = None,
    *,
    remove_stale: bool = False,
    progress=None,
) -> UpdateResult:
    if progress:
        progress(4, "필터를 확인하는 중")
    scanned = scan(online_dir, existing_dirs, sound_dir)
    warnings = list(scanned.warnings) + list(scanned.skipped)
    if not scanned.filters:
        warnings.append("적용할 온라인 필터가 없습니다. 게임을 한 번 실행해 필터를 받은 뒤 다시 시도하세요.")
    if not scanned.existing and not scanned.planned:
        warnings.append("사운드 링크가 있는 기존 필터가 없어 풍필터를 다시 만들 수 없습니다.")
    if not scanned.planned:
        if progress:
            progress(100, "만들 필터가 없습니다")
        return UpdateResult([], [], [], [], _unique(warnings), scanned.planned)

    output_dir.mkdir(parents=True, exist_ok=True)
    previous = _read_manifest(output_dir)
    written: list[str] = []
    unchanged: list[str] = []
    produced: list[str] = []
    donors = list(scanned.existing) or load_pack_templates()
    by_name = {item.file_name: item for item in donors}
    by_source = {item.file_name: item for item in scanned.filters}
    total = max(len(scanned.planned), 1)

    for index, plan in enumerate(scanned.planned, start=1):
        online = by_source.get(plan["sourceFile"])
        if online is None:
            continue
        donor = by_name.get(plan.get("soundFrom") or plan.get("existingFile") or "")
        name = plan["outputName"]
        if progress:
            progress(8 + int(88 * index / total), f"{name} 업데이트 중 ({index}/{total})")
        produced.append(name)
        body, stats = transfer_sounds(online.text, donor.text if donor else online.text)
        if stats["unmatched"]:
            warnings.append(
                f"{name}: 기존 사운드 블록 {stats['unmatched']}개는 새 온라인 필터에서 같은 규칙을 찾지 못했습니다."
            )
        if stats["applied"] == 0:
            warnings.append(f"{name}: 옮긴 사운드 링크가 없습니다.")
        content = _header(plan["pack"], online, stats) + body
        target = output_dir / name
        if target.is_file():
            try:
                current = target.read_text(encoding="utf-8")
            except OSError:
                current = ""
            if _without_stamp(current) == _without_stamp(content):
                unchanged.append(name)
                continue
        write_filter_text(target, content, "\r\n")
        written.append(name)

    removed: list[str] = []
    if remove_stale:
        for name in previous:
            if name in produced:
                continue
            target = output_dir / name
            if target.is_file() and _is_generated(target):
                target.unlink()
                removed.append(name)

    _write_manifest(output_dir, produced)
    if progress:
        progress(100, "풍필터 업데이트를 마쳤습니다")
    return UpdateResult(written, unchanged, removed, [], _unique(warnings), scanned.planned)


def _missing_sounds(existing: list[ExistingFilter], sound_dir: Path, extra_dirs: list[Path]) -> list[str]:
    warnings: list[str] = []
    roots = [sound_dir, *extra_dirs]
    for item in existing:
        missing = []
        for name in item.files:
            if not any((root / name).is_file() for root in roots if root):
                missing.append(name)
        if missing:
            warnings.append(f"{item.file_name}: 사운드 파일이 없습니다: {', '.join(missing)}")
    return warnings


def _header(pack: str, online: OnlineFilter, stats: dict) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# {OUTPUT_MARK}",
        f"# pack: {pack}",
        f"# source: {online.official_name}",
        f"# strictness: {online.strictness}",
        f"# filterVersion: {online.version or '-'}",
        f"# sounds: {stats['applied']}",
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
        head = path.read_text(encoding="utf-8", errors="ignore")[:240]
    except OSError:
        return False
    return OUTPUT_MARK in head or "pungfilter-generated" in head


def _read_manifest(output_dir: Path) -> list[str]:
    path = output_dir / MANIFEST_NAME
    if not path.is_file():
        path = output_dir / ".pungfilter-manifest.json"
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


def template_dir() -> Path:
    return settings_path().parent / "pack-templates"


def remember_pack_templates(existing: list[ExistingFilter]) -> None:
    folder = template_dir()
    folder.mkdir(parents=True, exist_ok=True)
    best: dict[str, ExistingFilter] = {}
    for item in existing:
        if not item.pack or not item.links:
            continue
        previous = best.get(item.pack)
        if previous is None or (len(item.links), item.mtime, item.file_name) > (
            len(previous.links),
            previous.mtime,
            previous.file_name,
        ):
            best[item.pack] = item
    packs = []
    index_path = folder / "packs.json"
    if index_path.is_file():
        try:
            saved = json.loads(index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved = []
        if isinstance(saved, list):
            packs = [str(item) for item in saved if isinstance(item, str)]
    for pack, item in best.items():
        target = folder / _template_file(pack)
        if not target.is_file() or target.read_text(encoding="utf-8") != item.text:
            target.write_text(item.text, encoding="utf-8")
        if pack not in packs:
            packs.append(pack)
    index_path.write_text(json.dumps(packs, ensure_ascii=False, indent=2), encoding="utf-8")


def load_pack_templates() -> list[ExistingFilter]:
    folder = template_dir()
    if not folder.is_dir():
        return []
    warnings: list[str] = []
    found: list[ExistingFilter] = []
    index_path = folder / "packs.json"
    names: list[str] = []
    if index_path.is_file():
        try:
            saved = json.loads(index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved = []
        if isinstance(saved, list):
            names = [str(item) for item in saved if isinstance(item, str)]
    paths = [folder / _template_file(pack) for pack in names] if names else sorted(folder.glob("*.filter"))
    for path in paths:
        if not path.is_file():
            continue
        item = _read_existing(path, warnings)
        if item is None:
            continue
        found.append(item)
    return found


def _template_file(pack: str) -> str:
    cleaned = "".join(ch if ch not in '<>:"/\\|?*' else "_" for ch in pack).strip() or "pack"
    return f"{cleaned}.filter"


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
