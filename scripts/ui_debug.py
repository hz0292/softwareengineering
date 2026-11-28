"""直接构造视图的调试脚本。"""

from __future__ import annotations

# pylint: disable=wrong-import-position
import sys
import traceback
from pathlib import Path
from tempfile import gettempdir

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tkinter as tk

from backend.server import ApiServer
from backend.services.container import ServiceContainer
from frontend.api_client import ApiClient
from frontend.ui.admin_view import AdminView
from frontend.ui.courier_view import CourierView
from frontend.ui.customer_view import CustomerView
from frontend.ui.merchant_view import MerchantView
from frontend.ui.theme import setup_theme
from shared.domain.enums import UserRole


class DummyApp(tk.Tk):
    def __init__(self, container):
        super().__init__()
        setup_theme(self)
        self.container = container
        self.withdraw()

    def logout(self):
        pass

    def set_status(self, message):
        print("status:", message)


def main():
    db_path = Path(gettempdir()) / "waimai_ui_debug.db"
    if db_path.exists():
        db_path.unlink()
    container = ServiceContainer.create(db_path, reset=True)
    server = ApiServer(container, port=0)
    server.start_background()
    client = ApiClient(server.base_url)
    app = DummyApp(client)
    try:
        for account, role, cls in (
            ("customer1", UserRole.CUSTOMER, CustomerView),
            ("merchant1", UserRole.MERCHANT, MerchantView),
            ("courier1", UserRole.COURIER, CourierView),
            ("admin", UserRole.ADMIN, AdminView),
        ):
            print("loading", cls.__name__, flush=True)
            user = client.auth.login(account, "123456", role)
            try:
                view = cls(app, user)
                view.pack(fill="both", expand=True)
                app.update()
                print("ok", cls.__name__, flush=True)
                view.destroy()
            except Exception:
                traceback.print_exc()
                break
    finally:
        app.destroy()
        client.close()
        server.shutdown()
        container.close()
        if db_path.exists():
            db_path.unlink()


if __name__ == "__main__":
    main()
