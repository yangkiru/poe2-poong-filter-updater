"""로컬 필터의 규칙에 새 사운드 파일을 연결한다."""

from __future__ import annotations

import shutil
from pathlib import Path

from .blocks import _replace_sounds, parse_filter, render_filter
from .textio import read_filter_text, write_filter_text

SOUND_SUFFIXES = {".mp3", ".wav", ".ogg"}


def list_filter_blocks(raw: str) -> dict:
    path = _local_filter(raw)
    text, _newline = read_filter_text(path)
    parsed = parse_filter(text)
    blocks = []
    for index, block in enumerate(parsed.blocks):
        blocks.append(
            {
                "index": index,
                "header": block.header.strip(),
                "sound": block.sounds[0] if block.sounds else "",
            }
        )
    return {"path": str(path), "fileName": path.name, "blocks": blocks}


def connect_sound(settings: dict, raw_filter: str, block_index: int, raw_sound: str, volume: int) -> dict:
    path = _local_filter(raw_filter)
    sound = Path(raw_sound.strip().strip('"')).expanduser()
    if not sound.is_file():
        raise ValueError("소리 파일을 찾지 못했습니다.")
    if sound.suffix.lower() not in SOUND_SUFFIXES:
        raise ValueError("mp3, wav, ogg 파일만 연결할 수 있습니다.")
    if volume < 0 or volume > 300:
        raise ValueError("볼륨은 0부터 300까지입니다.")

    text, newline = read_filter_text(path)
    parsed = parse_filter(text)
    if block_index < 0 or block_index >= len(parsed.blocks):
        raise ValueError("연결할 규칙을 선택하세요.")

    output_dir = Path(settings["outputDir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    target_sound = output_dir / sound.name
    copied = False
    if sound.resolve() != target_sound.resolve():
        if not target_sound.exists():
            shutil.copy2(sound, target_sound)
            copied = True

    line = f'CustomAlertSound "{sound.name}" {volume}'
    block = parsed.blocks[block_index]
    block.lines = _replace_sounds(block.lines, [line])
    block.sounds = [line]
    write_filter_text(path, render_filter(parsed), newline or "\r\n")
    return {
        "fileName": path.name,
        "path": str(path),
        "header": block.header.strip(),
        "sound": line,
        "soundFile": sound.name,
        "copied": copied,
        "soundPath": str(target_sound if target_sound.exists() else sound),
    }


def _local_filter(raw: str) -> Path:
    text = raw.strip().strip('"')
    if not text:
        raise ValueError("소리를 연결할 로컬 필터를 입력하세요.")
    path = Path(text).expanduser()
    if not path.is_file():
        raise ValueError("로컬 필터 파일을 찾지 못했습니다. 찾아보기로 .filter 파일을 고르세요.")
    if path.suffix.lower() != ".filter":
        raise ValueError("소리를 연결할 파일은 .filter 여야 합니다.")
    return path
