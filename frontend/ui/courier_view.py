"""配送端界面：抢单大厅与我的配送任务。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from shared.domain.enums import DeliveryStatus
from shared.domain.exceptions import DomainError
from shared.domain.models import DeliveryBoardItem, User
from frontend.ui.base_view import BaseView
from frontend.ui.dialogs import DeliveryFailDialog, OrderDetailDialog
from frontend.ui.theme import COLORS, FONT_FAMILY
from frontend.ui.widgets import (
    Card,
    DataTable,
    ScrollableFrame,
    confirm,
    fmt_time,
    show_error,
    show_info,
    tag_for_status,
)

_SORT_MAP = {"距离优先": "distance", "金额优先": "amount", "最新发布": "newest"}


class HallPanel(ttk.Frame):
    """待配送抢单大厅。"""

    def __init__(self, parent: tk.Misc, view: "CourierView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.area = tk.StringVar(value="全部区域")
        self.sort = tk.StringVar(value="距离优先")
        self.items: list[DeliveryBoardItem] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="区域", style="CardMuted.TLabel").pack(side="left")
        self.area_combo = ttk.Combobox(
            toolbar, textvariable=self.area, state="readonly", width=16
        )
        self.area_combo.pack(side="left", padx=(4, 12))
        self.area_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Label(toolbar, text="排序", style="CardMuted.TLabel").pack(side="left")
        sort_combo = ttk.Combobox(
            toolbar,
            values=list(_SORT_MAP.keys()),
            textvariable=self.sort,
            state="readonly",
            width=12,
        )
        sort_combo.pack(side="left", padx=(4, 12))
        sort_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Button(toolbar, text="刷新", command=self.refresh).pack(side="left")
        self.open_label = ttk.Label(toolbar, text="", style="CardMuted.TLabel")
        self.open_label.pack(side="right")
        ttk.Label(
            self,
            text="仅展示已出餐订单；抢单由服务端条件更新判定，先到先得。",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        self.scroll = ScrollableFrame(self, background=COLORS["bg"])
        self.scroll.pack(fill="both", expand=True, pady=(6, 0))

    def refresh(self) -> None:
        areas = ["全部区域", *self.container.delivery.list_areas()]
        self.area_combo.configure(values=list(dict.fromkeys(areas)))
        if self.area.get() not in areas:
            self.area.set("全部区域")
        area = None if self.area.get() == "全部区域" else self.area.get()
        try:
            self.items = self.container.delivery.board(
                self.user, area, _SORT_MAP.get(self.sort.get(), "distance")
            )
        except DomainError as error:
            show_error(self, error)
            return
        self.open_label.configure(text=f"开放抢单 {len(self.items)} 单")
        for child in self.scroll.inner.winfo_children():
            child.destroy()
        for index in range(2):
            self.scroll.inner.columnconfigure(index, weight=1)
        if not self.items:
            ttk.Label(
                self.scroll.inner,
                text="当前没有开放抢单的订单，稍后再来看看。",
                style="Muted.TLabel",
            ).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=30)
            return
        for index, item in enumerate(self.items):
            card = self._card(item)
            card.grid(
                row=index // 2, column=index % 2, sticky="nsew", padx=8, pady=8
            )

    def _card(self, item: DeliveryBoardItem) -> ttk.Frame:
        card = Card(self.scroll.inner, padding=14)
        top = ttk.Frame(card, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(
            top,
            text=item.order.order_no,
            style="Card.TLabel",
            font=(FONT_FAMILY, 12, "bold"),
        ).pack(side="left")
        ttk.Label(top, text=item.order.total_amount.format(), style="CardPrice.TLabel").pack(side="right")
        ttk.Label(
            card,
            text=f"取餐  {item.store.name}  ·  {item.store.address}",
            style="CardMuted.TLabel",
        ).pack(anchor="w", pady=(8, 2))
        ttk.Label(
            card,
            text=f"送达  {item.order.address_snapshot}",
            style="CardMuted.TLabel",
        ).pack(anchor="w", pady=(0, 6))
        meta = ttk.Frame(card, style="Card.TFrame")
        meta.pack(fill="x")
        ttk.Button(
            meta,
            text="抢单",
            style="Primary.TButton",
            command=lambda: self._grab(item.order.order_no),
        ).pack(side="right")
        ttk.Label(
            meta,
            text=f"距离 {item.task.distance_km:.2f} km   ·   {item.item_count} 件商品   ·   下单 {fmt_time(item.order.created_at)}",
            style="CardMuted.TLabel",
        ).pack(side="left")
        return card

    def _grab(self, order_no: str) -> None:
        if not confirm(self, f"确认抢单 {order_no} 吗？"):
            return
        try:
            self.container.delivery.grab(self.user, order_no)
        except DomainError as error:
            show_error(self, error)
            self.refresh()
            return
        show_info(self, "抢单成功，请及时到店取餐")
        self.view.refresh()
        self.view.notebook.select(self.view.tasks)


class TasksPanel(ttk.Frame):
    """我的配送任务。"""

    def __init__(self, parent: tk.Misc, view: "CourierView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.status = tk.StringVar(value="全部任务")
        self.items: list[DeliveryBoardItem] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="状态", style="CardMuted.TLabel").pack(side="left")
        status_combo = ttk.Combobox(
            toolbar,
            values=[
                "全部任务",
                DeliveryStatus.PENDING_ACCEPT.value,
                DeliveryStatus.PENDING_PICKUP.value,
                DeliveryStatus.DELIVERING.value,
                DeliveryStatus.COMPLETED.value,
                DeliveryStatus.FAILED.value,
            ],
            textvariable=self.status,
            state="readonly",
            width=12,
        )
        status_combo.pack(side="left", padx=(4, 12))
        status_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Button(toolbar, text="刷新", command=self.refresh).pack(side="left")
        self.summary = ttk.Label(toolbar, text="", style="Muted.TLabel")
        self.summary.pack(side="right")

        self.table = DataTable(
            self,
            [
                ("order_no", "订单号", 200, "w"),
                ("store", "店铺", 160, "w"),
                ("status", "任务状态", 85, "center"),
                ("address", "送达地址", 230, "w"),
                ("distance", "距离", 65, "e"),
                ("accepted", "接单时间", 125, "w"),
                ("picked", "取餐时间", 125, "w"),
                ("delivered", "送达时间", 125, "w"),
            ],
            height=13,
        )
        self.table.pack(fill="both", expand=True, pady=(10, 0))
        self.table.on_double_click(self._detail)
        actions = ttk.Frame(self, style="TFrame")
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="确认取餐", style="Primary.TButton", command=self._pickup).pack(side="left")
        ttk.Button(actions, text="确认送达", command=self._deliver).pack(side="left", padx=6)
        ttk.Button(actions, text="配送失败", command=self._fail).pack(side="left")
        ttk.Button(actions, text="查看详情", command=self._detail).pack(side="left", padx=6)
        ttk.Label(
            actions,
            text="只能操作指派给自己的任务；失败需填写原因并选择重派或取消退款。",
            style="Muted.TLabel",
        ).pack(side="right")

    def refresh(self) -> None:
        statuses = None
        if self.status.get() != "全部任务":
            statuses = [DeliveryStatus.from_value(self.status.get())]
        try:
            self.items = self.container.delivery.my_tasks(self.user, statuses)
        except DomainError as error:
            show_error(self, error)
            return
        rows = []
        tags = []
        for item in self.items:
            task = item.task
            rows.append(
                {
                    "order_no": task.order_no,
                    "store": item.store.name,
                    "status": task.status.value,
                    "address": item.order.address_snapshot,
                    "distance": f"{task.distance_km:.2f}",
                    "accepted": fmt_time(task.accepted_at),
                    "picked": fmt_time(task.picked_at),
                    "delivered": fmt_time(task.delivered_at),
                }
            )
            tags.append(tag_for_status(task.status.value))
        self.table.set_rows(rows, tags)
        self.summary.configure(text=f"共 {len(rows)} 条任务")

    def _selected(self) -> DeliveryBoardItem | None:
        row = self.table.selected()
        if row is None:
            show_error(self, "请先选择配送任务")
            return None
        for item in self.items:
            if item.task.order_no == row["order_no"]:
                return item
        return None

    def _pickup(self) -> None:
        item = self._selected()
        if item is None:
            return
        try:
            self.container.delivery.pickup(self.user, item.task.order_no)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "已确认取餐，开始配送")
        self.view.refresh()

    def _deliver(self) -> None:
        item = self._selected()
        if item is None:
            return
        if not confirm(self, f"确认订单 {item.task.order_no} 已送达吗？"):
            return
        try:
            self.container.delivery.deliver(self.user, item.task.order_no)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "订单已完成")
        self.view.refresh()

    def _fail(self) -> None:
        item = self._selected()
        if item is None:
            return
        result = DeliveryFailDialog(self).show_modal()
        if not result:
            return
        reason, action = result
        try:
            self.container.delivery.fail(self.user, item.task.order_no, reason, action)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "配送失败已登记")
        self.view.refresh()

    def _detail(self) -> None:
        item = self._selected()
        if item is None:
            return
        OrderDetailDialog(
            self, self.container, self.user, item.task.order_no
        ).show_modal()


class CourierView(BaseView):
    """配送端主界面。"""

    def __init__(self, app: Any, user: User) -> None:
        super().__init__(app, user, "配送端 · 履约", "抢单、取餐、送达与异常登记")
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        self.hall = HallPanel(self.notebook, self)
        self.tasks = TasksPanel(self.notebook, self)
        self.notebook.add(self.hall, text="抢单大厅")
        self.notebook.add(self.tasks, text="我的配送任务")

    def refresh(self) -> None:
        self.hall.refresh()
        self.tasks.refresh()
