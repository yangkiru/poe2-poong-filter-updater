"""입력한 온라인 필터나 로컬 필터에 풍필터 소리를 붙인다."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .blocks import transfer_sounds
from .generate import _header, _sound_donor, load_pack_templates, scan
from .online import fubgun_label_for_name, looks_like_filter, parse_header, safe_filename
from .remote import DATA_URL
from .textio import read_filter_text, write_filter_text

FILTER_ID_RE = re.compile(r"^[A-Za-z0-9]{6,16}$")
FILTER_URL_RE = re.compile(
    r"poe2\.kakaogames\.com/item-filter/([A-Za-z0-9]{6,16})",
    re.IGNORECASE,
)


@dataclass
class ResolvedFilter:
    text: str
    official_name: str
    strictness: str
    version: str
    source: str
    kind: str


def apply_custom_filter(settings: dict, raw: str) -> dict:
    resolved = resolve_filter(raw, settings)
    scanned = scan(
        Path(settings["onlineDir"]),
        [Path(settings["outputDir"]), Path(settings["gameDir"]), Path(settings["soundDir"])],
        Path(settings["soundDir"]),
    )
    donors = list(scanned.existing) or load_pack_templates()
    packs = [item.pack for item in donors if item.pack]
    packs = list(dict.fromkeys(packs))
    if not packs:
        raise ValueError("소리를 가져올 풍필터가 없습니다. 풍1 - 4-VERY-STRICT.filter 같은 파일을 두세요.")

    label = safe_filename(resolved.official_name or Path(resolved.source).stem or "custom")
    output_dir = Path(settings["outputDir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    online = _as_online(resolved)
    written: list[str] = []
    warnings: list[str] = []
    results: list[dict] = []
    for pack in packs:
        donor = _sound_donor(pack, donors)
        if donor is None:
            warnings.append(f"{pack}: 소리를 가져올 풍필터가 없습니다.")
            continue
        body, stats = transfer_sounds(resolved.text, donor.text)
        content = _header(pack, online, stats) + body
        output_name = f"{pack} - {label}.filter"
        target = output_dir / output_name
        write_filter_text(target, content, "\r\n")
        written.append(output_name)
        if stats["unmatched"]:
            warnings.append(
                f"{output_name}: 기존 사운드 블록 {stats['unmatched']}개는 입력한 필터에서 같은 규칙을 찾지 못했습니다."
            )
        if stats["applied"] == 0:
            warnings.append(f"{output_name}: 옮긴 사운드 링크가 없습니다.")
        results.append(
            {
                "outputName": output_name,
                "outputPath": str(target),
                "pack": pack,
                "soundFrom": donor.file_name,
                "applied": stats["applied"],
            }
        )
    if not written:
        raise ValueError("소리를 가져올 풍필터가 없습니다. 풍1 - 4-VERY-STRICT.filter 같은 파일을 두세요.")
    return {
        "written": written,
        "officialName": resolved.official_name,
        "strictness": resolved.strictness,
        "version": resolved.version,
        "source": resolved.source,
        "kind": resolved.kind,
        "label": label,
        "filters": results,
        "warnings": warnings,
    }


def resolve_filter(raw: str, settings: dict) -> ResolvedFilter:
    text = raw.strip().strip('"')
    if not text:
        raise ValueError("적용할 필터를 입력하세요.")

    filter_id = filter_id_from_input(text)
    if filter_id:
        local = _online_file(Path(settings["onlineDir"]), filter_id)
        if local is not None:
            return local
        return fetch_online_filter(filter_id)

    path = Path(text).expanduser()
    if path.is_file():
        return _from_file(path, "local")

    found = _find_named(text, settings)
    if found is not None:
        return found
    if FILTER_ID_RE.match(text):
        local = _online_file(Path(settings["onlineDir"]), text)
        if local is not None:
            return local
        return fetch_online_filter(text)
    raise ValueError("입력한 필터를 찾지 못했습니다. 온라인 필터 이름, 필터 주소, 로컬 파일 경로를 확인하세요.")


def filter_id_from_input(text: str) -> str:
    match = FILTER_URL_RE.search(text)
    if match:
        return match.group(1)
    return ""


def fetch_online_filter(filter_id: str) -> ResolvedFilter:
    if not FILTER_ID_RE.match(filter_id):
        raise ValueError("온라인 필터 주소가 올바르지 않습니다.")
    request = urllib.request.Request(
        DATA_URL.format(filter_id=filter_id),
        headers={"Accept": "application/json", "User-Agent": "PoongFilterUpdater"},
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"온라인 필터를 받지 못했습니다: {exc}") from exc
    text = str(payload.get("filter") or "")
    if not looks_like_filter(text):
        raise ValueError("온라인 필터 내용을 읽지 못했습니다.")
    official, strictness, version = parse_header(text)
    if not official:
        official = str(payload.get("filter_name") or filter_id).strip()
    strictness = fubgun_label_for_name(official) or strictness
    return ResolvedFilter(text, official, strictness, version, filter_id, "online")


def _online_file(online_dir: Path, filter_id: str) -> ResolvedFilter | None:
    path = online_dir / filter_id
    if path.is_file():
        return _from_file(path, "online")
    return None


def _find_named(name: str, settings: dict) -> ResolvedFilter | None:
    folders = [
        (Path(settings["onlineDir"]), "online"),
        (Path(settings["outputDir"]), "local"),
        (Path(settings["gameDir"]), "local"),
        (Path(settings["soundDir"]), "local"),
    ]
    wanted = name.lower()
    for folder, kind in folders:
        if not folder.is_dir():
            continue
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if not entry.is_file():
                continue
            if entry.name.lower() == wanted or entry.stem.lower() == wanted:
                try:
                    text, _newline = read_filter_text(entry)
                except OSError:
                    continue
                if looks_like_filter(text):
                    return _from_file(entry, kind)
        for entry in entries:
            if not entry.is_file():
                continue
            try:
                text, _newline = read_filter_text(entry)
            except OSError:
                continue
            if not looks_like_filter(text):
                continue
            official, _strictness, _version = parse_header(text)
            if official.lower() == wanted:
                return _from_file(entry, kind)
    return None


def _from_file(path: Path, kind: str) -> ResolvedFilter:
    try:
        text, _newline = read_filter_text(path)
    except OSError as exc:
        raise ValueError(f"필터를 읽지 못했습니다: {exc}") from exc
    if not looks_like_filter(text):
        raise ValueError(f"{path.name}: 필터 파일이 아닙니다.")
    official, strictness, version = parse_header(text)
    if not official:
        official = path.stem
    strictness = fubgun_label_for_name(official) or strictness
    resolved_kind = "online" if kind == "online" or path.parent.name.lower() == "onlinefilters" else "local"
    return ResolvedFilter(text, official, strictness, version, str(path), resolved_kind)


def _as_online(resolved: ResolvedFilter):
    from .online import OnlineFilter

    return OnlineFilter(
        path=Path(resolved.source),
        file_name=Path(resolved.source).name,
        official_name=resolved.official_name,
        strictness=resolved.strictness,
        version=resolved.version,
        mtime=0,
        text=resolved.text,
        newline="\n",
    )
