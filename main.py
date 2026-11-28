"""程序便捷启动器（网页端）。

默认先检查后端是否已启动；若未启动，则拉起 ``python -m backend`` 子进程，
然后在默认浏览器中打开 ``http://127.0.0.1:8765/``。

也可以分别启动：
    python -m backend
    python main.py --no-start-server
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from backend.services.container import DEFAULT_DB_PATH
from frontend.api_client import ApiClient

PROJECT_ROOT = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="外卖点餐与配送系统（网页端）")
    parser.add_argument(
        "--server",
        default=None,
        help="后端服务地址，默认由 --host 与 --port 推导",
    )
    parser.add_argument("--host", default="127.0.0.1", help="后端监听地址")
    parser.add_argument("--port", type=int, default=8765, help="后端监听端口")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite 数据库路径")
    parser.add_argument("--reset", action="store_true", help="重建演示数据（仅新启动后端时生效）")
    parser.add_argument(
        "--no-start-server",
        action="store_true",
        help="不自动启动后端，只打开浏览器",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="只启动后端，不自动打开浏览器",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="兼容旧参数：现在默认就是网页端，此参数无额外作用",
    )
    return parser.parse_args(argv)


def _wait_for_backend(server: str, timeout: float = 12.0) -> bool:
    client = ApiClient(server)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if client.health():
            return True
        time.sleep(0.2)
    return False


def _start_backend(args: argparse.Namespace) -> tuple[subprocess.Popen, object]:
    log_path = PROJECT_ROOT / "data" / "backend.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = log_path.open("ab", buffering=0)
    command = [
        sys.executable,
        "-m",
        "backend",
        "--host",
        args.host,
        "--port",
        str(args.port),
        "--db",
        args.db,
    ]
    if args.reset:
        command.append("--reset")
    creationflags = 0
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    process = subprocess.Popen(
        command,
        cwd=str(PROJECT_ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        creationflags=creationflags,
    )
    return process, log_file


def _stop_backend(process: subprocess.Popen, log_file: object | None) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
    if log_file is not None:
        log_file.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.server is None:
        host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
        args.server = f"http://{host}:{args.port}"
    backend_process: subprocess.Popen | None = None
    log_file = None
    already_running = _wait_for_backend(args.server, timeout=0.8)
    if not already_running and not args.no_start_server:
        backend_process, log_file = _start_backend(args)
        if not _wait_for_backend(args.server):
            print("后端启动失败，请查看 data/backend.log", file=sys.stderr)
            if backend_process is not None:
                _stop_backend(backend_process, log_file)
            return 2
    elif not already_running and args.no_start_server:
        print(f"后端未运行：{args.server}", file=sys.stderr)
        return 2

    url = args.server.rstrip("/") + "/"
    if not args.no_browser:
        webbrowser.open(url)
        print(f"网页端已打开：{url}", flush=True)
    else:
        print(f"后端服务地址：{url}", flush=True)

    if backend_process is None:
        return 0

    print("按 Ctrl+C 停止后端服务。", flush=True)
    try:
        backend_process.wait()
    except KeyboardInterrupt:
        pass
    finally:
        _stop_backend(backend_process, log_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
