"""后端服务进程入口。

用法：
    python -m backend                 # 默认监听 127.0.0.1:8765
    python -m backend --port 9000
    python -m backend --reset         # 重建演示数据
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from backend.server import ApiServer
from backend.services.container import DEFAULT_DB_PATH, ServiceContainer


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="外卖系统后端服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=8765, help="监听端口")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite 数据库路径")
    parser.add_argument("--reset", action="store_true", help="清空并重建演示数据")
    parser.add_argument("--no-seed", action="store_true", help="不写入演示数据")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    container = ServiceContainer.create(
        Path(args.db), seed=not args.no_seed, reset=args.reset
    )
    server = ApiServer(container, args.host, args.port)
    print(f"后端服务已启动：{server.base_url}", flush=True)
    print(f"网页端地址：{server.base_url}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        container.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
