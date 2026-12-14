"""HTTP 服务端入口。

使用标准库 ``http.server`` 提供 JSON 接口，不依赖 Web 框架；
后端独立运行，浏览器网页端通过 HTTP + JSON 访问，并托管 ``frontend/web`` 静态资源。
"""

# pylint: disable=invalid-name

from __future__ import annotations

import json
import logging
import mimetypes
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.parse import urlparse

from backend.api import ApiError, RpcRouter
from backend.services.container import ServiceContainer

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WEB_ROOT = PROJECT_ROOT / "frontend" / "web"

# 单个 JSON 请求体的上限（1 MiB）。业务请求普遍只有几百字节到几 KB，
# 设置上限可以避免超大请求耗尽内存或让 SQL/正则处理陷入长耗时。
MAX_BODY_BYTES = 1024 * 1024

_LOGGER = logging.getLogger(__name__)


class _HttpServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], router: RpcRouter, web_root: Path) -> None:
        self.router = router
        self.web_root = web_root
        super().__init__(address, _RequestHandler)

    def handle_error(self, request: Any, client_address: Any) -> None:
        error = sys.exc_info()[1]
        if isinstance(error, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class _RequestHandler(BaseHTTPRequestHandler):
    server_version = "WaimaiAPI/1.0"
    protocol_version = "HTTP/1.1"

    @property
    def router(self) -> RpcRouter:
        return self.server.router  # type: ignore[attr-defined]

    @property
    def web_root(self) -> Path:
        return self.server.web_root  # type: ignore[attr-defined]

    def do_GET(self) -> None:  # noqa: N802 - http.server 接口命名
        if urlparse(self.path).path.startswith("/api/"):
            self._dispatch("GET")
        else:
            self._serve_static()

    def do_HEAD(self) -> None:  # noqa: N802 - http.server 接口命名
        if urlparse(self.path).path.startswith("/api/"):
            self._write_json(405, {"error": "不支持 HEAD", "type": "ValidationError"})
        else:
            self._serve_static(head_only=True)

    def do_POST(self) -> None:  # noqa: N802 - http.server 接口命名
        self._dispatch("POST")

    def do_OPTIONS(self) -> None:  # noqa: N802 - http.server 接口命名
        self.send_response(204)
        self._cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _dispatch(self, method: str) -> None:
        try:
            payload = self._read_json()
            result = self.router.handle(method, self.path, dict(self.headers), payload)
            self._write_json(200, result)
        except ApiError as error:
            self._write_json(
                error.status,
                {"error": error.message, "type": error.error_type},
            )
        except json.JSONDecodeError:
            self._write_json(
                400,
                {"error": "请求体不是合法 JSON", "type": "ValidationError"},
            )
        except Exception:  # pragma: no cover - 防御性兜底
            # 只把通用提示返回给客户端，异常细节写入服务端日志
            _LOGGER.exception("处理请求 %s 时发生未处理异常", self.path)
            self._write_json(
                500,
                {"error": "服务器内部错误，请稍后重试", "type": "ServerError"},
            )

    def _read_json(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length", "0") or "0"
        try:
            length = int(raw_length)
        except ValueError as exc:
            self.close_connection = True
            raise ApiError(400, "ValidationError", "Content-Length 不合法") from exc
        if length < 0:
            self.close_connection = True
            raise ApiError(400, "ValidationError", "Content-Length 不合法")
        if length > MAX_BODY_BYTES:
            # 不再读取超大请求体，直接结束连接，避免占用内存和带宽
            self.close_connection = True
            raise ApiError(413, "ValidationError", "请求体过大")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise json.JSONDecodeError("JSON 对象", "", 0)
        return data

    def _write_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _serve_static(self, head_only: bool = False) -> None:
        relative = urlparse(self.path).path.lstrip("/")
        if not relative:
            relative = "index.html"
        candidate = (self.web_root / relative).resolve()
        if candidate != self.web_root and self.web_root not in candidate.parents:
            self._write_json(404, {"error": "文件不存在", "type": "NotFoundError"})
            return
        if not candidate.is_file():
            # 前端使用 hash 路由，未知的无扩展名路径回退到首页
            if "." not in Path(relative).name:
                candidate = self.web_root / "index.html"
            else:
                self._write_json(404, {"error": "文件不存在", "type": "NotFoundError"})
                return
        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self._cors_headers()
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """安静模式：请求日志由客户端状态栏承担。"""


class ApiServer:
    """可嵌入测试或独立运行的 HTTP 服务。"""

    def __init__(
        self,
        container: ServiceContainer,
        host: str = "127.0.0.1",
        port: int = 8765,
        web_dir: str | Path | None = None,
    ) -> None:
        self.router = RpcRouter(container)
        self.web_root = Path(web_dir or DEFAULT_WEB_ROOT).resolve()
        self._httpd = _HttpServer((host, port), self.router, self.web_root)
        self.host = self._httpd.server_address[0]
        self.port = int(self._httpd.server_address[1])
        self._thread: Thread | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def serve_forever(self) -> None:
        self._httpd.serve_forever()

    def start_background(self) -> Thread:
        """在后台线程启动，供测试和冒烟脚本使用。"""
        if self._thread is None:
            self._thread = Thread(target=self.serve_forever, daemon=True)
            self._thread.start()
        return self._thread

    def shutdown(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
