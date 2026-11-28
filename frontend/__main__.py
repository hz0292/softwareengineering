"""前端客户端进程入口。

用法：
    python -m frontend
    python -m frontend --server http://127.0.0.1:9000
"""

from __future__ import annotations

import argparse
import sys
import tkinter as tk
from tkinter import messagebox

from frontend.api_client import ApiClient
from frontend.ui.app import Application
from frontend.ui.theme import enable_high_dpi


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="外卖系统桌面客户端")
    parser.add_argument(
        "--server",
        default="http://127.0.0.1:8765",
        help="后端服务地址",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    enable_high_dpi()
    client = ApiClient(args.server)
    try:
        if not client.health():
            print(f"无法连接后端服务：{args.server}", file=sys.stderr)
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                "无法启动客户端",
                f"无法连接后端服务：\n{args.server}\n\n请先运行 python -m backend。",
            )
            root.destroy()
            return 2
        app = Application(client)
        app.mainloop()
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
