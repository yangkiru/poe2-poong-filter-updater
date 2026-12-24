"""로컬 전용 풍필터 업데이터 서버."""

from __future__ import annotations

import json
import mimetypes
import os
import string
import subprocess
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__
from .custom import apply_custom_filter
from .generate import scan, update
from .launcher import can_hand_off, start_launcher
from .release import apply_package_update, package_state, restore_missing_assets
from .sounds import connect_sound, list_filter_blocks
from .paths import default_paths, load_settings, normalize_game_dir, save_settings, static_dir
from .remote import (
    TRACKED_FILTERS,
    compare_versions,
    fetch_page_versions,
    page_url,
    recover_online_filters,
    restore_online_filters,
    sync_tracked_online_filters,
)

STATIC_DIR = static_dir()
MAX_BODY = 64_000


class AppState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.settings = load_settings()
        self.last_scan: dict | None = None
        self.last_update: dict | None = None
        self.last_error = ""
        self.progress = {"active": False, "percent": 0, "label": ""}
        self.httpd: ThreadingHTTPServer | None = None
        self.restart = False
        self.pending_exe = ""
        self.host = "127.0.0.1"
        self.port = 43147
        self.launcher = False


STATE = AppState()


def _iso(timestamp: float | None) -> str:
    if not timestamp:
        return ""
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def _latest(values: list[float]) -> str:
    return _iso(max(values)) if values else ""


def public_scan(settings: dict) -> dict:
    restore_online_filters(Path(settings["onlineDir"]))
    result = scan(
        Path(settings["onlineDir"]),
        [Path(settings["outputDir"]), Path(settings["gameDir"]), Path(settings["soundDir"])],
        Path(settings["soundDir"]),
    )
    return {
        "filters": [
            {
                "fileName": item.file_name,
                "officialName": item.official_name,
                "strictness": item.strictness,
                "version": item.version,
                "updatedAt": _iso(item.mtime),
            }
            for item in result.filters
        ],
        "existing": [
            {
                "fileName": item.file_name,
                "pack": item.pack,
                "strictness": item.strictness,
                "links": item.links,
                "files": item.files,
                "version": item.version,
                "sourceName": item.source_name,
                "updatedAt": _iso(item.mtime),
            }
            for item in result.existing
        ],
        "dates": {
            "onlineUpdatedAt": _latest([item.mtime for item in result.filters]),
            "poongUpdatedAt": _latest([item.mtime for item in result.existing]),
        },
        "planned": result.planned,
        "warnings": result.warnings,
        "skipped": result.skipped,
        "paths": {
            "onlineExists": Path(settings["onlineDir"]).is_dir(),
            "soundExists": Path(settings["soundDir"]).is_dir(),
            "outputExists": Path(settings["outputDir"]).is_dir(),
            "gameExists": Path(settings["gameDir"]).is_dir(),
        },
    }


def neversink_status(settings: dict) -> dict:
    restore_online_filters(Path(settings["onlineDir"]))
    scanned = scan(
        Path(settings["onlineDir"]),
        [Path(settings["outputDir"]), Path(settings["gameDir"]), Path(settings["soundDir"])],
        Path(settings["soundDir"]),
    )
    pages = fetch_page_versions()
    online_by_name = {item.official_name: item for item in scanned.filters}
    online_by_strictness = {item.strictness: item for item in scanned.filters if item.strictness}
    filters = []
    never_sink_needed = False
    poong_needed = False
    downloaded_count = 0
    for filter_id, official_name, label in TRACKED_FILTERS:
        page = pages.get(filter_id) or {"version": "", "error": "페이지 버전을 읽지 못했습니다."}
        online = online_by_name.get(official_name) or online_by_strictness.get(label)
        local_online = online.version if online else ""
        poong_versions = []
        for item in scanned.existing:
            if item.source_name == official_name or item.strictness == label:
                if item.version and item.version not in poong_versions:
                    poong_versions.append(item.version)
        compared = compare_versions(page.get("version") or "", local_online, poong_versions)
        if page.get("error"):
            compared = {
                "downloaded": bool(local_online),
                "neverSinkUpdateNeeded": False,
                "poongUpdateNeeded": False,
            }
        if compared["downloaded"]:
            downloaded_count += 1
        never_sink_needed = never_sink_needed or compared["neverSinkUpdateNeeded"]
        poong_needed = poong_needed or compared["poongUpdateNeeded"]
        filters.append(
            {
                "id": filter_id,
                "officialName": official_name,
                "label": label,
                "url": page_url(filter_id),
                "onlineVersion": page.get("version") or "",
                "localOnlineVersion": local_online,
                "localPoongVersions": poong_versions,
                "error": page.get("error") or "",
                **compared,
            }
        )
    return {
        "filters": filters,
        "downloadedCount": downloaded_count,
        "neverSinkUpdateNeeded": never_sink_needed,
        "poongUpdateNeeded": poong_needed,
    }


def open_folder(raw: str) -> None:
    path = Path(raw).expanduser()
    if not path.is_dir():
        raise ValueError("폴더를 찾지 못했습니다.")
    if os.name == "nt":
        os.startfile(path)  # noqa: S606 - 사용자가 지정한 로컬 폴더만 연다
        return
    subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def set_progress(percent: int, label: str, active: bool = True) -> None:
    with STATE.lock:
        STATE.progress = {"active": active, "percent": percent, "label": label}


def run_update(settings: dict) -> dict:
    copied: list[str] = []
    restore_warning = ""
    set_progress(1, "온라인 필터를 받는 중")
    synced = sync_tracked_online_filters(
        Path(settings["onlineDir"]),
        progress=lambda percent, label: set_progress(percent, label),
    )
    if not synced.get("written") and not synced.get("unchanged"):
        detail = (synced.get("warnings") or ["온라인 필터를 받지 못했습니다."])[0]
        raise RuntimeError(detail)
    try:
        restored = restore_missing_assets(
            settings,
            progress=lambda percent, label: set_progress(20 + int(percent * 0.15), label),
        )
        copied = list(restored.get("sounds") or [])
    except Exception as exc:  # noqa: BLE001
        sound_dir = Path(settings["soundDir"])
        has_sound = sound_dir.is_dir() and any(
            path.is_file() and path.suffix.lower() in {".mp3", ".wav", ".ogg"}
            for path in sound_dir.iterdir()
        )
        if not has_sound:
            raise
        restore_warning = f"사운드를 다시 받지 못했습니다: {exc}"
    result = update(
        Path(settings["onlineDir"]),
        [Path(settings["outputDir"]), Path(settings["gameDir"]), Path(settings["soundDir"])],
        Path(settings["outputDir"]),
        Path(settings["soundDir"]),
        remove_stale=False,
        progress=lambda percent, label: set_progress(35 + int(percent * 0.65), label),
    )
    warnings = list(synced.get("warnings") or []) + list(result.warnings)
    if restore_warning:
        warnings.append(restore_warning)
    return {
        "written": result.written,
        "unchanged": result.unchanged,
        "removed": result.removed,
        "copied": copied or result.copied,
        "warnings": warnings,
        "planned": result.planned,
        "onlineWritten": list(synced.get("written") or []),
        "onlineUnchanged": list(synced.get("unchanged") or []),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "PoongFilter/1.0"

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/index.html"}:
            self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
            return
        if parsed.path.startswith("/static/"):
            name = parsed.path[len("/static/") :]
            if "/" in name or "\\" in name or name.startswith("."):
                self._send_json(400, {"error": "잘못된 경로입니다."})
                return
            target = STATIC_DIR / name
            if not target.is_file():
                self._send_json(404, {"error": "파일을 찾을 수 없습니다."})
                return
            mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if target.suffix == ".js":
                mime = "text/javascript; charset=utf-8"
            elif target.suffix == ".css":
                mime = "text/css; charset=utf-8"
            self._send_file(target, mime)
            return
        if parsed.path == "/favicon.ico":
            self._send_file(STATIC_DIR / "icon.ico", "image/x-icon")
            return
        if parsed.path == "/api/versions":
            with STATE.lock:
                settings = dict(STATE.settings)
            try:
                payload = neversink_status(settings)
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": f"버전을 확인하지 못했습니다: {exc}"})
                return
            self._send_json(200, payload)
            return
        if parsed.path == "/api/state":
            with STATE.lock:
                settings = dict(STATE.settings)
                last_update = STATE.last_update
                last_error = STATE.last_error
            try:
                recover_online_filters(Path(settings["onlineDir"]))
                scanned = public_scan(settings)
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": f"검사에 실패했습니다: {exc}"})
                return
            self._send_json(
                200,
                {
                    "settings": settings,
                    "defaults": default_paths(),
                    "scan": scanned,
                    "lastUpdate": last_update,
                    "lastError": last_error,
                },
            )
            return
        if parsed.path == "/api/progress":
            with STATE.lock:
                payload = dict(STATE.progress)
            self._send_json(200, payload)
            return
        if parsed.path == "/api/session":
            self._send_json(
                200,
                {"mode": "launcher" if STATE.launcher else "app", "version": __version__},
            )
            return
        if parsed.path == "/api/package":
            try:
                payload = package_state(load_settings())
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": f"프로그램 업데이트를 확인하지 못했습니다: {exc}"})
                return
            self._send_json(200, payload)
            return
        if parsed.path == "/api/browse":
            query = parse_qs(parsed.query)
            raw = (query.get("path") or [""])[0]
            include_files = (query.get("files") or [""])[0] == "1"
            include_sounds = (query.get("sounds") or [""])[0] == "1"
            self._send_json(200, browse(raw, include_files, include_sounds))
            return
        self._send_json(404, {"error": "없는 주소입니다."})

    def do_POST(self) -> None:  # noqa: N802
        if not self._write_allowed():
            self._send_json(403, {"error": "다른 사이트에서 온 요청은 받지 않습니다."})
            return
        parsed = urlparse(self.path)
        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        if parsed.path == "/api/settings":
            settings = save_settings(body if isinstance(body, dict) else {})
            with STATE.lock:
                STATE.settings = settings
            self._send_json(200, {"settings": settings, "scan": public_scan(settings)})
            return

        if parsed.path == "/api/rebase":
            game = str((body or {}).get("gameDir") or "").strip()
            if not game:
                self._send_json(400, {"error": "게임 폴더를 입력하세요."})
                return
            folder = normalize_game_dir(Path(game))
            settings = save_settings(
                {
                    "gameDir": str(folder),
                    "onlineDir": str(folder / "OnlineFilters"),
                    "soundDir": str(folder),
                    "outputDir": str(folder),
                }
            )
            with STATE.lock:
                STATE.settings = settings
            self._send_json(200, {"settings": settings, "scan": public_scan(settings)})
            return

        if parsed.path == "/api/open-folder":
            raw = str((body or {}).get("path") or "").strip()
            if not raw:
                self._send_json(400, {"error": "열 폴더를 입력하세요."})
                return
            try:
                open_folder(raw)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except OSError as exc:
                self._send_json(500, {"error": f"폴더를 열지 못했습니다: {exc}"})
                return
            self._send_json(200, {"ok": True})
            return

        if parsed.path == "/api/filter-blocks":
            try:
                payload = list_filter_blocks(str((body or {}).get("filter") or ""))
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except OSError as exc:
                self._send_json(400, {"error": f"필터를 읽지 못했습니다: {exc}"})
                return
            self._send_json(200, payload)
            return

        if parsed.path == "/api/connect-sound":
            with STATE.lock:
                settings = dict(STATE.settings)
            try:
                volume = int((body or {}).get("volume"))
            except (TypeError, ValueError):
                self._send_json(400, {"error": "볼륨은 숫자로 입력하세요."})
                return
            try:
                payload = connect_sound(
                    settings,
                    str((body or {}).get("filter") or ""),
                    int((body or {}).get("blockIndex")),
                    str((body or {}).get("sound") or ""),
                    volume,
                )
            except (TypeError, ValueError) as exc:
                self._send_json(400, {"error": str(exc) if str(exc) else "연결할 규칙을 선택하세요."})
                return
            except OSError as exc:
                self._send_json(500, {"error": f"소리를 연결하지 못했습니다: {exc}"})
                return
            self._send_json(200, {"connected": payload})
            return

        if parsed.path == "/api/custom-apply":
            with STATE.lock:
                settings = dict(STATE.settings)
            try:
                payload = apply_custom_filter(
                    settings,
                    str((body or {}).get("filter") or ""),
                )
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": f"커스텀 필터를 만들지 못했습니다: {exc}"})
                return
            with STATE.lock:
                scanned = public_scan(settings)
            self._send_json(200, {"custom": payload, "scan": scanned, "settings": settings})
            return

        if parsed.path == "/api/update":
            with STATE.lock:
                settings = dict(STATE.settings)
            set_progress(1, "풍필터 업데이트를 시작합니다")
            try:
                payload = run_update(settings)
            except Exception as exc:  # noqa: BLE001
                set_progress(0, "업데이트에 실패했습니다", False)
                self._send_json(500, {"error": f"업데이트에 실패했습니다: {exc}"})
                return
            with STATE.lock:
                STATE.last_update = payload
                STATE.last_error = ""
                scanned = public_scan(settings)
            set_progress(100, "풍필터 업데이트를 마쳤습니다", False)
            self._send_json(200, {"update": payload, "scan": scanned, "settings": settings})
            return

        if parsed.path == "/api/package-update":
            with STATE.lock:
                settings = dict(STATE.settings)
            set_progress(1, "프로그램 업데이트를 시작합니다")
            try:
                payload = apply_package_update(
                    settings,
                    progress=lambda percent, label: set_progress(percent, label),
                )
            except Exception as exc:  # noqa: BLE001
                set_progress(0, "프로그램 업데이트에 실패했습니다", False)
                self._send_json(500, {"error": f"프로그램 업데이트에 실패했습니다: {exc}"})
                return
            with STATE.lock:
                scanned = public_scan(settings)
                if payload.get("restart") and payload.get("exe"):
                    STATE.pending_exe = str(payload["exe"])
                else:
                    payload["restart"] = False
            set_progress(100, "프로그램 업데이트를 마쳤습니다", False)
            self._send_json(200, {"package": payload, "scan": scanned, "settings": settings})
            return

        if parsed.path == "/api/launcher-update":
            if not can_hand_off():
                self._send_json(400, {"error": "실행 파일에서만 프로그램 업데이트를 할 수 있습니다."})
                return
            include_filters = bool((body or {}).get("includeFilters"))
            with STATE.lock:
                host = STATE.host
                port = STATE.port
            try:
                start_launcher(host, port, include_filters)
            except Exception:  # noqa: BLE001
                self._send_json(500, {"error": "런처를 켜지 못했습니다"})
                return
            self._send_json(200, {"launcher": True})
            try:
                self.wfile.flush()
            except OSError:
                pass
            threading.Thread(target=_restart_after_reply, daemon=True).start()
            return

        self._send_json(404, {"error": "없는 주소입니다."})

    def _write_allowed(self) -> bool:
        site = self.headers.get("Sec-Fetch-Site")
        if site and site not in {"same-origin", "none"}:
            return False
        return True

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or "0")
        if length < 0 or length > MAX_BODY:
            raise ValueError("요청이 너무 큽니다.")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("JSON을 읽지 못했습니다.") from exc
        if not isinstance(data, dict):
            raise ValueError("요청 형식이 올바르지 않습니다.")
        return data

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_file(self, path: Path, mime: str) -> None:
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)


def browse(raw: str, include_files: bool = False, include_sounds: bool = False) -> dict:
    if not raw:
        return {"path": "", "parent": "", "dirs": _roots(), "files": [], "exists": True}
    path = Path(raw).expanduser()
    if path.is_file():
        path = path.parent
    exists = path.is_dir()
    current = path if exists else path.parent
    if not current.is_dir():
        current = Path.home()
    dirs = []
    files = []
    try:
        for entry in sorted(current.iterdir(), key=lambda item: item.name.lower()):
            if entry.is_dir() and not entry.name.startswith("."):
                dirs.append(entry.name)
            elif include_sounds and entry.is_file() and entry.suffix.lower() in {".mp3", ".wav", ".ogg"}:
                files.append(entry.name)
            elif include_files and entry.is_file() and (
                entry.suffix.lower() == ".filter" or entry.suffix == ""
            ):
                files.append(entry.name)
    except OSError:
        dirs = []
        files = []
    parent = str(current.parent) if current.parent != current else ""
    return {
        "path": str(current),
        "parent": parent,
        "dirs": dirs,
        "files": files,
        "exists": exists,
        "requested": str(path),
    }


def _roots() -> list[str]:
    if os.name == "nt":
        roots = []
        for letter in string.ascii_uppercase:
            drive = Path(f"{letter}:\\")
            if drive.exists():
                roots.append(str(drive))
        return roots or [str(Path.home())]
    return [str(Path.home()), "/"]


def _restart_after_reply() -> None:
    import time

    time.sleep(1.5)
    httpd = STATE.httpd
    if httpd is not None:
        try:
            httpd.shutdown()
        except Exception:
            pass
    time.sleep(0.6)
    os._exit(0)


class UpdaterServer(ThreadingHTTPServer):
    daemon_threads = True


def _restore_online_filters_loop() -> None:
    while True:
        try:
            time.sleep(4)
            with STATE.lock:
                online_dir = Path(STATE.settings["onlineDir"])
            restore_online_filters(online_dir)
        except Exception:
            continue


def serve(host: str, port: int) -> ThreadingHTTPServer:
    STATE.settings = load_settings()
    STATE.host = host
    STATE.port = port
    try:
        restore_online_filters(Path(STATE.settings["onlineDir"]))
    except Exception:
        pass
    threading.Thread(target=_restore_online_filters_loop, daemon=True).start()
    httpd = UpdaterServer((host, port), Handler)
    STATE.httpd = httpd
    return httpd
