"""필터 파일 읽기와 줄바꿈 보존."""

from __future__ import annotations

from pathlib import Path


def read_filter_text(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        text = raw.decode("utf-16")
    elif raw.startswith(b"\xef\xbb\xbf"):
        text = raw.decode("utf-8-sig")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp949")
    newline = "\r\n" if "\r\n" in text else "\n"
    return text, newline


def write_filter_text(path: Path, text: str, newline: str) -> None:
    body = text.replace("\r\n", "\n").replace("\n", newline)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(body, encoding="utf-8", newline="")
    tmp.replace(path)
