"""界面主题与 ttk 样式。

配色以暖白与珊瑚色为主，减弱纯白与高饱和蓝色带来的生硬感；
同时通过 DPI 感知、统一字号和更大的留白，让界面在高分屏上保持清晰。
"""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from tkinter import ttk

FONT_FAMILY = "Microsoft YaHei UI"
COLORS = {
    "bg": "#F6F5F1",
    "card": "#FFFFFF",
    "card_alt": "#FBFAF7",
    "header": "#FFFFFF",
    "text": "#272B33",
    "muted": "#7E8493",
    "border": "#E8E4DC",
    "primary": "#E56A4B",
    "primary_dark": "#CC5639",
    "accent": "#2F9E8F",
    "success": "#2F8A61",
    "warning": "#B9781F",
    "danger": "#C05252",
    "soft_primary": "#FDEFEA",
    "soft_green": "#EAF6EF",
    "soft_red": "#FBEDED",
    "soft_amber": "#FCF3E4",
    "table_head": "#F7F5F0",
    "stripe": "#FCFBF8",
    "status": "#F1EFEA",
}


def enable_high_dpi() -> None:
    """在创建 Tk 窗口前声明 DPI 感知，避免 Windows 拉伸导致字体发虚。"""
    if sys.platform != "win32":
        return
    try:
        # 2 = PER_MONITOR_AWARE_V2（Win8.1+），失败则回退到系统级 DPI 感知
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:  # pragma: no cover - 老版本 Windows 回退
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # pragma: no cover - 非 Windows 或受限环境
        pass


def setup_theme(root: tk.Tk) -> None:
    """配置全局字体、颜色与控件样式。"""
    root.configure(bg=COLORS["bg"])
    root.option_add("*tearOff", False)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:  # pragma: no cover - 主题不可用时保持默认
        pass

    # 基础字体与容器
    style.configure(
        ".",
        font=(FONT_FAMILY, 10),
        background=COLORS["bg"],
        foreground=COLORS["text"],
    )
    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Card.TFrame", background=COLORS["card"])
    style.configure(
        "Panel.TFrame",
        background=COLORS["card"],
        relief="solid",
        borderwidth=1,
        bordercolor=COLORS["border"],
        lightcolor=COLORS["border"],
        darkcolor=COLORS["border"],
    )
    style.configure(
        "Header.TFrame",
        background=COLORS["header"],
        relief="flat",
        borderwidth=0,
    )
    style.configure("Status.TFrame", background=COLORS["status"])
    style.configure("Soft.TFrame", background=COLORS["soft_primary"])
    style.configure("Divider.TFrame", background=COLORS["border"])

    # 文本
    style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"])
    style.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["text"])
    style.configure("Header.TLabel", background=COLORS["header"], foreground=COLORS["text"])
    style.configure("HeaderMuted.TLabel", background=COLORS["header"], foreground=COLORS["muted"])
    style.configure("Soft.TLabel", background=COLORS["soft_primary"], foreground=COLORS["text"])
    style.configure("SoftMuted.TLabel", background=COLORS["soft_primary"], foreground=COLORS["muted"])
    style.configure(
        "Brand.TLabel",
        background=COLORS["soft_primary"],
        foreground=COLORS["primary_dark"],
        font=(FONT_FAMILY, 10, "bold"),
    )
    style.configure(
        "BrandTitle.TLabel",
        background=COLORS["soft_primary"],
        foreground=COLORS["text"],
        font=(FONT_FAMILY, 28, "bold"),
    )
    style.configure(
        "BrandMuted.TLabel",
        background=COLORS["soft_primary"],
        foreground=COLORS["muted"],
        font=(FONT_FAMILY, 11),
    )
    style.configure(
        "BrandItem.TLabel",
        background=COLORS["soft_primary"],
        foreground=COLORS["text"],
        font=(FONT_FAMILY, 10),
    )
    style.configure("Status.TLabel", background=COLORS["status"], foreground=COLORS["muted"])
    style.configure("H1.TLabel", font=(FONT_FAMILY, 20, "bold"))
    style.configure("H2.TLabel", font=(FONT_FAMILY, 14, "bold"))
    style.configure("H3.TLabel", font=(FONT_FAMILY, 11, "bold"))
    style.configure(
        "Title.TLabel",
        background=COLORS["header"],
        foreground=COLORS["text"],
        font=(FONT_FAMILY, 18, "bold"),
    )
    style.configure("Muted.TLabel", foreground=COLORS["muted"])
    style.configure("CardMuted.TLabel", background=COLORS["card"], foreground=COLORS["muted"])
    style.configure("Price.TLabel", foreground=COLORS["primary"], font=(FONT_FAMILY, 13, "bold"))
    style.configure(
        "CardPrice.TLabel",
        background=COLORS["card"],
        foreground=COLORS["primary"],
        font=(FONT_FAMILY, 13, "bold"),
    )
    style.configure("Success.TLabel", foreground=COLORS["success"])
    style.configure("Warning.TLabel", foreground=COLORS["warning"])
    style.configure("Danger.TLabel", foreground=COLORS["danger"])
    style.configure("CardSuccess.TLabel", background=COLORS["card"], foreground=COLORS["success"])
    style.configure("CardDanger.TLabel", background=COLORS["card"], foreground=COLORS["danger"])
    style.configure("CardWarning.TLabel", background=COLORS["card"], foreground=COLORS["warning"])
    style.configure(
        "Badge.TLabel",
        background=COLORS["soft_primary"],
        foreground=COLORS["primary_dark"],
        font=(FONT_FAMILY, 9, "bold"),
        padding=(10, 4),
    )

    # 按钮：主按钮使用珊瑚色，普通按钮保持低对比度
    style.configure(
        "TButton",
        padding=(14, 7),
        font=(FONT_FAMILY, 10),
        background=COLORS["card"],
        foreground=COLORS["text"],
        borderwidth=1,
        bordercolor=COLORS["border"],
        lightcolor=COLORS["border"],
        darkcolor=COLORS["border"],
        relief="flat",
    )
    style.map(
        "TButton",
        background=[("active", COLORS["card_alt"]), ("pressed", COLORS["soft_primary"])],
        bordercolor=[("active", COLORS["primary"])],
        foreground=[("disabled", COLORS["muted"])],
    )
    style.configure(
        "Primary.TButton",
        background=COLORS["primary"],
        foreground="#FFFFFF",
        borderwidth=0,
        padding=(18, 8),
        font=(FONT_FAMILY, 10, "bold"),
    )
    style.map(
        "Primary.TButton",
        background=[
            ("active", COLORS["primary_dark"]),
            ("pressed", COLORS["primary_dark"]),
            ("disabled", "#EFC9BE"),
        ],
        foreground=[("disabled", "#FFF7F4")],
    )
    style.configure(
        "Danger.TButton",
        background=COLORS["soft_red"],
        foreground=COLORS["danger"],
        borderwidth=0,
        padding=(14, 7),
    )
    style.map("Danger.TButton", background=[("active", "#F6DDDD")])
    style.configure(
        "Ghost.TButton",
        background=COLORS["bg"],
        foreground=COLORS["muted"],
        borderwidth=0,
        padding=(12, 6),
    )
    style.map(
        "Ghost.TButton",
        background=[("active", COLORS["card_alt"])],
        foreground=[("active", COLORS["text"])],
    )
    style.configure(
        "HeaderGhost.TButton",
        background=COLORS["header"],
        foreground=COLORS["muted"],
        borderwidth=0,
        padding=(12, 6),
    )
    style.map(
        "HeaderGhost.TButton",
        background=[("active", COLORS["soft_primary"])],
        foreground=[("active", COLORS["primary_dark"])],
    )
    style.configure("Card.TButton", background=COLORS["card"], borderwidth=0)
    style.configure(
        "Login.TButton",
        background=COLORS["primary"],
        foreground="#FFFFFF",
        borderwidth=0,
        padding=(18, 11),
        font=(FONT_FAMILY, 11, "bold"),
    )
    style.map(
        "Login.TButton",
        background=[("active", COLORS["primary_dark"]), ("pressed", COLORS["primary_dark"])],
    )

    # 输入控件
    style.configure(
        "TEntry",
        padding=(9, 6),
        fieldbackground=COLORS["card"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["border"],
        darkcolor=COLORS["border"],
        insertcolor=COLORS["text"],
    )
    style.map(
        "TEntry",
        bordercolor=[("focus", COLORS["primary"])],
        lightcolor=[("focus", COLORS["primary"])],
        darkcolor=[("focus", COLORS["primary"])],
    )
    style.configure(
        "TCombobox",
        padding=(8, 5),
        fieldbackground=COLORS["card"],
        background=COLORS["card"],
        foreground=COLORS["text"],
        arrowcolor=COLORS["muted"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["border"],
        darkcolor=COLORS["border"],
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", COLORS["card"])],
        bordercolor=[("focus", COLORS["primary"])],
        lightcolor=[("focus", COLORS["primary"])],
        darkcolor=[("focus", COLORS["primary"])],
        selectbackground=[("readonly", COLORS["soft_primary"])],
        selectforeground=[("readonly", COLORS["text"])],
    )
    style.configure(
        "TSpinbox",
        padding=(6, 5),
        fieldbackground=COLORS["card"],
        foreground=COLORS["text"],
        bordercolor=COLORS["border"],
        lightcolor=COLORS["border"],
        darkcolor=COLORS["border"],
        arrowcolor=COLORS["muted"],
    )
    style.configure("TRadiobutton", background=COLORS["bg"], foreground=COLORS["text"])
    style.map("TRadiobutton", background=[("active", COLORS["bg"])])
    style.configure("Card.TRadiobutton", background=COLORS["card"], foreground=COLORS["text"])
    style.map("Card.TRadiobutton", background=[("active", COLORS["card"])])
    style.configure("TCheckbutton", background=COLORS["bg"], foreground=COLORS["text"])

    # 标签页：去掉硬边框，选中项用暖色底和主色文字
    style.configure("TNotebook", background=COLORS["bg"], borderwidth=0, tabmargins=(0, 0, 0, 10))
    style.configure(
        "TNotebook.Tab",
        padding=(20, 10),
        font=(FONT_FAMILY, 10, "bold"),
        background=COLORS["bg"],
        foreground=COLORS["muted"],
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", COLORS["card"]), ("active", COLORS["card_alt"])],
        foreground=[("selected", COLORS["primary_dark"]), ("active", COLORS["text"])],
    )

    # 表格：温和的表头、斑马纹与更宽松的行高
    style.configure(
        "Treeview",
        rowheight=34,
        background=COLORS["card"],
        fieldbackground=COLORS["card"],
        foreground=COLORS["text"],
        borderwidth=0,
        font=(FONT_FAMILY, 10),
    )
    style.configure(
        "Treeview.Heading",
        font=(FONT_FAMILY, 10, "bold"),
        background=COLORS["table_head"],
        foreground=COLORS["muted"],
        relief="flat",
        padding=(8, 8),
        borderwidth=0,
    )
    style.map(
        "Treeview.Heading",
        background=[("active", COLORS["soft_primary"])],
        foreground=[("active", COLORS["primary_dark"])],
    )
    style.map(
        "Treeview",
        background=[("selected", COLORS["soft_primary"])],
        foreground=[("selected", COLORS["primary_dark"])],
    )

    # 其他
    style.configure(
        "TLabelframe",
        background=COLORS["card"],
        relief="solid",
        borderwidth=1,
        bordercolor=COLORS["border"],
        lightcolor=COLORS["border"],
        darkcolor=COLORS["border"],
    )
    style.configure("TLabelframe.Label", background=COLORS["card"], font=(FONT_FAMILY, 10, "bold"))
    style.configure("TSeparator", background=COLORS["border"])
    style.configure(
        "Vertical.TScrollbar",
        background=COLORS["border"],
        troughcolor=COLORS["card"],
        bordercolor=COLORS["card"],
        arrowcolor=COLORS["muted"],
        width=10,
    )
