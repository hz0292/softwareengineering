"""安全加固回归测试：验证实验4 修复的 5 个缺陷不会复发。

对应缺陷：
    1. wire 解码缺少校验（未知类型/非法时间/非法枚举/字段不匹配）会返回 500；
    2. 500 响应回显内部异常，可能泄露数据库路径等实现细节；
    3. 请求体没有大小上限，超大请求可耗尽内存；
    4. 用户关键词直接拼进 LIKE，超长通配符触发
       ``LIKE or GLOB pattern too complex``；
    5. 登录令牌永不过期。

测试全部通过真实 HTTP 服务进行，避免只测函数而漏掉服务端错误映射。
"""

from __future__ import annotations

import json
import socket
import unittest
import urllib.error
import urllib.request

import backend.api as api_module
import backend.server as server_module
from backend.server import ApiServer
from frontend.api_client import ApiClient
from shared.domain.enums import UserRole
from shared.domain.exceptions import AuthenticationError, DomainError
from tests.base import ServiceTestCase


class HardeningTestCase(ServiceTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.server = ApiServer(self.container, port=0)
        self.server.start_background()
        self.client = ApiClient(self.server.base_url)

    def tearDown(self) -> None:
        self.client.close()
        self.server.shutdown()
        super().tearDown()

    # ---------- 原始 HTTP 辅助 ----------

    def raw_post(
        self, path: str, body: bytes, token: str = "", content_length: str | None = None
    ) -> tuple[int, str]:
        headers = [
            f"POST {path} HTTP/1.1",
            f"Host: 127.0.0.1:{self.server.port}",
            "Content-Type: application/json",
            f"Content-Length: {len(body) if content_length is None else content_length}",
            "Connection: close",
        ]
        if token:
            headers.append(f"Authorization: Bearer {token}")
        wire = ("\r\n".join(headers) + "\r\n\r\n").encode("ascii") + body
        with socket.create_connection(("127.0.0.1", self.server.port), timeout=5) as sock:
            sock.sendall(wire)
            chunks: list[bytes] = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
        response = b"".join(chunks)
        text = response.decode("utf-8", "replace")
        status_line = text.splitlines()[0] if text else ""
        status = int(status_line.split()[1]) if len(status_line.split()) > 1 else 0
        return status, text.split("\r\n\r\n", 1)[-1]

    def admin_token(self) -> str:
        return self.client.auth.login("admin", "123456", UserRole.ADMIN) and self.client.token

    # ---------- 1. wire 解码校验 ----------

    def test_malformed_wire_payloads_return_400(self) -> None:
        token = self.admin_token()
        cases = {
            "未知对象类型": {
                "service": "order",
                "method": "get_detail",
                "args": [{"__type__": "NoSuchType", "dish_id": "d1"}],
            },
            "非法时间字符串": {
                "service": "order",
                "method": "get_detail",
                "args": [{"__datetime__": "not-a-date"}],
            },
            "非法枚举取值": {
                "service": "catalog",
                "method": "list_stores",
                "args": [],
                "kwargs": {
                    "status": {"__enum__": "BusinessStatus", "value": "不存在的状态"}
                },
            },
            "未知枚举类型": {
                "service": "catalog",
                "method": "list_stores",
                "args": [],
                "kwargs": {"status": {"__enum__": "NoSuchEnum", "value": "x"}},
            },
            "对象字段不匹配": {
                "service": "order",
                "method": "get_detail",
                "args": [{"__type__": "Dish", "dish_id": "d1"}],
            },
            "金额类型错误": {
                "service": "order",
                "method": "get_detail",
                "args": [{"__type__": "Money", "amount_cents": "100"}],
            },
            "args 不是列表": {
                "service": "order",
                "method": "get_detail",
                "args": "not-a-list",
            },
        }
        for name, payload in cases.items():
            with self.subTest(name=name):
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                status, response = self.raw_post("/api/rpc", body, token=token)
                self.assertEqual(status, 400, response)
                self.assertNotIn("ServerError", response)

    # ---------- 2. 500 不泄露内部信息 ----------

    def test_server_error_does_not_leak_internals(self) -> None:
        self.client.auth.login("customer1", "123456", UserRole.CUSTOMER)

        def boom(*args, **kwargs):
            raise RuntimeError("secret C:\\data\\app.db password=123456")

        original = self.container.catalog.search_dishes
        self.container.catalog.search_dishes = boom
        self.addCleanup(setattr, self.container.catalog, "search_dishes", original)
        with self.assertRaises(DomainError) as raised:
            self.client.catalog.search_dishes(keyword="牛肉")
        message = str(raised.exception)
        self.assertEqual(message, "服务器内部错误，请稍后重试")
        self.assertNotIn("secret", message)
        self.assertNotIn("app.db", message)

    # ---------- 3. 请求体大小上限 ----------

    def test_oversized_request_body_rejected(self) -> None:
        original = server_module.MAX_BODY_BYTES
        server_module.MAX_BODY_BYTES = 128
        self.addCleanup(setattr, server_module, "MAX_BODY_BYTES", original)
        body = b'{"service":"catalog","method":"list_stores","args":[]}' + b" " * 200
        status, response = self.raw_post("/api/rpc", body)
        self.assertEqual(status, 413, response)

    def test_invalid_content_length_rejected(self) -> None:
        status, response = self.raw_post(
            "/api/rpc", b"{}", content_length="not-a-number"
        )
        self.assertEqual(status, 400, response)

    # ---------- 4. LIKE 通配符过量 ----------

    def test_long_wildcard_keyword_does_not_crash(self) -> None:
        token = self.admin_token()
        payload = {
            "service": "admin",
            "method": "list_logs",
            "args": [],
            "kwargs": {"keyword": "%" * 50000},
        }
        body = json.dumps(payload).encode("utf-8")
        status, response = self.raw_post("/api/rpc", body, token=token)
        self.assertEqual(status, 200, response[:300])
        self.assertIn("result", response)

        # 菜品检索同样使用 LIKE，也应被正常处理而不是 500
        self.client.auth.login("customer1", "123456", UserRole.CUSTOMER)
        self.assertIsInstance(self.client.catalog.search_dishes(keyword="%" * 50000), list)

    # ---------- 5. 令牌过期 ----------

    def test_expired_token_is_rejected(self) -> None:
        client = ApiClient(self.server.base_url)
        self.addCleanup(client.close)
        client.auth.login("customer1", "123456", UserRole.CUSTOMER)
        original = api_module.SESSION_TTL_SECONDS
        api_module.SESSION_TTL_SECONDS = -1
        try:
            with self.assertRaises(AuthenticationError):
                client.catalog.search_dishes()
        finally:
            api_module.SESSION_TTL_SECONDS = original


if __name__ == "__main__":
    unittest.main()
