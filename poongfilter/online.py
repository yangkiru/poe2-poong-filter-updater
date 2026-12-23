"""OnlineFilters 폴더의 캐시 파일을 읽는다."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .textio import read_filter_text

NAME_RE = re.compile(r"^#\s*name\s*:\s*(.+?)\s*$", re.IGNORECASE)
TYPE_RE = re.compile(r"^#\s*TYPE\s*:\s*(.+?)\s*$", re.IGNORECASE)
VERSION_RE = re.compile(r"^#?\s*VERSION\s*:\s*(.+?)\s*$")
CLIENT_VERSION_RE = re.compile(r"^#?\s*version\s*:\s*(.+?)\s*$")
FILTER_VERSION_RE = re.compile(r"^#?\s*filterVersion\s*:\s*(.+?)\s*$", re.IGNORECASE)
GAME_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+[A-Za-z]$")
FUBGUN_FILTERS = (
    ("Early Mapping", "fubgun-early"),
    ("Uber-Strict Filter", "fubgun-uber"),
    ("Endgame Mapping", "fubgun-end"),
)
FUBGUN_LABEL_BY_NAME = {name.lower(): label for name, label in FUBGUN_FILTERS}
OFFICIAL_RE = re.compile(r"\b([A-Za-z0-9][A-Za-z0-9._-]*-PoE2)\b")
STRICTNESS_IN_TYPE = re.compile(r"\b(\d+\s*-\s*[A-Z0-9-]+)\b")

NEVERSINK_STRICTNESS = {
    "0soft": "0-SOFT",
    "1regular": "1-REGULAR",
    "2semistr": "2-SEMI-STRICT",
    "2semistrict": "2-SEMI-STRICT",
    "3strict": "3-STRICT",
    "4verystr": "4-VERY-STRICT",
    "4verystrict": "4-VERY-STRICT",
    "5uberstr": "5-UBER-STRICT",
    "5uberstrict": "5-UBER-STRICT",
    "6uberplus": "6-UBER-PLUS-STRICT",
    "6uberplusstr": "6-UBER-PLUS-STRICT",
    "6uberplusstrict": "6-UBER-PLUS-STRICT",
}

SKIP_DIR_NAMES = {"onlinefilters", "screenshots", "minimap"}
WINDOWS_BAD = re.compile(r'[<>:"/\\|?*]')


@dataclass
class OnlineFilter:
    path: Path
    file_name: str
    official_name: str
    strictness: str
    version: str
    mtime: float
    text: str
    newline: str

    @property
    def label(self) -> str:
        return self.strictness or self.official_name


def looks_like_filter(text: str) -> bool:
    for line in text.splitlines()[:80]:
        stripped = line.strip()
        if stripped in {"Show", "Hide", "Minimal"} or stripped.startswith(("Show ", "Hide ", "Minimal ")):
            return True
        if NAME_RE.match(stripped) or TYPE_RE.match(stripped):
            return True
    return False


def parse_header(text: str) -> tuple[str, str, str]:
    official = ""
    strictness = ""
    version = ""
    header_version = ""
    client_version = ""
    for index, line in enumerate(text.splitlines()):
        stripped = line.strip().lstrip("\ufeff")
        match = FILTER_VERSION_RE.match(stripped)
        if match and not version:
            version = match.group(1).strip()
        if index >= 80:
            continue
        if not official:
            match = NAME_RE.match(stripped)
            if match:
                official = match.group(1).strip().strip('"')
        if not header_version:
            match = VERSION_RE.match(stripped)
            if match:
                header_version = match.group(1).strip()
        if not client_version:
            match = CLIENT_VERSION_RE.match(stripped)
            if match:
                client_version = match.group(1).strip()
        if not strictness:
            match = TYPE_RE.match(stripped)
            if match:
                strictness = _clean_strictness(match.group(1))
        if not official:
            match = OFFICIAL_RE.search(stripped)
            if match and "version" not in stripped.lower():
                official = match.group(1)
    if not version and header_version and header_version != client_version:
        version = header_version
    if not version and client_version and not GAME_VERSION_RE.match(client_version):
        version = client_version
    fubgun_label = fubgun_label_for_name(official)
    if fubgun_label:
        strictness = fubgun_label
    elif not strictness and official:
        strictness = strictness_from_name(official)
    if not strictness:
        strictness = official or "filter"
    return official, strictness, version


def fubgun_label_for_name(name: str) -> str:
    return FUBGUN_LABEL_BY_NAME.get(name.strip().lower(), "")


def is_fubgun_name(name: str) -> bool:
    return bool(fubgun_label_for_name(name))


def canonical_fubgun_label(label: str) -> str:
    lowered = label.strip().lower().replace("fubgub-", "fubgun-")
    return lowered if lowered in {item[1] for item in FUBGUN_FILTERS} else ""


def _clean_strictness(value: str) -> str:
    value = value.strip()
    match = STRICTNESS_IN_TYPE.search(value.upper().replace(" ", ""))
    if match:
        return match.group(1)
    return re.sub(r"\s+", "-", value)


def strictness_from_name(name: str) -> str:
    lowered = name.lower()
    match = re.search(r"neversink-([0-9][a-z]+)-poe2", lowered)
    if match:
        token = match.group(1)
        if token in NEVERSINK_STRICTNESS:
            return NEVERSINK_STRICTNESS[token]
    match = STRICTNESS_IN_TYPE.search(name.upper())
    if match:
        return match.group(1).replace(" ", "")
    return ""


def safe_filename(name: str) -> str:
    cleaned = WINDOWS_BAD.sub("_", name).strip(" .")
    return cleaned or "filter"


def scan_online_filters(online_dir: Path) -> tuple[list[OnlineFilter], list[str]]:
    warnings: list[str] = []
    if not online_dir.is_dir():
        return [], [f"온라인 필터 폴더가 없습니다: {online_dir}"]

    found: list[OnlineFilter] = []
    try:
        entries = sorted(online_dir.iterdir(), key=lambda item: item.name.lower())
    except OSError as exc:
        return [], [f"온라인 필터 폴더를 읽지 못했습니다: {exc}"]

    for entry in entries:
        if entry.is_dir():
            continue
        if entry.suffix.lower() in {".ini", ".txt", ".jpg", ".png", ".mp3", ".wav", ".ogg"}:
            continue
        try:
            text, newline = read_filter_text(entry)
        except OSError as exc:
            warnings.append(f"{entry.name}: 읽기 실패 ({exc})")
            continue
        if not looks_like_filter(text):
            continue
        official, strictness, version = parse_header(text)
        if not official:
            official = entry.name
            warnings.append(f"{entry.name}: 내부 정식 명칭을 찾지 못해 파일 이름을 사용합니다.")
        found.append(
            OnlineFilter(
                path=entry,
                file_name=entry.name,
                official_name=official,
                strictness=strictness,
                version=version,
                mtime=entry.stat().st_mtime,
                text=text,
                newline=newline,
            )
        )

    # 같은 정식 명칭이 여러 개면 가장 최근에 받은 파일만 남긴다.
    latest: dict[str, OnlineFilter] = {}
    for item in found:
        key = item.official_name.lower()
        previous = latest.get(key)
        if previous is None or item.mtime >= previous.mtime:
            if previous is not None:
                warnings.append(
                    f"{item.official_name}: 같은 이름의 온라인 필터가 여러 개라 최근 파일만 사용합니다."
                )
            latest[key] = item
    ordered = sorted(latest.values(), key=lambda item: (_strictness_order(item.strictness), item.official_name.lower()))
    return ordered, warnings


def _strictness_order(label: str) -> tuple[int, str]:
    match = re.match(r"(\d+)", label)
    if match:
        return int(match.group(1)), label
    return 99, label
