"""풍필터 업데이터 실행 진입점."""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from pathlib import Path

from .demo import write_demo
from .generate import update
from .launcher import clear_launcher_copy, run_launcher
from .paths import load_settings, save_settings
from .release import clear_leftover_exe, restore_missing_assets
from .remote import sync_tracked_online_filters
from .server import STATE, serve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PoE2 온라인 필터에 풍 사운드를 연결합니다.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=43147)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--update", action="store_true", help="화면 없이 한 번 업데이트합니다.")
    parser.add_argument("--online-dir")
    parser.add_argument("--sound-dir")
    parser.add_argument("--output-dir")
    parser.add_argument("--demo", action="store_true", help="미리보기용 샘플 폴더를 만들고 그 경로를 사용합니다.")
    parser.add_argument("--launcher", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--target", help=argparse.SUPPRESS)
    parser.add_argument("--wait-pid", action="append", type=int, default=[], help=argparse.SUPPRESS)
    parser.add_argument("--include-filters", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.launcher:
        if not args.target:
            parser.error("--target이 필요합니다.")
        return run_launcher(
            Path(args.target),
            args.host,
            args.port,
            list(args.wait_pid or []),
            args.include_filters,
        )
    clear_leftover_exe()
    clear_launcher_copy()

    if args.demo:
        game = write_demo(Path.cwd() / "demo-data")
        save_settings(
            {
                "gameDir": str(game),
                "onlineDir": str(game / "OnlineFilters"),
                "soundDir": str(game),
                "outputDir": str(game),
            }
        )

    if args.update:
        settings = load_settings()
        online = Path(args.online_dir or settings["onlineDir"])
        sound = Path(args.sound_dir or settings["soundDir"])
        output = Path(args.output_dir or settings["outputDir"])
        synced = sync_tracked_online_filters(online)
        for warning in synced.get("warnings") or []:
            print(f"  ! {warning}")
        if not synced.get("written") and not synced.get("unchanged"):
            print("온라인 필터를 받지 못했습니다.")
            return 1
        restore_missing_assets(
            {
                **settings,
                "onlineDir": str(online),
                "soundDir": str(sound),
                "outputDir": str(output),
            }
        )
        result = update(
            online,
            [output, Path(settings["gameDir"]), sound],
            output,
            sound,
            remove_stale=False,
        )
        print(f"작성 {len(result.written)} · 유지 {len(result.unchanged)} · 삭제 {len(result.removed)}")
        for name in result.written:
            print(f"  + {name}")
        for warning in result.warnings:
            print(f"  ! {warning}")
        return 0 if result.written or result.unchanged else 1

    httpd = serve(args.host, args.port)
    url = f"http://{args.host}:{args.port}/"
    try:
        print(f"풍필터 업데이터: {url}")
    except OSError:
        pass
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("종료합니다.")
    finally:
        httpd.server_close()
    if STATE.restart:
        print("새 업데이터로 바꿉니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
