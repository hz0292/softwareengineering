"""商家端界面：店铺信息、菜品管理、订单处理。"""

from __future__ import annotations

import tkinter as tk
from tkinter import simpledialog, ttk
from typing import Any

from shared.domain.enums import BusinessStatus, OrderStatus, ShelfStatus
from shared.domain.exceptions import DomainError
from shared.domain.models import Dish, Order, User, distance_km
from frontend.ui.base_view import BaseView
from frontend.ui.dialogs import (
    AssignDialog,
    DishEditorDialog,
    OrderDetailDialog,
    RangeDialog,
    ReasonDialog,
)
from frontend.ui.theme import FONT_FAMILY
from frontend.ui.widgets import (
    Card,
    DataTable,
    confirm,
    fmt_time,
    show_error,
    show_info,
    tag_for_status,
    text_area,
)


class StorePanel(ttk.Frame):
    """店铺档案、营业状态与配送范围。"""

    def __init__(self, parent: tk.Misc, view: "MerchantView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.store = view.store
        self.name = tk.StringVar()
        self.hours = tk.StringVar()
        self.contact = tk.StringVar()
        self.address = tk.StringVar()
        self.region = tk.StringVar()
        self.longitude = tk.StringVar()
        self.latitude = tk.StringVar()
        self.status = tk.StringVar()
        self.ranges: list[Any] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        body = ttk.Frame(self, style="TFrame")
        body.pack(fill="both", expand=True)
        left = Card(body, padding=16)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        right = Card(body, padding=16, width=380)
        right.pack(side="left", fill="both")
        right.pack_propagate(False)

        ttk.Label(left, text="店铺档案", style="Card.TLabel", font=(FONT_FAMILY, 14, "bold")).pack(anchor="w")
        for label, variable in (
            ("店铺名称", self.name),
            ("营业时间", self.hours),
            ("联系方式", self.contact),
            ("店铺地址", self.address),
            ("区域编码", self.region),
            ("经度", self.longitude),
            ("纬度", self.latitude),
        ):
            row = ttk.Frame(left, style="Card.TFrame")
            row.pack(fill="x", pady=4)
            ttk.Label(row, text=label, style="CardMuted.TLabel", width=10).pack(side="left")
            ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        ttk.Label(left, text="店铺简介", style="CardMuted.TLabel").pack(anchor="w", pady=(8, 4))
        self.description = text_area(left, height=4)
        self.description.pack(fill="x")
        status_row = ttk.Frame(left, style="Card.TFrame")
        status_row.pack(fill="x", pady=(12, 0))
        ttk.Label(status_row, text="营业状态", style="CardMuted.TLabel", width=10).pack(side="left")
        status_combo = ttk.Combobox(
            status_row,
            values=[item.value for item in BusinessStatus],
            textvariable=self.status,
            state="readonly",
            width=14,
        )
        status_combo.pack(side="left")
        ttk.Button(status_row, text="保存营业状态", command=self._save_status).pack(side="left", padx=8)
        actions = ttk.Frame(left, style="Card.TFrame")
        actions.pack(fill="x", pady=(16, 0))
        ttk.Button(actions, text="保存店铺档案", style="Primary.TButton", command=self._save_profile).pack(side="left")
        ttk.Button(actions, text="刷新", command=self.refresh).pack(side="left", padx=8)
        self.meta = ttk.Label(left, text="", style="CardMuted.TLabel")
        self.meta.pack(anchor="w", pady=(12, 0))

        ttk.Label(right, text="配送范围", style="Card.TLabel", font=(FONT_FAMILY, 14, "bold")).pack(anchor="w")
        ttk.Label(
            right,
            text="区域相同且距离不超过上限时，顾客才可下单。",
            style="CardMuted.TLabel",
            wraplength=330,
        ).pack(anchor="w", pady=(2, 8))
        self.range_table = DataTable(
            right,
            [
                ("area", "片区", 110, "w"),
                ("region", "区域", 80, "w"),
                ("distance", "距离", 80, "e"),
            ],
            height=7,
        )
        self.range_table.pack(fill="x")
        range_actions = ttk.Frame(right, style="Card.TFrame")
        range_actions.pack(fill="x", pady=(8, 0))
        ttk.Button(range_actions, text="新增范围", command=self._add_range).pack(side="left")
        ttk.Button(range_actions, text="删除范围", command=self._delete_range).pack(side="left", padx=8)
        ttk.Label(
            right,
            text="暂停营业只影响新订单，已生成订单继续履约；\n关闭店铺后平台会同步下架全部菜品。",
            style="CardMuted.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(16, 0))

    def refresh(self) -> None:
        self.store = self.container.catalog.get_store(self.view.store.store_id)
        self.view.store = self.store
        self.name.set(self.store.name)
        self.hours.set(self.store.business_hours)
        self.contact.set(self.store.contact)
        self.address.set(self.store.address)
        self.region.set(self.store.region_code)
        self.longitude.set(str(self.store.longitude))
        self.latitude.set(str(self.store.latitude))
        self.status.set(self.store.status.value)
        self.description.delete("1.0", "end")
        self.description.insert("1.0", self.store.description)
        self.ranges = self.container.catalog.list_ranges(self.store.store_id)
        self.range_table.set_rows(
            [
                {
                    "area": item.area_name,
                    "region": item.region_code,
                    "distance": f"{item.max_distance_km:g} km",
                    "range_id": item.range_id,
                }
                for item in self.ranges
            ]
        )
        dish_count = self.container.dishes.count_by_store(self.store.store_id)
        self.meta.configure(
            text=f"累计销量 {self.store.sales} 单  ·  违规次数 {self.store.violation_count}  ·  菜品 {dish_count} 道"
        )

    def _save_profile(self) -> None:
        try:
            longitude = float(self.longitude.get() or "0")
            latitude = float(self.latitude.get() or "0")
            self.container.catalog.update_store(
                self.user,
                self.store.store_id,
                self.name.get(),
                self.hours.get(),
                self.contact.get(),
                self.address.get(),
                self.region.get(),
                longitude,
                latitude,
                self.description.get("1.0", "end").strip(),
            )
        except DomainError as error:
            show_error(self, error)
            return
        except ValueError:
            show_error(self, "经纬度格式不正确")
            return
        show_info(self, "店铺档案已保存")
        self.refresh()

    def _save_status(self) -> None:
        try:
            self.container.catalog.set_business_status(
                self.user, self.store.store_id, BusinessStatus.from_value(self.status.get())
            )
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "营业状态已更新")
        self.refresh()

    def _add_range(self) -> None:
        result = RangeDialog(self).show_modal()
        if not result:
            return
        region, area, distance = result
        try:
            self.container.catalog.add_range(
                self.user, self.store.store_id, region, area, distance
            )
        except DomainError as error:
            show_error(self, error)
            return
        self.refresh()

    def _delete_range(self) -> None:
        row = self.range_table.selected()
        if row is None:
            show_error(self, "请选择要删除的配送范围")
            return
        if not confirm(self, "确定删除该配送范围吗？"):
            return
        try:
            self.container.catalog.delete_range(
                self.user, self.store.store_id, row["range_id"]
            )
        except DomainError as error:
            show_error(self, error)
            return
        self.refresh()


class MenuPanel(ttk.Frame):
    """商家菜品管理。"""

    def __init__(self, parent: tk.Misc, view: "MerchantView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.store = view.store
        self.keyword = tk.StringVar()
        self.category = tk.StringVar(value="全部分类")
        self.shelf = tk.StringVar(value="全部状态")
        self.category_map: dict[str, str] = {}
        self.dishes: list[Dish] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="关键词", style="CardMuted.TLabel").pack(side="left")
        keyword = ttk.Entry(toolbar, textvariable=self.keyword, width=22)
        keyword.pack(side="left", padx=(4, 12))
        keyword.bind("<Return>", lambda _event: self.refresh())
        ttk.Label(toolbar, text="分类", style="CardMuted.TLabel").pack(side="left")
        self.category_combo = ttk.Combobox(
            toolbar, textvariable=self.category, state="readonly", width=12
        )
        self.category_combo.pack(side="left", padx=(4, 12))
        self.category_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Label(toolbar, text="上架状态", style="CardMuted.TLabel").pack(side="left")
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
        ttk.Button(toolbar, text="新增菜品", style="Primary.TButton", command=self._add).pack(side="right")

        self.table = DataTable(
            self,
            [
                ("name", "菜品名称", 180, "w"),
                ("category", "分类", 80, "w"),
                ("price", "单价", 80, "e"),
                ("stock", "库存", 60, "center"),
                ("sold_out", "售罄", 55, "center"),
                ("shelf", "上架状态", 80, "center"),
                ("sales", "销量", 60, "center"),
                ("updated", "更新时间", 130, "w"),
            ],
            height=13,
        )
        self.table.pack(fill="both", expand=True, pady=(10, 0))
        self.table.on_double_click(self._edit)
        actions = ttk.Frame(self, style="TFrame")
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="编辑", command=self._edit).pack(side="left")
        ttk.Button(actions, text="上架/下架", command=self._toggle_shelf).pack(side="left", padx=6)
        ttk.Button(actions, text="标记售罄/恢复", command=self._toggle_sold_out).pack(side="left")
        ttk.Button(actions, text="调整库存", command=self._adjust_stock).pack(side="left", padx=6)
        ttk.Button(actions, text="刷新", command=self.refresh).pack(side="left")
        self.summary = ttk.Label(actions, text="", style="Muted.TLabel")
        self.summary.pack(side="right")

    def refresh(self) -> None:
        self.store = self.container.catalog.get_store(self.view.store.store_id)
        categories = self.container.catalog.list_categories(self.store.store_id)
        self.category_map = {"全部分类": ""}
        for category in categories:
            self.category_map[category.name] = category.category_id
        self.category_combo.configure(values=list(self.category_map.keys()))
        if self.category.get() not in self.category_map:
            self.category.set("全部分类")
        shelf = None
        if self.shelf.get() != "全部状态":
            shelf = ShelfStatus.from_value(self.shelf.get())
        try:
            self.dishes = self.container.catalog.list_merchant_dishes(
                self.user.user_id,
                self.store.store_id,
                self.keyword.get().strip(),
                self.category_map.get(self.category.get()) or None,
                shelf,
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
                    "category": dish.category_name,
                    "price": dish.price.format(),
                    "stock": dish.stock,
                    "sold_out": "是" if dish.sold_out else "否",
                    "shelf": dish.shelf_status.value,
                    "sales": dish.sales,
                    "updated": fmt_time(dish.updated_at),
                }
            )
            tags.append("danger" if dish.sold_out or not dish.is_on_shelf else "")
        self.table.set_rows(rows, tags)
        self.summary.configure(text=f"共 {len(rows)} 道菜品")

    def _selected(self) -> Dish | None:
        row = self.table.selected()
        if row is None:
            show_error(self, "请先选择菜品")
            return None
        for dish in self.dishes:
            if dish.dish_id == row["dish_id"]:
                return dish
        return None

    def _add(self) -> None:
        categories = self.container.catalog.list_categories(self.store.store_id)
        if not categories:
            show_error(self, "请先创建至少一个菜品分类")
            return
        dialog = DishEditorDialog(self, self.container, self.user, self.store, categories)
        if dialog.show_modal():
            self.refresh()

    def _edit(self) -> None:
        dish = self._selected()
        if dish is None:
            return
        categories = self.container.catalog.list_categories(self.store.store_id)
        dialog = DishEditorDialog(
            self, self.container, self.user, self.store, categories, dish
        )
        if dialog.show_modal():
            self.refresh()

    def _toggle_shelf(self) -> None:
        dish = self._selected()
        if dish is None:
            return
        target = (
            ShelfStatus.OFF_SHELF if dish.is_on_shelf else ShelfStatus.ON_SHELF
        )
        try:
            self.container.catalog.set_dish_shelf(self.user, dish.dish_id, target)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, f"菜品已{target.value}")
        self.refresh()

    def _toggle_sold_out(self) -> None:
        dish = self._selected()
        if dish is None:
            return
        try:
            self.container.catalog.set_dish_sold_out(
                self.user, dish.dish_id, not dish.sold_out
            )
        except DomainError as error:
            show_error(self, error)
            return
        self.refresh()

    def _adjust_stock(self) -> None:
        dish = self._selected()
        if dish is None:
            return
        value = simpledialog.askinteger(
            "调整库存",
            f"「{dish.name}」当前库存 {dish.stock}，请输入新库存：",
            parent=self,
            minvalue=0,
            maxvalue=99999,
        )
        if value is None:
            return
        try:
            self.container.catalog.set_dish_stock(self.user, dish.dish_id, value)
        except DomainError as error:
            show_error(self, error)
            return
        self.refresh()


class MerchantOrderPanel(ttk.Frame):
    """商家订单处理与配送安排。"""

    def __init__(self, parent: tk.Misc, view: "MerchantView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.store = view.store
        self.keyword = tk.StringVar()
        self.status = tk.StringVar(value="全部状态")
        self.orders: list[Order] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="订单号/收货人", style="CardMuted.TLabel").pack(side="left")
        keyword = ttk.Entry(toolbar, textvariable=self.keyword, width=22)
        keyword.pack(side="left", padx=(4, 12))
        keyword.bind("<Return>", lambda _event: self.refresh())
        ttk.Label(toolbar, text="状态", style="CardMuted.TLabel").pack(side="left")
        status_combo = ttk.Combobox(
            toolbar,
            values=["全部状态", *[item.value for item in OrderStatus]],
            textvariable=self.status,
            state="readonly",
            width=10,
        )
        status_combo.pack(side="left", padx=(4, 12))
        status_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Button(toolbar, text="查询", command=self.refresh).pack(side="left")
        ttk.Button(toolbar, text="刷新", command=self.refresh).pack(side="left", padx=6)
        ttk.Button(toolbar, text="处理超时订单", command=self._timeout).pack(side="right")
        self.counts = ttk.Label(self, text="", style="Muted.TLabel")
        self.counts.pack(anchor="w", pady=(8, 0))

        self.table = DataTable(
            self,
            [
                ("order_no", "订单号", 200, "w"),
                ("created", "下单时间", 150, "w"),
                ("total", "金额", 85, "e"),
                ("status", "状态", 75, "center"),
                ("payment", "支付", 75, "center"),
                ("contact", "收货人", 80, "w"),
                ("address", "收货地址", 240, "w"),
                ("items", "件数", 55, "center"),
            ],
            height=13,
        )
        self.table.pack(fill="both", expand=True, pady=(10, 0))
        self.table.on_double_click(self._detail)
        actions = ttk.Frame(self, style="TFrame")
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="接单", style="Primary.TButton", command=self._accept).pack(side="left")
        ttk.Button(actions, text="拒单", command=self._reject).pack(side="left", padx=6)
        ttk.Button(actions, text="制作完成并安排配送", command=self._ready).pack(side="left")
        ttk.Button(actions, text="查看详情", command=self._detail).pack(side="left", padx=6)
        self.hint = ttk.Label(actions, text="拒单需填写原因；出餐后才创建配送任务。", style="Muted.TLabel")
        self.hint.pack(side="right")

    def refresh(self) -> None:
        self.store = self.container.catalog.get_store(self.view.store.store_id)
        status = None
        if self.status.get() != "全部状态":
            status = OrderStatus.from_value(self.status.get())
        try:
            self.orders = self.container.order.list_store_orders(
                self.user, self.store.store_id, status, self.keyword.get().strip()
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
                    "created": fmt_time(order.created_at),
                    "total": order.total_amount.format(),
                    "status": order.status.value,
                    "payment": order.payment_status.value,
                    "contact": order.contact_snapshot,
                    "address": order.address_snapshot,
                    "items": self.container.orders.count_items(order.order_no),
                }
            )
            tags.append(tag_for_status(order.status.value))
        self.table.set_rows(rows, tags)
        counts = self.container.order.counts_for_store(self.store.store_id)
        self.counts.configure(
            text=(
                f"待接单 {counts.get(OrderStatus.PENDING_ACCEPT, 0)} · "
                f"制作中 {counts.get(OrderStatus.PREPARING, 0)} · "
                f"待配送 {counts.get(OrderStatus.PENDING_DELIVERY, 0)} · "
                f"配送中 {counts.get(OrderStatus.DELIVERING, 0)}"
            )
        )

    def _selected(self) -> Order | None:
        row = self.table.selected()
        if row is None:
            show_error(self, "请先选择订单")
            return None
        for order in self.orders:
            if order.order_no == row["order_no"]:
                return order
        return None

    def _accept(self) -> None:
        order = self._selected()
        if order is None:
            return
        try:
            self.container.order.accept_order(self.user, order.order_no)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "已接单")
        self.refresh()

    def _reject(self) -> None:
        order = self._selected()
        if order is None:
            return
        reason = ReasonDialog(self, "拒单", "请填写拒单原因（必填）").show_modal()
        if not reason:
            return
        try:
            self.container.order.reject_order(self.user, order.order_no, reason)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "已拒单并触发退款")
        self.refresh()

    def _ready(self) -> None:
        order = self._selected()
        if order is None:
            return
        couriers = self.container.catalog.list_couriers()

        distance = distance_km(
            self.store.latitude,
            self.store.longitude,
            order.latitude,
            order.longitude,
        )
        result = AssignDialog(self, couriers, distance).show_modal()
        if not result:
            return
        method, courier_id = result
        try:
            self.container.order.mark_ready(
                self.user, order.order_no, method, courier_id
            )
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "已标记制作完成并安排配送")
        self.refresh()

    def _detail(self) -> None:
        order = self._selected()
        if order is None:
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


class MerchantView(BaseView):
    """商家端主界面。"""

    def __init__(self, app: Any, user: User) -> None:
        self.store = app.container.catalog.merchant_store(user.user_id)
        super().__init__(
            app,
            user,
            f"商家端 · {self.store.name}",
            "店铺经营、菜品维护与订单处理",
        )
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        self.store_panel = StorePanel(self.notebook, self)
        self.menu = MenuPanel(self.notebook, self)
        self.orders = MerchantOrderPanel(self.notebook, self)
        self.notebook.add(self.store_panel, text="店铺信息与营业状态")
        self.notebook.add(self.menu, text="菜品管理与库存")
        self.notebook.add(self.orders, text="订单处理与配送安排")

    def refresh(self) -> None:
        self.store_panel.refresh()
        self.menu.refresh()
        self.orders.refresh()
