"""界面冒烟测试：启动后端并实例化四类角色页面。

这个脚本同时验证 HTTP 客户端、后端服务和 Tkinter 页面能否协同工作。
"""

from __future__ import annotations

# pylint: disable=wrong-import-position
import gc
import sys
from pathlib import Path
from tempfile import gettempdir

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.server import ApiServer
from backend.services.container import ServiceContainer
from frontend.api_client import ApiClient
from frontend.ui.app import Application
from shared.domain.enums import UserRole


def _ignore_tk_shutdown_noise(unraisable: object) -> None:
    """忽略 Tk 变量在解释器退出阶段产生的无害异常。"""
    error = getattr(unraisable, "exc_value", None)
    if isinstance(error, RuntimeError) and "main thread is not in main loop" in str(error):
        return
    sys.__unraisablehook__(unraisable)  # type: ignore[arg-type]


def main() -> None:
    sys.unraisablehook = _ignore_tk_shutdown_noise  # type: ignore[assignment]
    db_path = Path(gettempdir()) / "waimai_ui_smoke.db"
    if db_path.exists():
        db_path.unlink()
    container = ServiceContainer.create(db_path, reset=True)
    server = ApiServer(container, port=0)
    server.start_background()
    client = ApiClient(server.base_url)
    app = Application(client)
    app.withdraw()
    try:
        for account, role in (
            ("customer1", UserRole.CUSTOMER),
            ("merchant1", UserRole.MERCHANT),
            ("courier1", UserRole.COURIER),
            ("admin", UserRole.ADMIN),
        ):
            user = client.auth.login(account, "123456", role)
            app.show_dashboard(user)
            app.update()
            app.current_view.refresh()
            app.update()
            print("页面加载成功：", role.value, type(app.current_view).__name__)
    finally:
        if app.current_view is not None:
            app.current_view.destroy()
            app.current_view = None
        gc.collect()
        app.destroy()
        client.close()
        server.shutdown()
        container.close()
        if db_path.exists():
            db_path.unlink()
    print("界面冒烟测试通过")


if __name__ == "__main__":
    main()
