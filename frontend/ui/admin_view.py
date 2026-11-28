"""平台管理后台：监管、审计与统计。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from shared.domain.enums import (
    DishSupervisionAction,
    OrderStatus,
    ShelfStatus,
    SupervisionAction,
)
from shared.domain.exceptions import DomainError
from shared.domain.models import Dish, Order, Store, User
from frontend.ui.base_view import BaseView
from frontend.ui.dialogs import OrderDetailDialog, ReasonDialog
from frontend.ui.theme import FONT_FAMILY
from frontend.ui.widgets import (
    Card,
    DataTable,
    StatCard,
    fmt_time,
    show_error,
    show_info,
    tag_for_status,
)


class SupervisionPanel(ttk.Frame):
    """店铺与菜品监管。"""

    def __init__(self, parent: tk.Misc, view: "AdminView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.keyword = tk.StringVar()
        self.shelf = tk.StringVar(value="全部状态")
        self.stores: list[Store] = []
        self.dishes: list[Dish] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="店铺/菜品关键词", style="CardMuted.TLabel").pack(side="left")
        keyword = ttk.Entry(toolbar, textvariable=self.keyword, width=24)
        keyword.pack(side="left", padx=(4, 12))
        keyword.bind("<Return>", lambda _event: self.refresh())
        ttk.Label(toolbar, text="菜品上架状态", style="CardMuted.TLabel").pack(side="left")
        shelf_combo = ttk.Combobox(
            toolbar,
            values=["全部状态", *[item.value for item in ShelfStatus]],
            textvariable=self.shelf,
            state="readonly",
            width=10,
        )
        shelf_combo.pack(side="left", padx=(4, 12))
        shelf_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Button(toolbar, text="查询", command=self.refresh).pack(side="left")
        ttk.Button(toolbar, text="刷新", command=self.refresh).pack(side="left", padx=6)
        ttk.Label(
            self,
            text="三级处置：暂停营业、关闭店铺、恢复营业；处置原因必填并写入日志。",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        ttk.Label(self, text="店铺监管", style="H2.TLabel").pack(anchor="w", pady=(10, 4))
        self.store_table = DataTable(
            self,
            [
                ("name", "店铺", 190, "w"),
                ("merchant", "商家", 80, "w"),
                ("status", "状态", 80, "center"),
                ("sales", "累计销量", 80, "e"),
                ("violation", "违规次数", 80, "center"),
                ("address", "地址", 260, "w"),
            ],
            height=7,
        )
        self.store_table.pack(fill="x")
        self.store_table.tree.bind("<<TreeviewSelect>>", lambda _event: self._load_store_dishes())
        store_actions = ttk.Frame(self, style="TFrame")
        store_actions.pack(fill="x", pady=(6, 0))
        ttk.Button(
            store_actions,
            text="暂停营业",
            command=lambda: self._store_action(SupervisionAction.SUSPEND),
        ).pack(side="left")
        ttk.Button(
            store_actions,
            text="关闭店铺",
            style="Danger.TButton",
            command=lambda: self._store_action(SupervisionAction.CLOSE),
        ).pack(side="left", padx=6)
        ttk.Button(
            store_actions,
            text="恢复营业",
            command=lambda: self._store_action(SupervisionAction.RESUME),
        ).pack(side="left")
        ttk.Button(
            store_actions, text="查看该店菜品", command=self._load_store_dishes
        ).pack(side="left", padx=6)

        ttk.Label(self, text="菜品监管", style="H2.TLabel").pack(anchor="w", pady=(12, 4))
        self.dish_table = DataTable(
            self,
            [
                ("name", "菜品", 180, "w"),
                ("store", "店铺", 180, "w"),
                ("category", "分类", 80, "w"),
                ("price", "单价", 80, "e"),
                ("stock", "库存", 60, "center"),
                ("shelf", "上架状态", 80, "center"),
                ("sold_out", "售罄", 55, "center"),
                ("sales", "销量", 60, "center"),
            ],
            height=8,
        )
        self.dish_table.pack(fill="both", expand=True)
        dish_actions = ttk.Frame(self, style="TFrame")
        dish_actions.pack(fill="x", pady=(6, 0))
        ttk.Button(
            dish_actions,
            text="下架菜品",
            style="Danger.TButton",
            command=lambda: self._dish_action(DishSupervisionAction.OFF_SHELF),
        ).pack(side="left")
        ttk.Button(
            dish_actions,
            text="恢复上架",
            command=lambda: self._dish_action(DishSupervisionAction.ON_SHELF),
        ).pack(side="left", padx=6)
        ttk.Button(dish_actions, text="刷新菜品", command=self._load_store_dishes).pack(
            side="left"
        )

    def refresh(self) -> None:
        keyword = self.keyword.get().strip()
        try:
            self.stores = self.container.admin.list_stores(keyword)
        except DomainError as error:
            show_error(self, error)
            return
        rows = []
        tags = []
        for store in self.stores:
            merchant = self.container.users.get(store.merchant_id)
            rows.append(
                {
                    "store_id": store.store_id,
                    "name": store.name,
                    "merchant": merchant.name if merchant else "-",
                    "status": store.status.value,
                    "sales": store.sales,
                    "violation": store.violation_count,
                    "address": store.address,
                }
            )
            tags.append(tag_for_status(store.status.value))
        self.store_table.set_rows(rows, tags)
        if self.stores and self.store_table.selected() is None:
            self.store_table.tree.selection_set("0")
        self._load_store_dishes()

    def _selected_store(self) -> Store | None:
        row = self.store_table.selected()
        if row is None:
            return None
        for store in self.stores:
            if store.store_id == row["store_id"]:
                return store
        return None

    def _load_store_dishes(self) -> None:
        store = self._selected_store()
        shelf = None
        if self.shelf.get() != "全部状态":
            shelf = ShelfStatus.from_value(self.shelf.get())
        try:
            if store is None:
                self.dishes = self.container.admin.list_dishes(
                    self.keyword.get().strip(), None, shelf
                )
            else:
                self.dishes = self.container.admin.list_dishes(
                    self.keyword.get().strip(), store.store_id, shelf
                )
        except DomainError as error:
            show_error(self, error)
            return
        rows = []
        tags = []
        for dish in self.dishes:
            rows.append(
                {
                    "dish_id": dish.dish_id,
                    "name": dish.name,
                    "store": dish.store_name or (store.name if store else "-"),
                    "category": dish.category_name,
                    "price": dish.price.format(),
                    "stock": dish.stock,
                    "shelf": dish.shelf_status.value,
                    "sold_out": "是" if dish.sold_out else "否",
                    "sales": dish.sales,
                }
            )
            tags.append("danger" if dish.shelf_status is ShelfStatus.OFF_SHELF else "")
        self.dish_table.set_rows(rows, tags)

    def _store_action(self, action: SupervisionAction) -> None:
        store = self._selected_store()
        if store is None:
            show_error(self, "请先选择店铺")
            return
        if action is SupervisionAction.RESUME:
            reason = ReasonDialog(
                self, action.value, "请输入恢复营业的说明（必填）"
            ).show_modal()
        else:
            reason = ReasonDialog(
                self, action.value, f"请输入对「{store.name}」{action.value}的原因（必填）"
            ).show_modal()
        if not reason:
            return
        try:
            self.container.admin.supervise_store(
                self.user, store.store_id, action, reason
            )
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, f"已{action.value}")
        self.refresh()

    def _dish_action(self, action: DishSupervisionAction) -> None:
        row = self.dish_table.selected()
        if row is None:
            show_error(self, "请先选择菜品")
            return
        reason = ReasonDialog(
            self, action.value, f"请输入对「{row['name']}」{action.value}的原因（必填）"
        ).show_modal()
        if not reason:
            return
        try:
            self.container.admin.supervise_dish(
                self.user, row["dish_id"], action, reason
            )
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, f"已{action.value}")
        self._load_store_dishes()


class AuditPanel(ttk.Frame):
    """订单查询、状态轨迹与操作日志。"""

    def __init__(self, parent: tk.Misc, view: "AdminView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.keyword = tk.StringVar()
        self.status = tk.StringVar(value="全部状态")
        start, end = self.container.stats.default_range(30)
        self.from_var = tk.StringVar(value=start)
        self.to_var = tk.StringVar(value=end)
        self.orders: list[Order] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="订单/店铺/顾客", style="CardMuted.TLabel").pack(side="left")
        keyword = ttk.Entry(toolbar, textvariable=self.keyword, width=18)
        keyword.pack(side="left", padx=(4, 10))
        keyword.bind("<Return>", lambda _event: self.refresh())
        ttk.Label(toolbar, text="状态", style="CardMuted.TLabel").pack(side="left")
        status_combo = ttk.Combobox(
            toolbar,
            values=["全部状态", *[item.value for item in OrderStatus]],
            textvariable=self.status,
            state="readonly",
            width=10,
        )
        status_combo.pack(side="left", padx=(4, 10))
        status_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Label(toolbar, text="开始", style="CardMuted.TLabel").pack(side="left")
        ttk.Entry(toolbar, textvariable=self.from_var, width=11).pack(side="left", padx=(4, 4))
        ttk.Label(toolbar, text="至", style="CardMuted.TLabel").pack(side="left")
        ttk.Entry(toolbar, textvariable=self.to_var, width=11).pack(side="left", padx=(4, 10))
        ttk.Button(toolbar, text="查询", command=self.refresh).pack(side="left")
        ttk.Button(toolbar, text="处理超时订单", command=self._timeout).pack(side="right")
        ttk.Label(
            toolbar,
            text="日志只读，不可修改或删除。",
            style="CardMuted.TLabel",
        ).pack(side="right", padx=(0, 14))

        self.order_table = DataTable(
            self,
            [
                ("order_no", "订单号", 200, "w"),
                ("store", "店铺", 160, "w"),
                ("customer", "顾客", 70, "w"),
                ("created", "下单时间", 125, "w"),
                ("total", "金额", 85, "e"),
                ("status", "订单状态", 80, "center"),
                ("payment", "支付", 75, "center"),
                ("refund", "退款", 75, "center"),
            ],
            height=7,
        )
        self.order_table.pack(fill="x", pady=(10, 0))
        self.order_table.tree.bind("<<TreeviewSelect>>", lambda _event: self._load_changes())
        self.order_table.on_double_click(self._detail)

        bottom = ttk.Frame(self, style="TFrame")
        bottom.pack(fill="both", expand=True, pady=(10, 0))
        left = Card(bottom, padding=10)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        ttk.Label(left, text="订单状态变更记录", style="Card.TLabel", font=(FONT_FAMILY, 12, "bold")).pack(anchor="w")
        self.change_table = DataTable(
            left,
            [
                ("time", "时间", 130, "w"),
                ("from", "变更前", 70, "center"),
                ("to", "变更后", 70, "center"),
                ("operator", "操作人", 80, "w"),
                ("reason", "原因", 160, "w"),
            ],
            height=6,
        )
        self.change_table.pack(fill="both", expand=True, pady=(6, 0))

        right = Card(bottom, padding=10)
        right.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(right, style="Card.TFrame")
        header.pack(fill="x")
        ttk.Label(header, text="操作日志", style="Card.TLabel", font=(FONT_FAMILY, 12, "bold")).pack(side="left")
        ttk.Button(header, text="刷新日志", command=self._load_logs).pack(side="right")
        self.log_table = DataTable(
            right,
            [
                ("time", "时间", 130, "w"),
                ("operator", "操作人", 70, "w"),
                ("target", "对象", 100, "w"),
                ("action", "动作", 100, "w"),
                ("result", "结果", 60, "center"),
                ("reason", "原因", 140, "w"),
            ],
            height=6,
        )
        self.log_table.pack(fill="both", expand=True, pady=(6, 0))

    def refresh(self) -> None:
        status = None
        if self.status.get() != "全部状态":
            status = OrderStatus.from_value(self.status.get())
        try:
            self.orders = self.container.order.search_orders(
                self.user,
                self.keyword.get().strip(),
                status,
                self.from_var.get().strip(),
                self.to_var.get().strip(),
            )
        except DomainError as error:
            show_error(self, error)
            return
        rows = []
        tags = []
        for order in self.orders:
            rows.append(
                {
                    "order_no": order.order_no,
                    "store": order.store_name,
                    "customer": order.customer_name,
                    "created": fmt_time(order.created_at),
                    "total": order.total_amount.format(),
                    "status": order.status.value,
                    "payment": order.payment_status.value,
                    "refund": order.refund_text,
                }
            )
            tags.append(tag_for_status(order.status.value))
        self.order_table.set_rows(rows, tags)
        if self.orders and self.order_table.selected() is None:
            self.order_table.tree.selection_set("0")
        self._load_changes()
        self._load_logs()

    def _selected_order(self) -> Order | None:
        row = self.order_table.selected()
        if row is None:
            return None
        for order in self.orders:
            if order.order_no == row["order_no"]:
                return order
        return None

    def _load_changes(self) -> None:
        order = self._selected_order()
        if order is None:
            self.change_table.clear()
            return
        try:
            changes = self.container.order.list_status_changes(self.user, order.order_no)
        except DomainError as error:
            show_error(self, error)
            return
        self.change_table.set_rows(
            [
                {
                    "time": fmt_time(change.changed_at, True),
                    "from": change.from_status.value,
                    "to": change.to_status.value,
                    "operator": change.operator_name,
                    "reason": change.reason or "-",
                }
                for change in changes
            ],
            [tag_for_status(change.to_status.value) for change in changes],
        )

    def _load_logs(self) -> None:
        try:
            logs = self.container.admin.list_logs(
                self.keyword.get().strip(),
                self.from_var.get().strip(),
                self.to_var.get().strip(),
            )
        except DomainError as error:
            show_error(self, error)
            return
        self.log_table.set_rows(
            [
                {
                    "time": fmt_time(log.operated_at, True),
                    "operator": log.operator_name,
                    "target": log.target,
                    "action": log.action,
                    "result": log.result,
                    "reason": log.reason or "-",
                }
                for log in logs
            ],
            [tag_for_status(log.result) for log in logs],
        )

    def _detail(self) -> None:
        order = self._selected_order()
        if order is None:
            show_error(self, "请先选择订单")
            return
        OrderDetailDialog(self, self.container, self.user, order.order_no).show_modal()

    def _timeout(self) -> None:
        try:
            count = self.container.order.timeout_unaccepted_orders(self.user, 15)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, f"已处理 {count} 笔超时未接单订单")
        self.refresh()


class StatsPanel(ttk.Frame):
    """统计汇总。"""

    def __init__(self, parent: tk.Misc, view: "AdminView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        start, end = self.container.stats.default_range(30)
        self.from_var = tk.StringVar(value=start)
        self.to_var = tk.StringVar(value=end)
        self.dimension = tk.StringVar(value="按店铺")
        self._build()
        self.refresh()

    def _build(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="统计时间", style="CardMuted.TLabel").pack(side="left")
        ttk.Entry(toolbar, textvariable=self.from_var, width=12).pack(side="left", padx=(4, 4))
        ttk.Label(toolbar, text="至", style="CardMuted.TLabel").pack(side="left")
        ttk.Entry(toolbar, textvariable=self.to_var, width=12).pack(side="left", padx=(4, 12))
        ttk.Label(toolbar, text="统计维度", style="CardMuted.TLabel").pack(side="left")
        ttk.Combobox(
            toolbar,
            values=["按店铺"],
            textvariable=self.dimension,
            state="readonly",
            width=10,
        ).pack(side="left", padx=(4, 12))
        ttk.Button(toolbar, text="查询", command=self.refresh).pack(side="left")
        ttk.Label(
            toolbar,
            text="数据来源：有效订单与订单明细；退款单独统计，不计入有效订单。",
            style="CardMuted.TLabel",
        ).pack(side="right")

        cards = ttk.Frame(self, style="TFrame")
        cards.pack(fill="x", pady=(10, 0))
        self.card_orders = StatCard(cards, "订单量")
        self.card_sales = StatCard(cards, "销售额")
        self.card_refunds = StatCard(cards, "退款量")
        self.card_valid = StatCard(cards, "有效订单")
        for index, card in enumerate(
            (self.card_orders, self.card_sales, self.card_refunds, self.card_valid)
        ):
            cards.columnconfigure(index, weight=1)
            card.grid(row=0, column=index, sticky="nsew", padx=(0 if index == 0 else 8, 0))

        bottom = ttk.Frame(self, style="TFrame")
        bottom.pack(fill="both", expand=True, pady=(10, 0))
        left = Card(bottom, padding=12)
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))
        ttk.Label(left, text="店铺销量排行", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w")
        self.store_table = DataTable(
            left,
            [
                ("rank", "排名", 50, "center"),
                ("store", "店铺", 190, "w"),
                ("orders", "订单量", 80, "e"),
                ("sales", "销售额", 100, "e"),
            ],
            height=9,
        )
        self.store_table.pack(fill="both", expand=True, pady=(8, 0))
        right = Card(bottom, padding=12)
        right.pack(side="left", fill="both", expand=True)
        ttk.Label(right, text="菜品销量 Top 5", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w")
        self.dish_table = DataTable(
            right,
            [
                ("rank", "排名", 50, "center"),
                ("dish", "菜品", 170, "w"),
                ("store", "店铺", 190, "w"),
                ("quantity", "销量", 80, "e"),
            ],
            height=9,
        )
        self.dish_table.pack(fill="both", expand=True, pady=(8, 0))

        note = Card(self, padding=12)
        note.pack(fill="x", pady=(10, 0))
        ttk.Label(note, text="统计口径", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w")
        self.note_label = ttk.Label(note, text="", style="CardMuted.TLabel")
        self.note_label.pack(anchor="w", pady=(4, 0))

    def refresh(self) -> None:
        try:
            summary = self.container.stats.summary(
                self.from_var.get().strip(), self.to_var.get().strip()
            )
        except DomainError as error:
            show_error(self, error)
            return
        self.card_orders.set_value(f"{summary.order_count:,}")
        self.card_sales.set_value(summary.sales_amount.format())
        self.card_refunds.set_value(f"{summary.refund_count:,}")
        self.card_valid.set_value(f"{summary.valid_order_count:,}")
        self.store_table.set_rows(
            [
                {
                    "rank": item.rank,
                    "store": item.store_name,
                    "orders": item.order_count,
                    "sales": item.sales_amount.format(),
                }
                for item in summary.store_rankings
            ]
        )
        self.dish_table.set_rows(
            [
                {
                    "rank": item.rank,
                    "dish": item.dish_name,
                    "store": item.store_name,
                    "quantity": item.quantity,
                }
                for item in summary.dish_rankings
            ]
        )
        self.note_label.configure(
            text=(
                f"统计时间范围：{summary.date_from or '不限'} 00:00 至 {summary.date_to or '不限'} 23:59    "
                f"数据来源：有效订单与订单明细    "
                f"订单量 {summary.order_count}，有效订单 {summary.valid_order_count}，退款 {summary.refund_count}。\n"
                "退款订单单独统计，不计入有效订单；销售额只统计已完成订单。"
            )
        )


class AdminView(BaseView):
    """平台管理后台主界面。"""

    def __init__(self, app: Any, user: User) -> None:
        super().__init__(app, user, "平台管理后台", "店铺与菜品监管、订单追溯、经营统计")
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        self.supervision = SupervisionPanel(self.notebook, self)
        self.audit = AuditPanel(self.notebook, self)
        self.stats = StatsPanel(self.notebook, self)
        self.notebook.add(self.supervision, text="店铺与菜品监管")
        self.notebook.add(self.audit, text="订单查询与日志")
        self.notebook.add(self.stats, text="统计汇总")

    def refresh(self) -> None:
        self.supervision.refresh()
        self.audit.refresh()
        self.stats.refresh()
