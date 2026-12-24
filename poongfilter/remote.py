"""카카오게임즈 필터 페이지가 보여 주는 온라인 필터를 읽고 로컬에 저장한다."""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

from .online import looks_like_filter, parse_header
from .paths import online_cache_dir
from .textio import read_filter_text

TRACKED_FILTERS = (
    ("LnlDQocB", "NeverSink-0toosoft-PoE2", "0-SOFT"),
    ("2gQ1Mofj", "NeverSink-1regular-PoE2", "1-REGULAR"),
    ("ER174xSj", "NeverSink-2semistr-PoE2", "2-SEMI-STRICT"),
    ("XjNoVxsq", "NeverSink-3strict-PoE2", "3-STRICT"),
    ("nN3jOauR", "NeverSink-4verystr-PoE2", "4-VERY-STRICT"),
    ("A2Oe47SM", "NeverSink-5uberstr-PoE2", "5-UBER-STRICT"),
    ("4pQrzmUJ", "NeverSink-6uberplu-poe2", "6-UBER-PLUS-STRICT"),
    ("rXevKLIX", "Early Mapping", "fubgun-early"),
    ("YP1pMltR", "Uber-Strict Filter", "fubgun-uber"),
    ("vpoRlpHJ", "Endgame Mapping", "fubgun-end"),
)
NEVERSINK_FILTERS = TRACKED_FILTERS

PAGE_URL = "https://poe2.kakaogames.com/item-filter/{filter_id}"
DATA_URL = "https://poe2.kakaogames.com/internal-api/item-filters/{filter_id}"


def page_url(filter_id: str) -> str:
    return PAGE_URL.format(filter_id=filter_id)


def fetch_filter_payload(filter_id: str) -> dict:
    request = urllib.request.Request(
        DATA_URL.format(filter_id=filter_id),
        headers={"Accept": "application/json", "User-Agent": "PoongFilterUpdater"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("온라인 필터 내용을 읽지 못했습니다.")
    return payload


def filter_version_from_payload(payload: dict) -> str:
    _official, _strictness, version = parse_header(str(payload.get("filter") or ""))
    if version:
        return version
    candidate = str(payload.get("version") or "").strip()
    game_version = str(payload.get("lastValidVersion") or "").strip()
    if candidate and candidate != game_version:
        return candidate
    return ""


def fetch_page_version(filter_id: str) -> dict:
    try:
        payload = fetch_filter_payload(filter_id)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        return {"version": "", "error": str(exc)}
    name = str(payload.get("filter_name") or "").strip()
    version = filter_version_from_payload(payload)
    if not version:
        return {"version": "", "filterName": name, "error": "페이지에서 filterVersion을 찾지 못했습니다."}
    return {"version": version, "filterName": name, "error": ""}


def fetch_page_versions() -> dict[str, dict]:
    with ThreadPoolExecutor(max_workers=10) as pool:
        fetched = list(pool.map(lambda item: (item[0], fetch_page_version(item[0])), TRACKED_FILTERS))
    return dict(fetched)


def compare_versions(page_version: str, local_online: str, poong_versions: list[str]) -> dict:
    downloaded = bool(local_online)
    never_sink_needed = bool(page_version) and local_online != page_version
    poong_needed = bool(page_version) and (
        not poong_versions or any(version != page_version for version in poong_versions)
    )
    return {
        "downloaded": downloaded,
        "neverSinkUpdateNeeded": never_sink_needed,
        "poongUpdateNeeded": poong_needed,
    }


MONTH_STAMP_ORIGIN = date(2022, 8, 11)


def online_filter_bytes(payload: dict) -> bytes:
    body = str(payload.get("filter") or "")
    if not looks_like_filter(body):
        raise ValueError("온라인 필터 내용을 읽지 못했습니다.")
    if body.lstrip("\ufeff").startswith("#Online Item Filter"):
        return body.encode("utf-8")
    body_bytes = body.encode("utf-8")
    name = str(payload.get("filter_name") or "").strip() or "filter"
    game_version = str(payload.get("lastValidVersion") or "").strip()
    validation = payload.get("validation")
    if not game_version and isinstance(validation, dict):
        game_version = str(validation.get("version") or "").strip()
    filter_version = filter_version_from_payload(payload)
    realm = str(payload.get("realm") or "poe2").strip() or "poe2"
    filter_type = str(payload.get("type") or "Normal").strip() or "Normal"
    updated = _header_time(str(payload.get("lastUpdated") or ""))
    stamp_day = _stamp_date(updated)
    header = "\n".join(
        [
            "#Online Item Filter",
            f"#name:{name}",
            f"#version:{game_version}",
            f"#realm:{realm}",
            "#errors:",
            f"#hash:{hashlib.md5(body_bytes).hexdigest()}",
            f"#filterVersion:{filter_version}",
            f"#filterType:{filter_type}",
            f"#lastUpdate:{updated}",
            f"#monthTimeStamp:{(stamp_day - MONTH_STAMP_ORIGIN).days}",
            "",
        ]
    )
    return header.encode("utf-8") + body_bytes


def _write_bytes(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)


def _cache_dir(cache_dir: Path | None) -> Path:
    return Path(cache_dir) if cache_dir is not None else online_cache_dir()


def sync_tracked_online_filters(online_dir: Path, progress=None, cache_dir=None) -> dict:
    online_dir.mkdir(parents=True, exist_ok=True)
    cache = _cache_dir(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    unchanged: list[str] = []
    warnings: list[str] = []
    total = len(TRACKED_FILTERS)
    for index, (filter_id, official_name, _label) in enumerate(TRACKED_FILTERS, start=1):
        if progress:
            progress(2 + int(18 * index / total), f"{official_name} 온라인 필터를 받는 중 ({index}/{total})")
        target = online_dir / filter_id
        cached = cache / filter_id
        try:
            payload = fetch_filter_payload(filter_id)
            page_version = filter_version_from_payload(payload)
            if not page_version:
                raise ValueError("페이지에서 filterVersion을 찾지 못했습니다.")
            if target.is_file() and _local_filter_version(target) == page_version:
                if (not cached.is_file()) or _local_filter_version(cached) != page_version:
                    _write_bytes(cached, target.read_bytes())
                unchanged.append(filter_id)
                continue
            if cached.is_file() and _local_filter_version(cached) == page_version:
                _write_bytes(target, cached.read_bytes())
                written.append(filter_id)
                continue
            raw = online_filter_bytes(payload)
            _write_bytes(cached, raw)
            _write_bytes(target, raw)
            written.append(filter_id)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError, ValueError, OSError) as exc:
            warnings.append(f"{official_name}: 온라인 필터를 받지 못했습니다 ({exc})")
    return {"written": written, "unchanged": unchanged, "warnings": warnings}


def remember_online_filters(online_dir: Path, cache_dir=None) -> None:
    cache = _cache_dir(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    for filter_id, _official_name, _label in TRACKED_FILTERS:
        source = online_dir / filter_id
        cached = cache / filter_id
        if source.is_file() and not cached.is_file():
            try:
                _write_bytes(cached, source.read_bytes())
            except OSError:
                continue


def restore_online_filters(online_dir: Path, cache_dir=None) -> None:
    remember_online_filters(online_dir, cache_dir)
    cache = _cache_dir(cache_dir)
    online_dir.mkdir(parents=True, exist_ok=True)
    for filter_id, _official_name, _label in TRACKED_FILTERS:
        target = online_dir / filter_id
        cached = cache / filter_id
        if not target.is_file() and cached.is_file():
            try:
                _write_bytes(target, cached.read_bytes())
            except OSError:
                continue


def recover_online_filters(online_dir: Path, cache_dir=None) -> dict:
    restore_online_filters(online_dir, cache_dir)
    missing = [filter_id for filter_id, _official_name, _label in TRACKED_FILTERS if not (online_dir / filter_id).is_file()]
    if missing:
        return sync_tracked_online_filters(online_dir, cache_dir=cache_dir)
    return {"written": [], "unchanged": [], "warnings": []}


def _local_filter_version(path: Path) -> str:
    try:
        text, _newline = read_filter_text(path)
    except OSError:
        return ""
    _official, _strictness, version = parse_header(text)
    return version


def _header_time(raw: str) -> str:
    text = raw.strip()
    if text.endswith("+0000"):
        text = text[:-5] + "Z"
    elif text.endswith("+00:00"):
        text = text[:-6] + "Z"
    if text:
        return text
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stamp_date(updated: str) -> date:
    text = updated.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return datetime.now(timezone.utc).date()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).date()