"""카카오게임즈 필터 페이지가 보여 주는 네버싱크 버전을 읽는다."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .online import parse_header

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


def fetch_page_version(filter_id: str) -> dict:
    request = urllib.request.Request(
        DATA_URL.format(filter_id=filter_id),
        headers={"Accept": "application/json", "User-Agent": "PoongFilterUpdater"},
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        return {"version": "", "error": str(exc)}
    name = str(payload.get("filter_name") or "").strip()
    _official, _strictness, version = parse_header(str(payload.get("filter") or ""))
    if not version:
        candidate = str(payload.get("version") or "").strip()
        game_version = str(payload.get("lastValidVersion") or "").strip()
        if candidate and candidate != game_version:
            version = candidate
    if not version:
        return {"version": "", "filterName": name, "error": "페이지에서 filterVersion을 찾지 못했습니다."}
    return {"version": version, "filterName": name, "error": ""}


def fetch_page_versions() -> dict[str, dict]:
    with ThreadPoolExecutor(max_workers=10) as pool:
        fetched = list(pool.map(lambda item: (item[0], fetch_page_version(item[0])), TRACKED_FILTERS))
    return dict(fetched)


def compare_versions(page_version: str, local_online: str, poong_versions: list[str]) -> dict:
    downloaded = bool(local_online)
    never_sink_needed = downloaded and bool(page_version) and local_online != page_version
    poong_needed = downloaded and bool(page_version) and (
        not poong_versions or any(version != page_version for version in poong_versions)
    )
    return {
        "downloaded": downloaded,
        "neverSinkUpdateNeeded": never_sink_needed,
        "poongUpdateNeeded": poong_needed,
    }
