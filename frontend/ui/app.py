"""Tkinter 应用外壳与角色路由。"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from shared.domain.enums import UserRole
from shared.domain.exceptions import DomainError
from shared.domain.models import User
from frontend.ui.admin_view import AdminView
from frontend.ui.courier_view import CourierView
from frontend.ui.customer_view import CustomerView
from frontend.ui.login_view import LoginView
from frontend.ui.merchant_view import MerchantView
from frontend.ui.theme import COLORS, setup_theme
from frontend.ui.widgets import show_error


class Application(tk.Tk):
    """主窗口。"""

    def __init__(self, container: Any) -> None:
        super().__init__()
        self.container = container
        self.current_user: User | None = None
        self.current_view: ttk.Frame | None = None
        self.title("外卖点餐与配送系统")
        setup_theme(self)
        scale = max(1.0, self.winfo_fpixels("1i") / 96.0)
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        width = min(int(1280 * scale), screen_width - 80)
        height = min(int(840 * scale), screen_height - 100)
        self.geometry(f"{width}x{height}")
        self.minsize(min(int(1120 * scale), width), min(int(720 * scale), height))
        self._center(width, height)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.status_var = tk.StringVar(value="就绪")
        self._build_status_bar()
        self.show_login()

    def _center(self, width: int, height: int) -> None:
        """把主窗口放到屏幕中央。"""
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2 - 20)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _build_status_bar(self) -> None:
        status_bar = ttk.Frame(self, style="Status.TFrame", padding=(20, 8))
        status_bar.pack(side="bottom", fill="x")
        ttk.Label(
            status_bar,
            text="●",
            style="Status.TLabel",
            foreground=COLORS["success"],
        ).pack(side="left", padx=(0, 6))
        ttk.Label(
            status_bar,
            textvariable=self.status_var,
            style="Status.TLabel",
        ).pack(side="left")
        ttk.Label(
            status_bar,
            text="Python · Tkinter · SQLite",
            style="Status.TLabel",
        ).pack(side="right")

    def _switch(self, view: ttk.Frame) -> None:
        if self.current_view is not None:
            self.current_view.destroy()
        self.current_view = view
        view.pack(fill="both", expand=True)

    def show_login(self) -> None:
        self.current_user = None
        self._switch(LoginView(self))
        self.status_var.set("请选择角色并登录")

    def show_dashboard(self, user: User) -> None:
        self.current_user = user
        try:
            if user.role is UserRole.CUSTOMER:
                view = CustomerView(self, user)
            elif user.role is UserRole.MERCHANT:
                view = MerchantView(self, user)
            elif user.role is UserRole.COURIER:
                view = CourierView(self, user)
            elif user.role is UserRole.ADMIN:
                view = AdminView(self, user)
            else:  # pragma: no cover - 枚举穷举保护
                raise DomainError("未知角色")
        except DomainError as error:
            show_error(self, error)
            self.show_login()
            return
        except Exception as error:  # pragma: no cover - 防御性兜底
            show_error(self, f"页面加载失败：{error}")
            self.show_login()
            return
        self._switch(view)
        self.status_var.set(f"{user.role.value} {user.name} 已登录")

    def logout(self) -> None:
        if not messagebox.askyesno("退出登录", "确定退出当前账号吗？", parent=self):
            return
        self.show_login()

    def set_status(self, message: str) -> None:
        self.status_var.set(message)

    def _on_close(self) -> None:
        self.container.close()
        self.destroy()
