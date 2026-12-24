"""프로그램이 끝난 뒤 업데이트를 진행하고, 원래 실행 파일을 다시 켠다."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .paths import load_settings, settings_path
from .release import _process_image, apply_package_update

LAUNCHER_NAME = "풍필터 업데이터의 업데이터.exe"
LAUNCHER_TITLE = "풍필터 업데이터의 업데이터"


def clean_child_env(source: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if source is None else source)
    for key in list(env):
        if key.startswith("_PYI_") or key == "_MEIPASS2":
            env.pop(key, None)
    return env


def running_exe() -> Path | None:
    if not getattr(sys, "frozen", False):
        return None
    return Path(sys.executable).resolve()


def launcher_copy_path() -> Path:
    folder = settings_path().parent / "updates"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / LAUNCHER_NAME


def can_hand_off() -> bool:
    return os.name == "nt" and running_exe() is not None


def wait_pids_for_current() -> list[int]:
    pids = [os.getpid()]
    current = running_exe()
    parent = os.getppid()
    if not current or not parent or parent in pids:
        return pids
    image = _process_image(parent)
    if image and Path(image).resolve() == current:
        pids.append(parent)
    return pids


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def wait_for_pids(pids: list[int], timeout: float = 90) -> None:
    deadline = time.monotonic() + timeout
    for pid in pids:
        while pid_alive(pid):
            if time.monotonic() >= deadline:
                raise TimeoutError("기존 프로그램이 끝나기를 기다리다 시간이 지났습니다.")
            time.sleep(0.3)


def valid_program_path(target: Path) -> Path:
    resolved = target.expanduser().resolve()
    if resolved.suffix.lower() != ".exe" or not resolved.is_file():
        raise ValueError("다시 켤 프로그램 경로가 올바르지 않습니다.")
    if resolved == launcher_copy_path().resolve():
        raise ValueError("런처 자신은 업데이트 대상으로 쓰지 않습니다.")
    return resolved


def replace_program(new_exe: Path, target: Path, timeout: float = 60) -> None:
    if not new_exe.is_file():
        raise ValueError("받은 업데이터가 없습니다.")
    deadline = time.monotonic() + timeout
    last_error: OSError | None = None
    while time.monotonic() < deadline:
        try:
            shutil.copy2(new_exe, target)
            return
        except OSError as exc:
            last_error = exc
            time.sleep(0.4)
    raise OSError(f"프로그램을 바꾸지 못했습니다: {last_error}")


def start_program(target: Path, args: list[str]) -> None:
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(  # noqa: S603 - 사용자가 실행하던 프로그램만 다시 켠다
        [str(target), *args],
        cwd=str(target.parent),
        env=clean_child_env(),
        close_fds=True,
        creationflags=flags,
        stdin=subprocess.DEVNULL,
    )


def start_launcher(host: str, port: int, include_filters: bool) -> Path:
    current = running_exe()
    if current is None or not can_hand_off():
        raise ValueError("실행 중인 프로그램을 런처로 넘길 수 없습니다.")
    if not host or any(char in host for char in ' \t"&|<>'):
        raise ValueError("다시 연결할 주소가 올바르지 않습니다.")
    target = valid_program_path(current)
    copied = launcher_copy_path()
    try:
        shutil.copy2(current, copied)
    except OSError:
        copied = copied.with_name(f"풍필터 업데이터의 업데이터-{os.getpid()}.exe")
        shutil.copy2(current, copied)
    command = [
        str(copied),
        "--launcher",
        "--target",
        str(target),
        "--host",
        host,
        "--port",
        str(int(port)),
    ]
    for pid in wait_pids_for_current():
        command.extend(["--wait-pid", str(pid)])
    if include_filters:
        command.append("--include-filters")
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(  # noqa: S603 - 방금 복사한 런처만 켠다
        command,
        cwd=str(target.parent),
        env=clean_child_env(),
        close_fds=True,
        creationflags=flags,
        stdin=subprocess.DEVNULL,
    )
    return target


def clear_launcher_copy() -> None:
    folder = settings_path().parent / "updates"
    if not folder.is_dir():
        return
    current = Path(sys.executable).resolve() if getattr(sys, "frozen", False) else None
    for pattern in ("PoongFilterLauncher*.exe", "풍필터 업데이터의 업데이터*.exe"):
        for path in folder.glob(pattern):
            if current and path.resolve() == current:
                continue
            try:
                path.unlink(missing_ok=True)
            except OSError:
                continue


def set_launcher_title() -> None:
    if os.name != "nt":
        return
    import ctypes
    ctypes.windll.kernel32.SetConsoleTitleW(LAUNCHER_TITLE)


def run_launcher(
    target: Path,
    host: str,
    port: int,
    wait_pids: list[int],
    include_filters: bool,
) -> int:
    from .server import STATE, run_update, serve, set_progress

    program = valid_program_path(target)
    set_launcher_title()
    print(LAUNCHER_TITLE)
    print(f"업데이트할 프로그램: {program}")
    STATE.launcher = True
    httpd = _serve_when_free(serve, host, port)
    if httpd is not None:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
    error = ""
    replaced = False
    try:
        set_progress(2, "기존 프로그램이 끝나기를 기다리는 중")
        wait_for_pids(wait_pids)
        settings = load_settings()
        payload = apply_package_update(
            settings,
            progress=lambda percent, label: _show(set_progress, percent, label),
        )
        if include_filters:
            _show(set_progress, 96, "풍필터를 업데이트하는 중")
            run_update(settings)
        new_exe = Path(str(payload.get("exe") or ""))
        if payload.get("programUpdate") and new_exe.is_file():
            _show(set_progress, 98, "새 프로그램으로 바꾸는 중")
            replace_program(new_exe, program)
            replaced = True
        _show(set_progress, 100, "프로그램을 다시 켜는 중")
    except Exception as exc:  # noqa: BLE001
        error = str(exc)
        print(f"업데이트에 실패했습니다: {error}")
        _show(set_progress, 0, "업데이트에 실패했습니다")
    finally:
        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()
    try:
        start_program(program, ["--no-browser", "--host", host, "--port", str(int(port))])
        print(f"프로그램을 다시 켰습니다: {program}")
    except OSError as exc:
        print(f"프로그램을 다시 켜지 못했습니다: {exc}")
        return 1
    if error and not replaced:
        return 1
    return 0


def _serve_when_free(serve, host: str, port: int):
    deadline = time.monotonic() + 30
    last_error: OSError | None = None
    while time.monotonic() < deadline:
        try:
            return serve(host, port)
        except OSError as exc:
            last_error = exc
            time.sleep(0.3)
    print(f"업데이트 화면을 열지 못했습니다: {last_error}")
    return None


def _show(set_progress, percent: int, label: str) -> None:
    set_progress(percent, label)
    print(label)
