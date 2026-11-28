"""登录页。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from shared.domain.enums import UserRole
from shared.domain.exceptions import DomainError
from frontend.ui.theme import COLORS, FONT_FAMILY
from frontend.ui.widgets import show_error


class LoginView(ttk.Frame):
    """账号密码 + 角色选择的登录页。"""

    _DEMO_ACCOUNTS = {
        UserRole.CUSTOMER: "customer1",
        UserRole.MERCHANT: "merchant1",
        UserRole.COURIER: "courier1",
        UserRole.ADMIN: "admin",
    }

    def __init__(self, app: Any) -> None:
        super().__init__(app, style="TFrame")
        self.app = app
        self.container = app.container
        self.account_var = tk.StringVar(value="customer1")
        self.password_var = tk.StringVar(value="123456")
        self.role_var = tk.StringVar(value=UserRole.CUSTOMER.value)
        self._build()

    def _build(self) -> None:
        self.columnconfigure(0, weight=5, uniform="login")
        self.columnconfigure(1, weight=6, uniform="login")
        self.rowconfigure(0, weight=1)

        brand = tk.Frame(self, bg=COLORS["soft_primary"])
        brand.grid(row=0, column=0, sticky="nsew")
        brand_inner = ttk.Frame(brand, style="Soft.TFrame", padding=(64, 64))
        brand_inner.pack(fill="both", expand=True)
        logo = tk.Canvas(
            brand_inner,
            width=70,
            height=70,
            bg=COLORS["soft_primary"],
            highlightthickness=0,
        )
        logo.create_oval(2, 2, 68, 68, fill=COLORS["card"], outline="")
        logo.create_text(
            35,
            35,
            text="食",
            fill=COLORS["primary"],
            font=(FONT_FAMILY, 22, "bold"),
        )
        logo.pack(anchor="w")
        ttk.Label(brand_inner, text="外卖 · 一站式履约", style="Brand.TLabel").pack(
            anchor="w", pady=(20, 12)
        )
        ttk.Label(
            brand_inner,
            text="外卖点餐\n与配送系统",
            style="BrandTitle.TLabel",
            justify="left",
        ).pack(anchor="w")
        ttk.Label(
            brand_inner,
            text="从点餐、出餐到配送与监管，\n把一单外卖的完整旅程放进一个桌面应用。",
            style="BrandMuted.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(16, 28))
        for line in (
            "顾客：浏览菜品、下单支付与订单跟踪",
            "商家：接单出餐、菜品维护与配送安排",
            "骑手：抢单取餐、送达与异常处理",
            "平台：店铺监管、日志审计与经营统计",
        ):
            row = ttk.Frame(brand_inner, style="Soft.TFrame")
            row.pack(anchor="w", pady=4)
            ttk.Label(
                row,
                text="●",
                style="Brand.TLabel",
                foreground=COLORS["primary"],
            ).pack(side="left", padx=(0, 8))
            ttk.Label(row, text=line, style="BrandItem.TLabel").pack(side="left")

        right = ttk.Frame(self, style="TFrame")
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        card = ttk.Frame(right, style="Panel.TFrame")
        card.grid(row=0, column=0)
        tk.Frame(card, bg=COLORS["primary"], height=5).pack(fill="x")
        content = ttk.Frame(card, style="Card.TFrame", padding=(46, 38))
        content.pack(fill="both", expand=True)

        ttk.Label(
            content,
            text="欢迎回来",
            style="Card.TLabel",
            font=(FONT_FAMILY, 20, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            content,
            text="登录后继续处理今天的订单",
            style="CardMuted.TLabel",
        ).pack(anchor="w", pady=(4, 22))

        ttk.Label(content, text="账号", style="CardMuted.TLabel").pack(anchor="w")
        account = ttk.Entry(content, textvariable=self.account_var, width=34)
        account.pack(fill="x", pady=(6, 14))

        ttk.Label(content, text="密码", style="CardMuted.TLabel").pack(anchor="w")
        password = ttk.Entry(content, textvariable=self.password_var, show="*", width=34)
        password.pack(fill="x", pady=(6, 14))

        ttk.Label(content, text="登录角色", style="CardMuted.TLabel").pack(anchor="w")
        role_frame = ttk.Frame(content, style="Card.TFrame")
        role_frame.pack(fill="x", pady=(8, 22))
        for index, role in enumerate(UserRole):
            ttk.Radiobutton(
                role_frame,
                text=role.value,
                value=role.value,
                variable=self.role_var,
                command=self._fill_account,
                style="Card.TRadiobutton",
            ).grid(row=index // 2, column=index % 2, sticky="w", padx=(0, 30), pady=5)

        login_button = ttk.Button(
            content, text="登 录", style="Login.TButton", command=self._login
        )
        login_button.pack(fill="x", pady=(2, 18))

        hint = ttk.Frame(content, style="Soft.TFrame", padding=(14, 10))
        hint.pack(fill="x")
        ttk.Label(
            hint,
            text="演示账号：customer1 / merchant1 / courier1 / admin",
            style="SoftMuted.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            hint,
            text="统一密码：123456",
            style="SoftMuted.TLabel",
        ).pack(anchor="w", pady=(3, 0))
        account.focus_set()
        account.bind("<Return>", lambda _event: self._login())
        password.bind("<Return>", lambda _event: self._login())

    def _fill_account(self) -> None:
        role = UserRole.from_value(self.role_var.get())
        self.account_var.set(self._DEMO_ACCOUNTS[role])

    def _login(self) -> None:
        try:
            role = UserRole.from_value(self.role_var.get())
            user = self.container.auth.login(
                self.account_var.get(), self.password_var.get(), role
            )
        except DomainError as error:
            show_error(self, error)
            return
        except Exception as error:  # pragma: no cover - 防御性兜底
            show_error(self, f"登录失败：{error}")
            return
        self.app.show_dashboard(user)
