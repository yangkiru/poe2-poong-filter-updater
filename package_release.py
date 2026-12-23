"""sounds 폴더와 filters 폴더를 릴리즈용 압축 파일로 묶는다."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOUND_SUFFIXES = {".mp3", ".wav", ".ogg"}


def main() -> int:
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    sounds = _pack(ROOT / "sounds", dist / "sounds.zip", SOUND_SUFFIXES)
    filters = _pack(ROOT / "filters", dist / "filters.zip", {".filter"})
    manifest = {
        "sounds": sounds,
        "filters": filters,
    }
    (dist / "package.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"sounds.zip {sounds['count']}개 · filters.zip {filters['count']}개")
    return 0


def _pack(folder: Path, archive: Path, suffixes: set[str]) -> dict:
    files = []
    if folder.is_dir():
        files = sorted(
            path
            for path in folder.iterdir()
            if path.is_file() and path.suffix.lower() in suffixes and not path.name.startswith(".")
        )
    if archive.exists():
        archive.unlink()
    digest = hashlib.sha256()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
        for path in files:
            data = path.read_bytes()
            digest.update(path.name.encode("utf-8"))
            digest.update(data)
            zipped.writestr(path.name, data)
    return {"count": len(files), "sha256": digest.hexdigest(), "bytes": archive.stat().st_size if archive.exists() else 0}


if __name__ == "__main__":
    raise SystemExit(main())
