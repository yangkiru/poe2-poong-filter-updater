"""GitHub 최신 릴리즈의 업데이터와 사운드를 확인하고 받는다."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from .paths import settings_path

GITHUB_OWNER = "yangkiru"
GITHUB_REPO = "poe2-poong-filter-updater"
RELEASE_API = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
README_RAW = f"https://raw.githubusercontent.com/{GITHUB_OWNER}/{GITHUB_REPO}/main/README.md"
EXE_NAME = "PoongFilterUpdater.exe"
SOUNDS_NAME = "sounds.zip"
FILTERS_NAME = "filters.zip"
PACKAGE_NAME = ".poong-package.json"
SOUND_SUFFIXES = {".mp3", ".wav", ".ogg"}
MAX_DOWNLOAD = 500 * 1024 * 1024
ALLOWED_HOSTS = {
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "raw.githubusercontent.com",
}
AUTHOR_LINK_PREFIX = "게시글 링크:"
RELEASE_PAGE = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
_CACHE_LOCK = threading.Lock()
_CACHE: dict = {"at": 0.0, "release": None, "link": ""}


def version_key(value: str) -> tuple[int, ...]:
    text = (value or "").strip().lstrip("vV")
    parts: list[int] = []
    for chunk in text.replace("-", ".").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts or [0])


def is_newer(remote: str, local: str) -> bool:
    if not remote:
        return False
    return version_key(remote) > version_key(local)


def parse_author_link(readme: str) -> str:
    for line in readme.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if not stripped.startswith(AUTHOR_LINK_PREFIX):
            continue
        value = stripped[len(AUTHOR_LINK_PREFIX) :].strip()
        if value.startswith("<") and value.endswith(">"):
            value = value[1:-1].strip()
        if value.startswith("[") and "](" in value and value.endswith(")"):
            value = value[value.rfind("(") + 1 : -1].strip()
        if value.startswith("http://") or value.startswith("https://"):
            return value
        return ""
    return ""


def fetch_author_link() -> str:
    try:
        text = _read_text(README_RAW, limit=200_000)
    except (OSError, ValueError, urllib.error.URLError, TimeoutError):
        return ""
    return parse_author_link(text)


def fetch_latest_release() -> dict:
    try:
        return _fetch_release_api()
    except urllib.error.HTTPError as exc:
        if exc.code not in {403, 429}:
            raise
        return _fetch_release_page()


def _fetch_release_api() -> dict:
    payload = json.loads(_read_text(RELEASE_API, limit=1_000_000))
    if not isinstance(payload, dict):
        raise ValueError("릴리즈 정보를 읽지 못했습니다.")
    tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
    assets = []
    for item in payload.get("assets") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        url = str(item.get("browser_download_url") or "")
        if not name or not url:
            continue
        assets.append(
            {
                "name": name,
                "url": url,
                "size": int(item.get("size") or 0),
                "digest": str(item.get("digest") or ""),
            }
        )
    return {
        "tag": tag,
        "name": str(payload.get("name") or tag),
        "publishedAt": str(payload.get("published_at") or ""),
        "assets": assets,
        "htmlUrl": str(payload.get("html_url") or ""),
    }


def package_state(settings: dict | None = None) -> dict:
    release = None
    error = ""
    author_link = ""
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _CACHE["release"] if now - float(_CACHE["at"]) < 60 else None
        cached_link = str(_CACHE["link"] or "")
    try:
        release = cached or fetch_latest_release()
    except (OSError, ValueError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        error = f"최신 릴리즈를 확인하지 못했습니다: {exc}"
    author_link = cached_link if cached else fetch_author_link()
    if release and not error:
        with _CACHE_LOCK:
            _CACHE["at"] = now
            _CACHE["release"] = release
            _CACHE["link"] = author_link
    installed = read_installed()
    assets = {item["name"]: item for item in (release or {}).get("assets") or []}
    latest = (release or {}).get("tag") or ""
    program_update = is_newer(latest, __version__)
    local_ahead = bool(latest) and version_key(__version__) > version_key(latest)
    sound_asset = assets.get(SOUNDS_NAME)
    filter_asset = assets.get(FILTERS_NAME)
    settings = settings or {}
    sound_dir = Path(str(settings.get("soundDir") or ""))
    output_dir = Path(str(settings.get("outputDir") or ""))
    sound_update = _asset_update_needed(sound_asset, installed, "soundsDigest", "soundFiles", sound_dir, SOUND_SUFFIXES)
    filter_update = _asset_update_needed(
        filter_asset, installed, "filtersDigest", "filterFiles", output_dir, {".filter"}
    )
    if latest and not sound_update and not filter_update:
        _remember_release(latest)
    return {
        "currentVersion": __version__,
        "latestVersion": latest,
        "programUpdate": program_update,
        "localAhead": local_ahead,
        "soundUpdate": sound_update,
        "filterUpdate": filter_update,
        "hasSounds": bool(sound_asset),
        "hasFilters": bool(filter_asset),
        "hasExe": EXE_NAME in assets,
        "publishedAt": (release or {}).get("publishedAt") or "",
        "installedRelease": installed.get("release") or "",
        "authorLink": author_link,
        "error": error,
        "releaseUrl": (release or {}).get("htmlUrl") or "",
    }


def restore_missing_assets(settings: dict, progress=None) -> dict:
    """로컬 사운드나 배포 필터가 릴리즈와 다르면 다시 받는다."""
    _progress(progress, 2, "사운드와 필터를 확인하는 중")
    release = fetch_latest_release()
    assets = {item["name"]: item for item in release["assets"]}
    latest = release["tag"]
    if not latest:
        raise ValueError("최신 릴리즈 이름이 없습니다.")
    sound_dir = Path(str(settings.get("soundDir") or ""))
    output_dir = Path(str(settings.get("outputDir") or ""))
    sound_asset = assets.get(SOUNDS_NAME)
    filter_asset = assets.get(FILTERS_NAME)
    copied_sounds: list[str] = []
    copied_filters: list[str] = []
    sound_files = _folder_matches_asset(sound_asset, sound_dir, SOUND_SUFFIXES) if sound_asset else None
    filter_files = (
        _folder_matches_asset(filter_asset, output_dir, {".filter"}) if filter_asset else None
    )
    if (sound_asset and sound_files is None) or (filter_asset and filter_files is None):
        work = Path(tempfile.mkdtemp(prefix="poong-restore-"))
        try:
            if sound_asset and sound_files is None:
                archive = work / SOUNDS_NAME
                _download(sound_asset, archive, progress, 6, 28, "사운드를 받는 중")
                copied_sounds = _extract_sounds(archive, sound_dir, progress)
                sound_files = _hashes_for(sound_dir, copied_sounds)
            if filter_asset and filter_files is None:
                archive = work / FILTERS_NAME
                _download(filter_asset, archive, progress, 30, 46, "풍필터를 받는 중")
                copied_filters = _extract_filters(archive, output_dir, progress)
                filter_files = _hashes_for(output_dir, copied_filters)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    marker = {"release": latest}
    if sound_asset:
        marker["soundsDigest"] = _digest(sound_asset)
        if sound_files:
            marker["soundFiles"] = sound_files
    if filter_asset:
        marker["filtersDigest"] = _digest(filter_asset)
        if filter_files:
            marker["filterFiles"] = filter_files
    write_installed(marker)
    return {
        "release": latest,
        "sounds": copied_sounds,
        "filters": copied_filters,
    }


def apply_package_update(settings: dict, progress=None) -> dict:
    _progress(progress, 2, "최신 릴리즈를 확인하는 중")
    release = fetch_latest_release()
    assets = {item["name"]: item for item in release["assets"]}
    latest = release["tag"]
    if not latest:
        raise ValueError("최신 릴리즈 이름이 없습니다.")
    work = Path(tempfile.mkdtemp(prefix="poong-release-"))
    copied_sounds: list[str] = []
    copied_filters: list[str] = []
    downloaded_exe = ""
    restart = False
    try:
        sound_asset = assets.get(SOUNDS_NAME)
        if sound_asset:
            archive = work / SOUNDS_NAME
            _download(sound_asset, archive, progress, 8, 48, "사운드를 받는 중")
            copied_sounds = _extract_sounds(archive, Path(settings["soundDir"]), progress)
        filter_asset = assets.get(FILTERS_NAME)
        if filter_asset:
            archive = work / FILTERS_NAME
            _download(filter_asset, archive, progress, 50, 72, "풍필터를 받는 중")
            copied_filters = _extract_filters(archive, Path(settings["outputDir"]), progress)
        exe_asset = assets.get(EXE_NAME)
        program_update = is_newer(latest, __version__)
        if exe_asset and program_update:
            target = work / EXE_NAME
            _download(exe_asset, target, progress, 74, 94, "업데이터를 받는 중")
            downloaded_exe = str(_store_exe(target))
            restart = can_replace_running_exe(Path(downloaded_exe))
        marker = {
            "release": latest,
            "soundsDigest": _digest(sound_asset) if sound_asset else "",
            "filtersDigest": _digest(filter_asset) if filter_asset else "",
        }
        if copied_sounds:
            marker["soundFiles"] = _hashes_for(Path(settings["soundDir"]), copied_sounds)
        if copied_filters:
            marker["filterFiles"] = _hashes_for(Path(settings["outputDir"]), copied_filters)
        write_installed(marker)
        _progress(progress, 100, "프로그램과 사운드 업데이트를 마쳤습니다")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {
        "release": latest,
        "sounds": copied_sounds,
        "filters": copied_filters,
        "exe": downloaded_exe,
        "restart": restart,
        "programUpdate": is_newer(latest, __version__),
    }


def _asset_update_needed(
    asset: dict | None,
    installed: dict,
    digest_key: str,
    files_key: str,
    dest: Path,
    suffixes: set[str],
) -> bool:
    if not asset:
        return False
    current = _digest(asset)
    recorded = str(installed.get(digest_key) or "")
    if recorded and recorded == current and _stored_files_present(installed.get(files_key), dest):
        return False
    matched = _folder_matches_asset(asset, dest, suffixes)
    if matched:
        _store_asset_marker(digest_key, files_key, current, matched)
        return False
    return True


def _stored_files_present(files: object, dest: Path) -> bool:
    if not isinstance(files, dict) or not files:
        return False
    if not dest.is_dir():
        return False
    for name, digest in files.items():
        if not isinstance(name, str) or not name or Path(name).name != name:
            return False
        target = dest / name
        if not target.is_file() or not _inside(dest, target):
            return False
        if hashlib.sha256(target.read_bytes()).hexdigest() != str(digest):
            return False
    return True


def _folder_matches_asset(asset: dict, dest: Path, suffixes: set[str]) -> dict[str, str] | None:
    if not dest.is_dir():
        return None
    try:
        archive = _cached_archive(asset)
        return _folder_matches_archive(archive, dest, suffixes)
    except (OSError, ValueError, urllib.error.URLError, TimeoutError, zipfile.BadZipFile, json.JSONDecodeError):
        return None


def _folder_matches_archive(archive: Path, dest: Path, suffixes: set[str]) -> dict[str, str] | None:
    hashes: dict[str, str] = {}
    with zipfile.ZipFile(archive) as zipped:
        for item in zipped.infolist():
            if item.is_dir():
                continue
            raw_name = item.filename.replace("\\", "/")
            if raw_name.startswith("/") or ".." in Path(raw_name).parts:
                return None
            name = Path(raw_name).name
            if not name or name.startswith(".") or Path(name).suffix.lower() not in suffixes:
                continue
            target = dest / name
            if not target.is_file() or not _inside(dest, target):
                return None
            data = zipped.read(item)
            if target.read_bytes() != data:
                return None
            hashes[name] = hashlib.sha256(data).hexdigest()
    return hashes or None


def _cached_archive(asset: dict) -> Path:
    folder = settings_path().parent / "cache"
    folder.mkdir(parents=True, exist_ok=True)
    digest = _digest(asset).replace(":", "-").replace("/", "-").replace("\\", "-")
    path = folder / f"{asset.get('name') or 'asset'}.{digest}"
    if path.is_file() and _archive_matches_asset(path, asset):
        return path
    _download(asset, path, None, 0, 0, "")
    if not _archive_matches_asset(path, asset):
        path.unlink(missing_ok=True)
        raise ValueError(f"{asset.get('name')} 확인값이 릴리즈와 다릅니다.")
    return path


def _archive_matches_asset(path: Path, asset: dict) -> bool:
    if not path.is_file():
        return False
    size = int(asset.get("size") or 0)
    if size and path.stat().st_size != size:
        return False
    digest = str(asset.get("digest") or "")
    if digest.startswith("sha256:"):
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest.split(":", 1)[1]:
            return False
    return True


def _store_asset_marker(digest_key: str, files_key: str, digest: str, files: dict[str, str]) -> None:
    data = read_installed()
    data[digest_key] = digest
    data[files_key] = files
    write_installed(data)


def _remember_release(latest: str) -> None:
    data = read_installed()
    if data.get("release") == latest:
        return
    if not data.get("soundsDigest") and not data.get("filtersDigest"):
        return
    data["release"] = latest
    write_installed(data)


def read_installed() -> dict:
    path = settings_path().parent / PACKAGE_NAME
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_installed(data: dict) -> None:
    path = settings_path().parent / PACKAGE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    current = read_installed()
    current.update(data)
    path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")


def _hashes_for(folder: Path, names: list[str]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for name in names:
        target = folder / name
        if target.is_file():
            hashes[name] = hashlib.sha256(target.read_bytes()).hexdigest()
    return hashes


def can_replace_running_exe(new_exe: Path) -> bool:
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False
    current = Path(sys.executable).resolve()
    return new_exe.is_file() and current != new_exe.resolve()


def replace_script(new_exe: Path, current: Path, host: str, port: int, pids: list[int]) -> str:
    leftover = current.with_name(current.stem + ".new.exe")
    pid_list = ", ".join(str(pid) for pid in pids)
    return "\r\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            f"$waitIds = @({pid_list})",
            f"$source = '{_ps_literal(new_exe)}'",
            f"$target = '{_ps_literal(current)}'",
            f"$leftover = '{_ps_literal(leftover)}'",
            "$deadline = (Get-Date).AddSeconds(90)",
            "foreach ($waitId in $waitIds) {",
            "  while ((Get-Date) -lt $deadline) {",
            "    $proc = Get-Process -Id $waitId -ErrorAction SilentlyContinue",
            "    if (-not $proc) { break }",
            "    if ($proc.ProcessName -ne 'PoongFilterUpdater') { break }",
            "    Start-Sleep -Milliseconds 400",
            "  }",
            "}",
            "$copied = $false",
            "for ($i = 0; $i -lt 90; $i++) {",
            "  try {",
            "    Copy-Item -LiteralPath $source -Destination $target -Force",
            "    $copied = $true",
            "    break",
            "  } catch {",
            "    Start-Sleep -Milliseconds 400",
            "  }",
            "}",
            "if (-not $copied) { exit 1 }",
            "if (Test-Path -LiteralPath $leftover) { Remove-Item -LiteralPath $leftover -Force -ErrorAction SilentlyContinue }",
            "$started = $false",
            "$work = Split-Path -Parent $target",
            f"$launch = 'start \"\" \"' + $target + '\" --no-browser --host {_ps_literal(host)} --port {int(port)}'",
            "for ($i = 0; $i -lt 20; $i++) {",
            "  try {",
            "    Start-Process -FilePath \"$env:SystemRoot\\System32\\cmd.exe\" -WorkingDirectory $work -ArgumentList '/c', $launch -WindowStyle Hidden",
            "    $started = $true",
            "    break",
            "  } catch {",
            "    Start-Sleep -Milliseconds 400",
            "  }",
            "}",
            "if (-not $started) { exit 1 }",
            "Start-Sleep -Seconds 2",
            "Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue",
            "",
        ]
    )


def _ps_literal(value: Path | str) -> str:
    return str(value).replace("'", "''")


def _process_image(pid: int) -> str:
    if os.name != "nt" or pid <= 0:
        return ""
    import ctypes
    from ctypes import wintypes

    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(32768)
        buf = ctypes.create_unicode_buffer(size.value)
        if not ctypes.windll.kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return ""
        return buf.value
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def schedule_exe_replace(new_exe: Path, host: str = "127.0.0.1", port: int = 43147) -> bool:
    if not can_replace_running_exe(new_exe):
        return False
    current = Path(sys.executable).resolve()
    pids = [os.getpid()]
    parent = os.getppid()
    if parent and parent not in pids and Path(_process_image(parent)).resolve() == current:
        pids.append(parent)
    if not host or any(char in host for char in ' \t"&|<>'):
        return False
    script = Path(tempfile.gettempdir()) / "poongfilter-replace.ps1"
    script.write_text(replace_script(new_exe.resolve(), current, host, int(port), pids), encoding="utf-8-sig")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(  # noqa: S603 - 방금 받은 업데이터로 자기 자신만 교체한다
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-WindowStyle",
            "Hidden",
            "-File",
            str(script),
        ],
        close_fds=True,
        creationflags=flags,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True


def clear_leftover_exe() -> None:
    if not getattr(sys, "frozen", False):
        return
    current = Path(sys.executable).resolve()
    leftover = current.with_name(current.stem + ".new.exe")
    try:
        leftover.unlink(missing_ok=True)
    except OSError:
        return


def _store_exe(downloaded: Path) -> Path:
    folder = settings_path().parent / "updates"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / EXE_NAME
    shutil.copy2(downloaded, target)
    return target


def _extract_sounds(archive: Path, sound_dir: Path, progress) -> list[str]:
    sound_dir.mkdir(parents=True, exist_ok=True)
    return _extract(archive, sound_dir, SOUND_SUFFIXES, progress, "사운드를 푸는 중")


def _extract_filters(archive: Path, output_dir: Path, progress) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    return _extract(archive, output_dir, {".filter"}, progress, "풍필터를 푸는 중")


def _extract(archive: Path, dest: Path, suffixes: set[str], progress, label: str) -> list[str]:
    written: list[str] = []
    with zipfile.ZipFile(archive) as zipped:
        members = [item for item in zipped.infolist() if not item.is_dir()]
        total = max(len(members), 1)
        for index, item in enumerate(members, start=1):
            raw_name = item.filename.replace("\\", "/")
            if raw_name.startswith("/") or ".." in Path(raw_name).parts:
                raise ValueError("압축 파일 경로가 올바르지 않습니다.")
            name = Path(raw_name).name
            if not name or Path(name).suffix.lower() not in suffixes:
                continue
            if name.startswith("."):
                continue
            target = dest / name
            if not _inside(dest, target):
                raise ValueError("압축 파일 경로가 올바르지 않습니다.")
            with zipped.open(item) as source, target.open("wb") as out:
                shutil.copyfileobj(source, out)
            written.append(name)
            _progress(progress, min(99, 70 + int(20 * index / total)), f"{label} {index}/{total}")
    return written


def _inside(root: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _download(asset: dict, dest: Path, progress, start: int, end: int, label: str) -> None:
    url = str(asset.get("url") or "")
    _assert_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": "PoongFilterUpdater"})
    with urllib.request.urlopen(request, timeout=60) as response:
        final = response.geturl()
        _assert_url(final)
        total = int(response.headers.get("Content-Length") or asset.get("size") or 0)
        if total > MAX_DOWNLOAD:
            raise ValueError("받을 파일이 너무 큽니다.")
        read = 0
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("wb") as handle:
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                read += len(chunk)
                if read > MAX_DOWNLOAD:
                    raise ValueError("받을 파일이 너무 큽니다.")
                handle.write(chunk)
                if total > 0:
                    ratio = min(read / total, 1)
                    _progress(progress, start + int((end - start) * ratio), label)
    if asset.get("size") and dest.stat().st_size != int(asset["size"]):
        raise ValueError(f"{asset.get('name')} 크기가 릴리즈와 다릅니다.")
    digest = str(asset.get("digest") or "")
    if digest.startswith("sha256:"):
        actual = hashlib.sha256(dest.read_bytes()).hexdigest()
        if actual != digest.split(":", 1)[1]:
            raise ValueError(f"{asset.get('name')} 확인값이 릴리즈와 다릅니다.")


def _fetch_release_page() -> dict:
    request = urllib.request.Request(RELEASE_PAGE, headers={"User-Agent": "PoongFilterUpdater"})
    with urllib.request.urlopen(request, timeout=20) as response:
        final = response.geturl()
    _assert_url(final)
    tag = final.rstrip("/").split("/")[-1]
    if not tag or tag == "latest":
        raise ValueError("최신 릴리즈 이름을 읽지 못했습니다.")
    assets = []
    for name in (EXE_NAME, SOUNDS_NAME, FILTERS_NAME):
        url = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/releases/download/{tag}/{name}"
        size = _asset_size(url)
        if size is None:
            continue
        assets.append({"name": name, "url": url, "size": size, "digest": ""})
    return {"tag": tag, "name": tag, "publishedAt": "", "assets": assets, "htmlUrl": final}


def _asset_size(url: str) -> int | None:
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "PoongFilterUpdater"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            _assert_url(response.geturl())
            return int(response.headers.get("Content-Length") or 0)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def _read_text(url: str, limit: int) -> str:
    _assert_url(url)
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json, text/plain", "User-Agent": "PoongFilterUpdater"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        _assert_url(response.geturl())
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("응답이 너무 큽니다.")
    return raw.decode("utf-8")


def _assert_url(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in ALLOWED_HOSTS:
        raise ValueError("허용되지 않은 다운로드 주소입니다.")


def _digest(asset: dict | None) -> str:
    if not asset:
        return ""
    digest = str(asset.get("digest") or "")
    if digest:
        return digest
    return f"size:{asset.get('size') or 0}"


def _progress(progress, percent: int, label: str) -> None:
    if progress:
        progress(max(0, min(100, percent)), label)
