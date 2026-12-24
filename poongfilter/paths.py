"""게임 폴더와 설정 파일 경로."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_DIR_NAME = "PoongFilterUpdater"
LEGACY_APP_DIR_NAME = "PungFilterUpdater"
SETTINGS_NAME = "settings.json"


def _settings_root() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def settings_path() -> Path:
    return _settings_root() / APP_DIR_NAME / SETTINGS_NAME


def online_cache_dir() -> Path:
    return settings_path().parent / "online-filters"


def documents_candidates() -> list[Path]:
    home = Path.home()
    found: list[Path] = []

    def add(path: Path | None) -> None:
        if path is None:
            return
        resolved = path.expanduser()
        if resolved not in found:
            found.append(resolved)

    if os.name == "nt":
        add(_windows_documents())
    add(home / "Documents")
    add(home / "문서")
    onedrive = os.environ.get("OneDrive") or os.environ.get("OneDriveConsumer")
    if onedrive:
        add(Path(onedrive) / "Documents")
        add(Path(onedrive) / "문서")
    add(home / "OneDrive" / "Documents")
    add(home / "OneDrive" / "문서")
    return found


def _windows_documents() -> Path | None:
    try:
        import winreg
    except ImportError:
        return None
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "Personal")
    except OSError:
        return None
    expanded = os.path.expandvars(str(value))
    return Path(expanded) if expanded else None


def default_game_dir() -> Path:
    candidates = [docs / "My Games" / "Path of Exile 2" for docs in documents_candidates()]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    if candidates:
        return candidates[0]
    return Path.home() / "Documents" / "My Games" / "Path of Exile 2"


def default_paths() -> dict[str, str]:
    game = default_game_dir()
    return {
        "gameDir": str(game),
        "onlineDir": str(game / "OnlineFilters"),
        "soundDir": str(game),
        "outputDir": str(game),
    }


def normalize_game_dir(path: Path) -> Path:
    """OnlineFilters를 고르면 그 상위 게임 폴더로 올린다."""
    if path.name.lower() == "onlinefilters":
        return path.parent
    return path


def load_settings() -> dict:
    path = settings_path()
    if not path.is_file():
        legacy = _settings_root() / LEGACY_APP_DIR_NAME / SETTINGS_NAME
        if legacy.is_file():
            path = legacy
    data: dict = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, json.JSONDecodeError):
            data = {}
    defaults = default_paths()
    merged = {
        "gameDir": data.get("gameDir") or defaults["gameDir"],
        "onlineDir": data.get("onlineDir") or defaults["onlineDir"],
        "soundDir": data.get("soundDir") or defaults["soundDir"],
        "outputDir": data.get("outputDir") or defaults["outputDir"],
        "autoUpdateOnLaunch": False,
        "watchOnlineFilters": False,
        "removeStale": bool(data.get("removeStale", True)),
        "volumeFallback": int(data.get("volumeFallback", 300)),
    }
    return merged


def save_settings(data: dict) -> dict:
    current = load_settings()
    for key in ("gameDir", "onlineDir", "soundDir", "outputDir"):
        if key in data and isinstance(data[key], str):
            current[key] = data[key].strip()
    if "removeStale" in data:
        current["removeStale"] = bool(data["removeStale"])
    current["autoUpdateOnLaunch"] = False
    current["watchOnlineFilters"] = False
    if "volumeFallback" in data:
        try:
            current["volumeFallback"] = max(0, min(300, int(data["volumeFallback"])))
        except (TypeError, ValueError):
            pass
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


def static_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
        for candidate in (base / "static", base / "poongfilter" / "static"):
            if candidate.is_dir():
                return candidate
    return Path(__file__).resolve().parent / "static"
