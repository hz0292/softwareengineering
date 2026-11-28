"""带统一页头的视图基类。"""

from __future__ import annotations

from tkinter import ttk
from typing import Any

from shared.domain.models import User


class BaseView(ttk.Frame):
    """所有角色首页的基类。"""

    def __init__(self, app: Any, user: User, title: str, subtitle: str = "") -> None:
        super().__init__(app, style="TFrame")
        self.app = app
        self.container = app.container
        self.user = user
        self.title = title
        self.subtitle = subtitle
        self._build_header()
        self.body = ttk.Frame(self, style="TFrame", padding=(24, 18))
        self.body.pack(fill="both", expand=True)

    def _build_header(self) -> None:
        header = ttk.Frame(self, style="Header.TFrame", padding=(24, 16))
        header.pack(fill="x")
        left = ttk.Frame(header, style="Header.TFrame")
        left.pack(side="left")
        ttk.Label(
            left,
            text=self.title,
            style="Title.TLabel",
            font=("Microsoft YaHei UI", 18, "bold"),
        ).pack(anchor="w")
        if self.subtitle:
            ttk.Label(
                left,
                text=self.subtitle,
                style="HeaderMuted.TLabel",
            ).pack(anchor="w", pady=(4, 0))
        right = ttk.Frame(header, style="Header.TFrame")
        right.pack(side="right")
        ttk.Label(
            right,
            text=f"{self.user.role.value} · {self.user.display_name}",
            style="Badge.TLabel",
        ).pack(side="left", padx=(0, 12))
        ttk.Button(
            right,
            text="退出登录",
            style="HeaderGhost.TButton",
            command=self.app.logout,
        ).pack(side="left")
        ttk.Frame(self, style="Divider.TFrame", height=1).pack(fill="x")

    def refresh(self) -> None:
        """刷新页面数据，子类覆写。"""

    def notify(self, message: str) -> None:
        """通过应用状态栏提示。"""
        self.app.set_status(message)
