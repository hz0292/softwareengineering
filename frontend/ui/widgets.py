"""通用界面组件。"""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import Any, Callable, Sequence

from shared.domain.exceptions import DomainError
from shared.domain.money import Money
from frontend.ui.theme import COLORS, FONT_FAMILY


def show_error(parent: tk.Misc, error: Exception | str) -> None:
    """统一错误弹窗。"""
    text = str(error) if isinstance(error, Exception) else error
    messagebox.showerror("操作失败", text, parent=parent)


def show_info(parent: tk.Misc, message: str) -> None:
    """统一成功提示。"""
    messagebox.showinfo("提示", message, parent=parent)


def confirm(parent: tk.Misc, message: str) -> bool:
    """确认对话框。"""
    return bool(messagebox.askyesno("请确认", message, parent=parent))


def money(value: Money | int | None) -> str:
    """金额格式化。"""
    if value is None:
        return "-"
    if isinstance(value, int):
        value = Money.from_cents(value)
    return value.format()


def fmt_time(value: datetime | None, with_seconds: bool = False) -> str:
    """时间格式化。"""
    if value is None:
        return "-"
    return value.strftime("%Y-%m-%d %H:%M:%S" if with_seconds else "%Y-%m-%d %H:%M")


class ScrollableFrame(ttk.Frame):
    """带垂直滚动条的容器。"""

    def __init__(self, parent: tk.Misc, background: str | None = None) -> None:
        super().__init__(parent, style="TFrame")
        self.canvas = tk.Canvas(
            self,
            bg=background or COLORS["bg"],
            highlightthickness=0,
            borderwidth=0,
        )
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, style="TFrame")
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_wheel)
        self.canvas.bind("<Leave>", self._unbind_wheel)

    def _on_inner_configure(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)

    def _bind_wheel(self, _event: tk.Event) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _unbind_wheel(self, _event: tk.Event) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _on_wheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-event.delta / 120), "units")


class DataTable(ttk.Frame):
    """Treeview 表格封装，支持标签着色与选中行读取。"""

    def __init__(
        self,
        parent: tk.Misc,
        columns: Sequence[tuple[str, str, int, str]],
        height: int = 10,
    ) -> None:
        super().__init__(parent, style="TFrame")
        self.columns = list(columns)
        keys = [item[0] for item in self.columns]
        self.tree = ttk.Treeview(self, columns=keys, show="headings", height=height)
        for key, title, width, anchor in self.columns:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor=anchor, stretch=True)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.tag_configure("success", foreground=COLORS["success"])
        self.tree.tag_configure("danger", foreground=COLORS["danger"])
        self.tree.tag_configure("warning", foreground=COLORS["warning"])
        self.tree.tag_configure("muted", foreground=COLORS["muted"])
        self.tree.tag_configure("stripe", background=COLORS["stripe"])
        self._rows: list[dict[str, Any]] = []

    def set_rows(
        self,
        rows: Sequence[dict[str, Any]],
        tags: Sequence[str] | None = None,
    ) -> None:
        """替换全部数据。"""
        self.tree.delete(*self.tree.get_children())
        self._rows = list(rows)
        for index, row in enumerate(self._rows):
            values = [row.get(key, "") for key, _, _, _ in self.columns]
            row_tags: list[str] = []
            if index % 2 == 1:
                row_tags.append("stripe")
            tag = tags[index] if tags and index < len(tags) else ""
            if tag:
                row_tags.append(tag)
            self.tree.insert("", "end", iid=str(index), values=values, tags=tuple(row_tags))

    def selected(self) -> dict[str, Any] | None:
        """返回选中行数据。"""
        selection = self.tree.selection()
        if not selection:
            return None
        try:
            return self._rows[int(selection[0])]
        except (ValueError, IndexError):
            return None

    def selected_index(self) -> int | None:
        selection = self.tree.selection()
        return int(selection[0]) if selection else None

    def on_double_click(self, callback: Callable[[], None]) -> None:
        self.tree.bind("<Double-1>", lambda _event: callback())

    def clear(self) -> None:
        self.set_rows([])


class Card(ttk.Frame):
    """白底卡片容器。"""

    def __init__(self, parent: tk.Misc, padding: int = 14, width: int | None = None) -> None:
        super().__init__(parent, style="Panel.TFrame", padding=padding, width=width or 0)


class StatCard(Card):
    """统计数字卡片。"""

    def __init__(self, parent: tk.Misc, title: str, value: str = "-") -> None:
        super().__init__(parent, padding=18)
        accent = tk.Frame(self, bg=COLORS["primary"], height=3)
        accent.pack(fill="x", pady=(0, 12))
        ttk.Label(self, text=title, style="CardMuted.TLabel").pack(anchor="w")
        self.value_label = ttk.Label(
            self,
            text=value,
            style="Card.TLabel",
            font=(FONT_FAMILY, 24, "bold"),
        )
        self.value_label.pack(anchor="w", pady=(6, 0))

    def set_value(self, value: str) -> None:
        self.value_label.configure(text=value)


def section_title(parent: tk.Misc, text: str, subtitle: str = "") -> ttk.Frame:
    """区块标题。"""
    frame = ttk.Frame(parent, style="TFrame")
    ttk.Label(frame, text=text, style="H2.TLabel").pack(anchor="w")
    if subtitle:
        ttk.Label(frame, text=subtitle, style="Muted.TLabel").pack(anchor="w", pady=(2, 0))
    return frame


def form_row(
    parent: tk.Misc,
    label: str,
    widget: tk.Widget,
    label_width: int = 10,
) -> None:
    """表单行：左侧标签，右侧控件。"""
    row = ttk.Frame(parent, style="Card.TFrame")
    row.pack(fill="x", pady=4)
    ttk.Label(row, text=label, style="CardMuted.TLabel", width=label_width).pack(side="left")
    widget.pack(side="left", fill="x", expand=True)


def entry(parent: tk.Misc, width: int = 24) -> ttk.Entry:
    """创建输入框。"""
    return ttk.Entry(parent, width=width)


def text_area(
    parent: tk.Misc,
    height: int = 4,
    width: int = 48,
    **kwargs: Any,
) -> tk.Text:
    """创建与主题一致的多行文本框。"""
    return tk.Text(
        parent,
        height=height,
        width=width,
        font=(FONT_FAMILY, 10),
        relief="flat",
        borderwidth=0,
        highlightthickness=1,
        highlightbackground=COLORS["border"],
        highlightcolor=COLORS["primary"],
        background=COLORS["card"],
        foreground=COLORS["text"],
        insertbackground=COLORS["text"],
        padx=10,
        pady=8,
        wrap="word",
        **kwargs,
    )


def combo(
    parent: tk.Misc,
    values: Sequence[str],
    width: int = 18,
    state: str = "readonly",
) -> ttk.Combobox:
    """创建下拉框。"""
    widget = ttk.Combobox(parent, values=list(values), width=width, state=state)
    if values:
        widget.current(0)
    return widget


def labeled_combo(
    parent: tk.Misc,
    label: str,
    values: Sequence[str],
    width: int = 16,
) -> ttk.Combobox:
    """标签 + 下拉框，返回下拉框。"""
    ttk.Label(parent, text=label, style="Muted.TLabel").pack(side="left", padx=(0, 4))
    widget = combo(parent, values, width)
    widget.pack(side="left")
    return widget


def tag_for_status(status: str) -> str:
    """根据状态文案返回 Treeview 标签。"""
    if status in ("已完成", "已支付", "营业中", "已上架", "可售", "成功", "已退款", "已送达"):
        return "success"
    if status in ("已取消", "支付失败", "已关店", "售罄", "配送失败", "退款失败", "失败"):
        return "danger"
    if status in ("暂停营业", "待接单", "待支付", "待退款", "退款中", "待配送", "待分配", "配送异常"):
        return "warning"
    return "muted"


def safe_call(parent: tk.Misc, func: Callable[[], None]) -> None:
    """捕获业务异常并弹窗，避免界面崩溃。"""
    try:
        func()
    except DomainError as error:
        show_error(parent, error)
    except Exception as error:  # pragma: no cover - 防御性兜底
        show_error(parent, f"发生未预期错误：{error}")
