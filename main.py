"""程序便捷启动器。

默认先检查后端是否已启动；若未启动，则拉起 ``python -m backend`` 子进程，
再启动 Tkinter 客户端。使用 ``--web`` 时改为在浏览器中打开网页端。

也可以分别启动：
    python -m backend
    python -m frontend
    python main.py --web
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
from frontend.ui.app import Application
from frontend.ui.theme import enable_high_dpi

PROJECT_ROOT = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="外卖点餐与配送系统")
    parser.add_argument(
        "--server",
        default="http://127.0.0.1:8765",
        help="后端服务地址",
    )
    parser.add_argument("--host", default="127.0.0.1", help="后端监听地址")
    parser.add_argument("--port", type=int, default=8765, help="后端监听端口")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite 数据库路径")
    parser.add_argument("--reset", action="store_true", help="重建演示数据（仅新启动后端时生效）")
    parser.add_argument(
        "--no-start-server",
        action="store_true",
        help="不自动启动后端，仅启动客户端",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="启动后端并打开网页端（不启动 Tkinter 客户端）",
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


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    enable_high_dpi()
    backend_process: subprocess.Popen | None = None
    log_file = None
    already_running = _wait_for_backend(args.server, timeout=0.8)
    if not already_running and not args.no_start_server:
        backend_process, log_file = _start_backend(args)
        if not _wait_for_backend(args.server):
            print("后端启动失败，请查看 data/backend.log", file=sys.stderr)
            if backend_process.poll() is None:
                backend_process.terminate()
                backend_process.wait(timeout=5)
            if log_file is not None:
                log_file.close()
            return 2
    elif not already_running and args.no_start_server:
        print(f"后端未运行：{args.server}", file=sys.stderr)
        return 2

    if args.web:
        url = args.server.rstrip("/") + "/"
        webbrowser.open(url)
        print(f"网页端已打开：{url}", flush=True)
        if backend_process is not None:
            print("按 Ctrl+C 停止后端服务。", flush=True)
            try:
                backend_process.wait()
            except KeyboardInterrupt:
                pass
            finally:
                if backend_process.poll() is None:
                    backend_process.terminate()
                    try:
                        backend_process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        backend_process.kill()
                if log_file is not None:
                    log_file.close()
        return 0

    client = ApiClient(args.server)
    try:
        app = Application(client)
        app.mainloop()
    finally:
        client.close()
        if backend_process is not None:
            if backend_process.poll() is None:
                backend_process.terminate()
                try:
                    backend_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    backend_process.kill()
        if log_file is not None:
            log_file.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
