"""필터 블록을 나누고, 기존 사운드 링크를 온라인 필터에 옮긴다."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

BLOCK_START = re.compile(r"^(Show|Hide|Minimal)\b")
CUSTOM_SOUND = re.compile(
    r"^\s*(?P<cmd>CustomAlertSoundOptional|CustomAlertSound)\s+(?P<args>.+?)\s*$",
    re.IGNORECASE,
)
ANY_SOUND = re.compile(
    r"^\s*(CustomAlertSoundOptional|CustomAlertSound|PlayAlertSoundPositional|PlayAlertSound)\b",
    re.IGNORECASE,
)
ACTION = re.compile(
    r"^\s*(SetFontSize|SetTextColor|SetBorderColor|SetBackgroundColor|"
    r"PlayAlertSoundPositional|PlayAlertSound|CustomAlertSoundOptional|CustomAlertSound|"
    r"DisableDropSoundIfAlertSound|EnableDropSoundIfAlertSound|DisableDropSound|EnableDropSound|"
    r"MinimapIcon|PlayEffect)\b",
    re.IGNORECASE,
)
QUOTED = re.compile(r'"([^"]*)"')


@dataclass
class Block:
    lines: list[str]
    header: str
    conditions: tuple[str, ...]
    sounds: list[str] = field(default_factory=list)

    @property
    def header_key(self) -> str:
        return _norm(self.header)

    @property
    def condition_key(self) -> tuple[str, ...]:
        return self.conditions


@dataclass
class ParsedFilter:
    preamble: list[str]
    blocks: list[Block]
    trailing_newline: bool


def parse_filter(text: str) -> ParsedFilter:
    lines = text.replace("\r\n", "\n").split("\n")
    trailing = text.endswith("\n") or text.endswith("\r\n")
    if trailing and lines and lines[-1] == "":
        lines = lines[:-1]

    preamble: list[str] = []
    blocks: list[Block] = []
    current: list[str] | None = None

    def flush() -> None:
        if current is not None:
            blocks.append(_make_block(current))

    for line in lines:
        if BLOCK_START.match(line):
            flush()
            current = [line]
            continue
        if current is None:
            preamble.append(line)
        else:
            current.append(line)
    flush()
    return ParsedFilter(preamble, blocks, trailing)


def render_filter(parsed: ParsedFilter) -> str:
    lines = list(parsed.preamble)
    for block in parsed.blocks:
        lines.extend(block.lines)
    text = "\n".join(lines)
    if parsed.trailing_newline:
        text += "\n"
    return text


def sound_files(sound_line: str) -> list[str]:
    match = CUSTOM_SOUND.match(sound_line)
    if not match:
        return []
    quoted = QUOTED.findall(match.group("args"))
    if not quoted:
        return []
    names: list[str] = []
    for chunk in quoted[0].split(";"):
        name = chunk.strip()
        if name and name.lower() != "none":
            names.append(name)
    return names


def transfer_sounds(online_text: str, existing_text: str) -> tuple[str, dict]:
    online = parse_filter(online_text)
    existing = parse_filter(_strip_generated_header(existing_text))
    mapping, unmatched = _match_blocks(online.blocks, existing.blocks)

    applied = 0
    kept_online = 0
    used: list[str] = []
    for index, block in enumerate(online.blocks):
        source = mapping.get(index)
        if source is None or not source.sounds:
            if any(ANY_SOUND.match(line) for line in block.lines):
                kept_online += 1
            continue
        block.lines = _replace_sounds(block.lines, source.sounds)
        applied += 1
        for sound in source.sounds:
            used.extend(sound_files(sound))

    return render_filter(online), {
        "applied": applied,
        "unmatched": unmatched,
        "keptOnline": kept_online,
        "used": sorted(set(used)),
        "links": _unique([sound.strip() for block in existing.blocks for sound in block.sounds]),
    }


def _match_blocks(online: list[Block], existing: list[Block]) -> tuple[dict[int, Block], int]:
    used_existing: set[int] = set()
    mapping: dict[int, Block] = {}

    def take(predicate) -> None:
        for online_index, block in enumerate(online):
            if online_index in mapping:
                continue
            found = None
            for existing_index, candidate in enumerate(existing):
                if existing_index in used_existing:
                    continue
                if predicate(block, candidate):
                    found = existing_index
                    break
            if found is not None:
                used_existing.add(found)
                mapping[online_index] = existing[found]

    # 같은 주석 머리가 하나뿐이면 그 블록으로 맞춘다.
    header_counts: dict[str, int] = {}
    for block in existing:
        header_counts[block.header_key] = header_counts.get(block.header_key, 0) + 1
    take(lambda left, right: left.header_key == right.header_key and header_counts.get(right.header_key, 0) == 1 and bool(left.header_key))

    take(lambda left, right: left.header_key == right.header_key and left.condition_key == right.condition_key)

    condition_counts: dict[tuple[str, ...], int] = {}
    for block in existing:
        if block.condition_key:
            condition_counts[block.condition_key] = condition_counts.get(block.condition_key, 0) + 1
    take(
        lambda left, right: bool(left.condition_key)
        and left.condition_key == right.condition_key
        and condition_counts.get(right.condition_key, 0) == 1
    )

    unmatched = sum(1 for block in existing if block.sounds) - sum(
        1 for block in mapping.values() if block.sounds
    )
    return mapping, max(0, unmatched)


def _replace_sounds(lines: list[str], sounds: list[str]) -> list[str]:
    indent = _body_indent(lines)
    rewritten = [lines[0]]
    inserted = False
    for line in lines[1:]:
        if ANY_SOUND.match(line):
            if not inserted:
                rewritten.extend(indent + sound.strip() for sound in sounds)
                inserted = True
            continue
        rewritten.append(line)
    if not inserted:
        insert_at = len(rewritten)
        for index, line in enumerate(rewritten[1:], start=1):
            if ACTION.match(line):
                insert_at = index
                break
        rewritten[insert_at:insert_at] = [indent + sound.strip() for sound in sounds]
    return rewritten


def _make_block(lines: list[str]) -> Block:
    conditions: list[str] = []
    sounds: list[str] = []
    for line in lines[1:]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if CUSTOM_SOUND.match(line):
            sounds.append(stripped)
            continue
        if ACTION.match(line) or stripped == "Continue":
            continue
        conditions.append(_norm(stripped))
    return Block(lines=lines, header=lines[0], conditions=tuple(conditions), sounds=sounds)


def _body_indent(lines: list[str]) -> str:
    for line in lines[1:]:
        if line.strip():
            return line[: len(line) - len(line.lstrip(" \t"))]
    return "\t"


def _strip_generated_header(text: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or not any(mark in lines[0] for mark in ("poongfilter-generated", "pungfilter-generated")):
        return text
    end = 0
    while end < len(lines) and lines[end].startswith("#"):
        end += 1
    if end < len(lines) and lines[end].strip() == "":
        end += 1
    return "\n".join(lines[end:])


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip())


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
