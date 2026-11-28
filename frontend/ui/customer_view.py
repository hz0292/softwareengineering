"""顾客端界面：菜品查询、购物车下单、我的订单。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from shared.domain.enums import OrderStatus, PaymentStatus
from shared.domain.exceptions import DomainError
from shared.domain.models import Dish, Order, Store, User
from frontend.ui.base_view import BaseView
from frontend.ui.dialogs import (
    AddressDialog,
    BaseDialog,
    OrderDetailDialog,
    PayDialog,
    ReasonDialog,
)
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

_SORT_MAP = {
    "综合排序": "default",
    "价格从低到高": "price_asc",
    "价格从高到低": "price_desc",
    "销量优先": "sales",
}


class DishDetailDialog(BaseDialog):
    """菜品详情与加入购物车。"""

    def __init__(
        self,
        parent: tk.Misc,
        container: Any,
        dish: Dish,
        on_add: Callable[[int], None],
    ) -> None:
        super().__init__(parent, f"菜品详情 · {dish.name}", 600, 520)
        self.container = container
        self.dish = dish
        self.on_add = on_add
        self.quantity = tk.IntVar(value=1)
        frame = ttk.Frame(self, style="TFrame", padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=dish.name, style="H1.TLabel").pack(anchor="w")
        ttk.Label(frame, text=dish.store_name, style="Muted.TLabel").pack(anchor="w", pady=(2, 10))
        ttk.Label(frame, text=dish.price.format(), style="Price.TLabel").pack(anchor="w")
        ttk.Label(
            frame,
            text=f"分类：{dish.category_name}    销量：{dish.sales}    库存：{dish.stock}",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 4))
        status_style = "Success.TLabel" if dish.is_available else "Danger.TLabel"
        ttk.Label(frame, text=f"状态：{dish.availability_text}", style=status_style).pack(anchor="w")
        ttk.Label(frame, text="菜品描述", style="H3.TLabel").pack(anchor="w", pady=(14, 4))
        ttk.Label(
            frame,
            text=dish.description or "暂无描述",
            style="Muted.TLabel",
            wraplength=530,
            justify="left",
        ).pack(anchor="w")
        store = self.container.catalog.get_store(dish.store_id)
        ranges = self.container.catalog.list_ranges(dish.store_id)
        range_text = "、".join(f"{item.area_name}({item.max_distance_km:g}km)" for item in ranges) or "未配置"
        info = Card(frame, padding=12)
        info.pack(fill="x", pady=(16, 0))
        ttk.Label(info, text="店铺信息", style="Card.TLabel", font=(FONT_FAMILY, 12, "bold")).pack(anchor="w")
        ttk.Label(
            info,
            text=f"营业时间：{store.business_hours}    营业状态：{store.status.value}\n配送范围：{range_text}",
            style="CardMuted.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(4, 0))
        bottom = ttk.Frame(frame, style="TFrame")
        bottom.pack(fill="x", pady=(16, 0))
        ttk.Label(bottom, text="数量", style="Muted.TLabel").pack(side="left")
        spin = ttk.Spinbox(bottom, from_=1, to=max(1, dish.stock), textvariable=self.quantity, width=6)
        spin.pack(side="left", padx=8)
        ttk.Button(bottom, text="取消", command=self.destroy).pack(side="right")
        add = ttk.Button(bottom, text="加入购物车", style="Primary.TButton", command=self._add)
        add.pack(side="right", padx=(0, 8))
        if not dish.is_available:
            add.configure(state="disabled")
        self.result = None

    def _add(self) -> None:
        try:
            self.on_add(self.quantity.get())
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "已加入购物车")
        self.destroy()


class MenuPanel(ttk.Frame):
    """顾客点餐：先选商家，再进入店铺挑选菜品。"""

    def __init__(self, parent: tk.Misc, view: "CustomerView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.store_keyword_var = tk.StringVar()
        self.keyword_var = tk.StringVar()
        self.category_var = tk.StringVar(value="全部分类")
        self.sort_var = tk.StringVar(value="综合排序")
        self.category_map: dict[str, str] = {}
        self.current_store: Store | None = None
        self.host = ttk.Frame(self, style="TFrame")
        self.host.pack(fill="both", expand=True)
        self._render_stores()

    def refresh(self) -> None:
        if self.current_store is None:
            self._render_stores()
        else:
            self._render_dishes()

    # ---------- 商家列表 ----------

    def _render_stores(self) -> None:
        self.current_store = None
        self._clear_host()
        toolbar = Card(self.host, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="搜索商家", style="CardMuted.TLabel").pack(side="left")
        entry = ttk.Entry(toolbar, textvariable=self.store_keyword_var, width=30)
        entry.pack(side="left", padx=(6, 8))
        entry.bind("<Return>", lambda _event: self._render_stores())
        ttk.Button(toolbar, text="搜索", command=self._render_stores).pack(side="left")
        ttk.Button(
            toolbar,
            text="重置",
            command=self._reset_stores,
        ).pack(side="left", padx=(8, 0))
        ttk.Button(toolbar, text="刷新", command=self._render_stores).pack(side="right")

        stores = self.container.catalog.list_stores(self.store_keyword_var.get().strip())
        ttk.Label(
            self.host,
            text=f"共 {len(stores)} 家店铺，点进店铺后再挑选菜品",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 2))
        self.scroll = ScrollableFrame(self.host, background=COLORS["bg"])
        self.scroll.pack(fill="both", expand=True)
        for index in range(3):
            self.scroll.inner.columnconfigure(index, weight=1)
        if not stores:
            ttk.Label(
                self.scroll.inner,
                text="没有找到符合条件的商家，试试更换关键词。",
                style="Muted.TLabel",
            ).grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=30)
            return
        for index, store in enumerate(stores):
            card = self._store_card(store)
            card.grid(
                row=index // 3,
                column=index % 3,
                sticky="nsew",
                padx=8,
                pady=8,
            )

    def _reset_stores(self) -> None:
        self.store_keyword_var.set("")
        self._render_stores()

    def _store_card(self, store: Store) -> ttk.Frame:
        card = Card(self.scroll.inner, padding=16)
        top = ttk.Frame(card, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(
            top,
            text=store.name,
            style="Card.TLabel",
            font=(FONT_FAMILY, 14, "bold"),
        ).pack(side="left")
        ttk.Label(
            top,
            text=store.status.value,
            style="CardSuccess.TLabel" if store.is_open else "CardDanger.TLabel",
        ).pack(side="right")
        ttk.Label(
            card,
            text=f"{store.business_hours or '营业时间待更新'}  ·  累计销量 {store.sales}",
            style="CardMuted.TLabel",
        ).pack(anchor="w", pady=(6, 2))
        ttk.Label(card, text=store.address, style="CardMuted.TLabel").pack(anchor="w")
        ttk.Label(
            card,
            text=store.description or "这家店还没有填写简介",
            style="CardMuted.TLabel",
            wraplength=300,
            justify="left",
        ).pack(anchor="w", pady=(8, 12))
        ttk.Button(
            card,
            text="进入店铺",
            style="Primary.TButton",
            command=lambda: self.open_store(store),
        ).pack(anchor="e")
        return card

    # ---------- 店铺菜品 ----------

    def open_store(self, store: Store) -> None:
        self.current_store = store
        self.keyword_var.set("")
        self.category_var.set("全部分类")
        self.sort_var.set("综合排序")
        self._render_dishes()

    def _render_dishes(self) -> None:
        store = self.current_store
        if store is None:
            self._render_stores()
            return
        self._clear_host()
        header = Card(self.host, padding=14)
        header.pack(fill="x")
        top = ttk.Frame(header, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Button(
            top,
            text="← 返回商家列表",
            command=self._render_stores,
        ).pack(side="left")
        ttk.Label(
            top,
            text=store.name,
            style="Card.TLabel",
            font=(FONT_FAMILY, 15, "bold"),
        ).pack(side="left", padx=(14, 0))
        ttk.Label(
            top,
            text=store.status.value,
            style="CardSuccess.TLabel" if store.is_open else "CardDanger.TLabel",
        ).pack(side="right")
        ttk.Label(
            header,
            text=f"{store.business_hours or '营业时间待更新'}  ·  累计销量 {store.sales}  ·  {store.address}",
            style="CardMuted.TLabel",
        ).pack(anchor="w", pady=(8, 0))
        if store.description:
            ttk.Label(
                header,
                text=store.description,
                style="CardMuted.TLabel",
                wraplength=900,
                justify="left",
            ).pack(anchor="w", pady=(4, 0))

        categories = self.container.catalog.list_categories(store.store_id)
        self.category_map = {"全部分类": ""}
        for category in categories:
            self.category_map[category.name] = category.category_id
        values = list(dict.fromkeys(["全部分类", *self.category_map.keys()]))
        if self.category_var.get() not in self.category_map:
            self.category_var.set("全部分类")

        toolbar = Card(self.host, padding=12)
        toolbar.pack(fill="x", pady=(10, 0))
        ttk.Label(toolbar, text="搜索菜品", style="CardMuted.TLabel").pack(side="left")
        keyword = ttk.Entry(toolbar, textvariable=self.keyword_var, width=24)
        keyword.pack(side="left", padx=(6, 8))
        keyword.bind("<Return>", lambda _event: self._render_dishes())
        ttk.Button(toolbar, text="搜索", command=self._render_dishes).pack(side="left")
        ttk.Label(toolbar, text="分类", style="CardMuted.TLabel").pack(side="left", padx=(18, 6))
        category_combo = ttk.Combobox(
            toolbar,
            textvariable=self.category_var,
            state="readonly",
            width=18,
            values=values,
        )
        category_combo.pack(side="left")
        category_combo.bind("<<ComboboxSelected>>", lambda _event: self._render_dishes())
        ttk.Label(toolbar, text="排序", style="CardMuted.TLabel").pack(side="left", padx=(18, 6))
        sort_combo = ttk.Combobox(
            toolbar,
            values=list(_SORT_MAP.keys()),
            textvariable=self.sort_var,
            state="readonly",
            width=14,
        )
        sort_combo.pack(side="left")
        sort_combo.bind("<<ComboboxSelected>>", lambda _event: self._render_dishes())
        ttk.Button(toolbar, text="重置", command=self._reset_dishes).pack(side="left", padx=(10, 0))

        category_id = self.category_map.get(self.category_var.get()) or None
        dishes = self.container.catalog.search_dishes(
            self.keyword_var.get().strip(),
            category_id,
            _SORT_MAP.get(self.sort_var.get(), "default"),
            store.store_id,
        )
        ttk.Label(self.host, text=f"共 {len(dishes)} 道菜品", style="Muted.TLabel").pack(
            anchor="w", pady=(8, 2)
        )
        self.scroll = ScrollableFrame(self.host, background=COLORS["bg"])
        self.scroll.pack(fill="both", expand=True)
        for index in range(3):
            self.scroll.inner.columnconfigure(index, weight=1)
        if not dishes:
            ttk.Label(
                self.scroll.inner,
                text="这家店暂时没有符合条件的菜品，试试更换关键词或分类。",
                style="Muted.TLabel",
            ).grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=30)
            return
        for index, dish in enumerate(dishes):
            card = self._dish_card(dish)
            card.grid(
                row=index // 3,
                column=index % 3,
                sticky="nsew",
                padx=8,
                pady=8,
            )

    def _reset_dishes(self) -> None:
        self.keyword_var.set("")
        self.category_var.set("全部分类")
        self.sort_var.set("综合排序")
        self._render_dishes()

    def _clear_host(self) -> None:
        for child in self.host.winfo_children():
            child.destroy()

    def _dish_card(self, dish: Dish) -> ttk.Frame:
        card = Card(self.scroll.inner, padding=14)
        top = ttk.Frame(card, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text=dish.name, style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(side="left")
        status_style = "CardSuccess.TLabel" if dish.is_available else "CardDanger.TLabel"
        ttk.Label(top, text=dish.availability_text, style=status_style).pack(side="right")
        ttk.Label(card, text=dish.store_name, style="CardMuted.TLabel").pack(anchor="w", pady=(2, 6))
        ttk.Label(card, text=dish.price.format(), style="CardPrice.TLabel").pack(anchor="w")
        ttk.Label(
            card,
            text=f"{dish.category_name}  ·  销量 {dish.sales}  ·  库存 {dish.stock}",
            style="CardMuted.TLabel",
        ).pack(anchor="w", pady=(4, 8))
        ttk.Label(
            card,
            text=dish.description or "暂无描述",
            style="CardMuted.TLabel",
            wraplength=300,
            justify="left",
        ).pack(anchor="w", pady=(0, 10))
        buttons = ttk.Frame(card, style="Card.TFrame")
        buttons.pack(fill="x")
        ttk.Button(
            buttons,
            text="查看详情",
            command=lambda: self._show_detail(dish),
        ).pack(side="left")
        add = ttk.Button(
            buttons,
            text="加入购物车",
            style="Primary.TButton",
            command=lambda: self._add(dish),
        )
        add.pack(side="right")
        if not dish.is_available:
            add.configure(state="disabled")
        return card

    def _show_detail(self, dish: Dish) -> None:
        def add(quantity: int) -> None:
            self.container.cart.add_dish(self.user.user_id, dish.dish_id, quantity)
            self.view.cart.select_store(dish.store_id)

        DishDetailDialog(self, self.container, dish, add).show_modal()

    def _add(self, dish: Dish) -> None:
        try:
            self.container.cart.add_dish(self.user.user_id, dish.dish_id, 1)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, f"「{dish.name}」已加入购物车")
        self.view.cart.select_store(dish.store_id)


class CartPanel(ttk.Frame):
    """购物车、地址校验、费用试算与提交订单。"""

    def __init__(self, parent: tk.Misc, view: "CustomerView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.store_var = tk.StringVar()
        self.address_var = tk.StringVar()
        self.channel_var = tk.StringVar(value="微信支付")
        self.remark_var = tk.StringVar()
        self.store_map: dict[str, str] = {}
        self.address_map: dict[str, str] = {}
        self.current_cart_id: str | None = None
        self.pending_store: str | None = None
        self.quote_labels: dict[str, ttk.Label] = {}
        self._build()
        self.refresh()

    def _build(self) -> None:
        top = Card(self, padding=12)
        top.pack(fill="x")
        ttk.Label(top, text="店铺", style="CardMuted.TLabel").pack(side="left")
        self.store_combo = ttk.Combobox(
            top, textvariable=self.store_var, state="readonly", width=32
        )
        self.store_combo.pack(side="left", padx=(6, 12))
        self.store_combo.bind("<<ComboboxSelected>>", lambda _event: self._load_cart())
        ttk.Button(top, text="刷新", command=self.refresh).pack(side="left")
        ttk.Label(
            top,
            text="一个购物车只对应一家店铺，切换店铺会切换对应购物车。",
            style="CardMuted.TLabel",
        ).pack(side="right")

        body = ttk.Frame(self, style="TFrame")
        body.pack(fill="both", expand=True, pady=(10, 0))
        left = ttk.Frame(body, style="TFrame")
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        self.table = DataTable(
            left,
            [
                ("name", "菜品", 210, "w"),
                ("price", "单价", 90, "e"),
                ("qty", "数量", 70, "center"),
                ("subtotal", "小计", 100, "e"),
                ("status", "状态", 100, "w"),
            ],
            height=12,
        )
        self.table.pack(fill="both", expand=True)
        actions = ttk.Frame(left, style="TFrame")
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="数量 -", command=lambda: self._change(-1)).pack(side="left")
        ttk.Button(actions, text="数量 +", command=lambda: self._change(1)).pack(side="left", padx=6)
        ttk.Button(actions, text="删除选中", command=self._remove).pack(side="left")
        ttk.Button(actions, text="清空购物车", command=self._clear).pack(side="left", padx=6)

        right = ttk.Frame(body, style="TFrame", width=330)
        right.pack(side="left", fill="y")
        right.pack_propagate(False)
        address_card = Card(right, padding=14)
        address_card.pack(fill="x")
        ttk.Label(address_card, text="收货地址", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w")
        self.address_combo = ttk.Combobox(
            address_card, textvariable=self.address_var, state="readonly", width=30
        )
        self.address_combo.pack(fill="x", pady=(6, 6))
        self.address_combo.bind("<<ComboboxSelected>>", lambda _event: self._refresh_quote())
        ttk.Button(address_card, text="管理地址", command=self._manage_address).pack(anchor="w")
        self.address_status = ttk.Label(address_card, text="", style="CardMuted.TLabel")
        self.address_status.pack(anchor="w", pady=(8, 0))
        self.range_status = ttk.Label(address_card, text="", style="CardMuted.TLabel")
        self.range_status.pack(anchor="w")

        amount_card = Card(right, padding=14)
        amount_card.pack(fill="x", pady=(10, 0))
        ttk.Label(amount_card, text="订单金额", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w")
        for key, label in (("goods", "商品金额"), ("fee", "配送费"), ("total", "应付金额")):
            row = ttk.Frame(amount_card, style="Card.TFrame")
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, style="CardMuted.TLabel").pack(side="left")
            value = ttk.Label(row, text="¥0.00", style="Card.TLabel")
            value.pack(side="right")
            self.quote_labels[key] = value
        ttk.Separator(amount_card).pack(fill="x", pady=6)
        ttk.Label(amount_card, text="支付方式", style="CardMuted.TLabel").pack(anchor="w")
        channel = ttk.Combobox(
            amount_card,
            values=["微信支付", "支付宝", "余额支付"],
            textvariable=self.channel_var,
            state="readonly",
        )
        channel.pack(fill="x", pady=(4, 8))
        ttk.Label(amount_card, text="订单备注", style="CardMuted.TLabel").pack(anchor="w")
        ttk.Entry(amount_card, textvariable=self.remark_var).pack(fill="x", pady=(4, 8))
        self.error_label = ttk.Label(amount_card, text="", style="CardDanger.TLabel", wraplength=280, justify="left")
        self.error_label.pack(anchor="w")
        self.submit_button = ttk.Button(
            amount_card,
            text="提交订单",
            style="Primary.TButton",
            command=self._submit,
        )
        self.submit_button.pack(fill="x", pady=(8, 0))
        ttk.Label(
            amount_card,
            text="提交后自动模拟支付，订单进入待接单。",
            style="CardMuted.TLabel",
            wraplength=280,
        ).pack(anchor="w", pady=(6, 0))

    def select_store(self, store_id: str) -> None:
        self.pending_store = store_id
        self.refresh()

    def refresh(self) -> None:
        carts = self.container.cart.list_carts(self.user.user_id)
        stores = {store.store_id: store for store in self.container.catalog.list_stores()}
        previous = self.store_var.get()
        self.store_map = {}
        values: list[str] = []
        for cart in carts:
            store = stores.get(cart.store_id)
            if store is None:
                continue
            label = store.name
            self.store_map[label] = cart.cart_id
            values.append(label)
        if not values:
            self.store_combo.configure(values=["暂无购物车"])
            self.store_var.set("暂无购物车")
            self.current_cart_id = None
            self.table.clear()
            self._set_amounts(None)
            self.error_label.configure(text="")
            self.submit_button.configure(state="disabled")
            self._refresh_addresses()
            return
        self.store_combo.configure(values=values)
        target = None
        if self.pending_store:
            for cart in carts:
                if cart.store_id == self.pending_store:
                    store = stores.get(cart.store_id)
                    if store:
                        target = store.name
                    break
            self.pending_store = None
        if target is None:
            target = previous if previous in self.store_map else values[0]
        self.store_var.set(target)
        self.current_cart_id = self.store_map[target]
        self._refresh_addresses()
        self._load_cart()

    def _refresh_addresses(self) -> None:
        previous = self.address_var.get()
        addresses = self.container.account.list_addresses(self.user.user_id)
        self.address_map = {}
        values: list[str] = []
        for address in addresses:
            label = f"{address.contact}  {address.full_text}"
            self.address_map[label] = address.address_id
            values.append(label)
        if not values:
            self.address_combo.configure(values=["暂无地址"])
            self.address_var.set("暂无地址")
            return
        self.address_combo.configure(values=values)
        if previous in self.address_map:
            self.address_var.set(previous)
        else:
            default = addresses[0]
            label = f"{default.contact}  {default.full_text}"
            self.address_var.set(label)
        self._refresh_quote()

    def _load_cart(self) -> None:
        label = self.store_var.get()
        self.current_cart_id = self.store_map.get(label)
        if not self.current_cart_id:
            return
        lines = self.container.cart.lines(self.current_cart_id)
        rows = []
        tags = []
        for line in lines:
            rows.append(
                {
                    "dish_id": line.dish.dish_id,
                    "name": line.dish.name,
                    "price": line.dish.price.format(),
                    "qty": line.quantity,
                    "subtotal": line.subtotal.format(),
                    "status": line.dish.availability_text,
                    "quantity": line.quantity,
                }
            )
            tags.append("danger" if not line.dish.is_available else "")
        self.table.set_rows(rows, tags)
        self._refresh_quote()

    def _refresh_quote(self) -> None:
        if not self.current_cart_id:
            return
        address_id = self.address_map.get(self.address_var.get())
        if not address_id:
            self._set_amounts(None)
            self.error_label.configure(text="请先添加收货地址")
            self.submit_button.configure(state="disabled")
            return
        try:
            quote = self.container.cart.quote(
                self.user.user_id, self.current_cart_id, address_id
            )
        except DomainError as error:
            self.error_label.configure(text=str(error))
            self.submit_button.configure(state="disabled")
            return
        self._set_amounts(quote)
        self.address_status.configure(
            text=f"地址完整性：{quote.address_text}",
            style="CardSuccess.TLabel" if quote.address_ok else "CardDanger.TLabel",
        )
        self.range_status.configure(
            text=f"配送范围：{quote.range_text}（{quote.distance_km:.2f} km）",
            style="CardSuccess.TLabel" if quote.range_ok else "CardDanger.TLabel",
        )
        self.error_label.configure(text="；".join(quote.errors))
        self.submit_button.configure(state="normal" if quote.can_submit else "disabled")

    def _set_amounts(self, quote: Any) -> None:
        if quote is None:
            self.quote_labels["goods"].configure(text="¥0.00")
            self.quote_labels["fee"].configure(text="¥0.00")
            self.quote_labels["total"].configure(text="¥0.00")
            return
        self.quote_labels["goods"].configure(text=quote.goods_amount.format())
        self.quote_labels["fee"].configure(text=quote.delivery_fee.format())
        self.quote_labels["total"].configure(text=quote.total_amount.format())

    def _selected_line(self) -> dict[str, Any] | None:
        row = self.table.selected()
        if row is None:
            show_error(self, "请先选择购物车中的菜品")
        return row

    def _change(self, delta: int) -> None:
        row = self._selected_line()
        if row is None or not self.current_cart_id:
            return
        quantity = max(0, int(row["quantity"]) + delta)
        try:
            self.container.cart.set_quantity(
                self.user.user_id, self.current_cart_id, row["dish_id"], quantity
            )
        except DomainError as error:
            show_error(self, error)
            return
        self._load_cart()

    def _remove(self) -> None:
        row = self._selected_line()
        if row is None or not self.current_cart_id:
            return
        try:
            self.container.cart.remove_item(
                self.user.user_id, self.current_cart_id, row["dish_id"]
            )
        except DomainError as error:
            show_error(self, error)
            return
        self._load_cart()

    def _clear(self) -> None:
        if not self.current_cart_id:
            return
        if not confirm(self, "确定清空当前店铺购物车吗？"):
            return
        try:
            self.container.cart.clear(self.user.user_id, self.current_cart_id)
        except DomainError as error:
            show_error(self, error)
            return
        self._load_cart()

    def _manage_address(self) -> None:
        dialog = AddressDialog(self, self.container, self.user)
        address_id = dialog.show_modal()
        self._refresh_addresses()
        if address_id:
            for label, value in self.address_map.items():
                if value == address_id:
                    self.address_var.set(label)
                    break
            self._refresh_quote()

    def _submit(self) -> None:
        if not self.current_cart_id:
            return
        address_id = self.address_map.get(self.address_var.get())
        if not address_id:
            show_error(self, "请选择收货地址")
            return
        try:
            quote = self.container.cart.quote(
                self.user.user_id, self.current_cart_id, address_id
            )
        except DomainError as error:
            show_error(self, error)
            return
        if not quote.can_submit:
            show_error(self, "；".join(quote.errors))
            return
        if not confirm(
            self,
            f"确认向「{quote.store.name}」提交订单并支付 {quote.total_amount.format()} 吗？",
        ):
            return
        try:
            order = self.container.order.place_order(
                self.user,
                self.current_cart_id,
                address_id,
                self.remark_var.get(),
                self.channel_var.get(),
                auto_pay=True,
            )
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, f"下单成功！订单号：{order.order_no}")
        self.remark_var.set("")
        self.view.refresh()
        self.view.orders.load_orders(keyword=order.order_no)


class OrdersPanel(ttk.Frame):
    """我的订单查询。"""

    def __init__(self, parent: tk.Misc, view: "CustomerView") -> None:
        super().__init__(parent, style="TFrame", padding=12)
        self.view = view
        self.container = view.container
        self.user = view.user
        self.keyword_var = tk.StringVar()
        self.status_var = tk.StringVar(value="全部状态")
        self.from_var = tk.StringVar()
        self.to_var = tk.StringVar()
        start, end = self.container.stats.default_range(30)
        self.from_var.set(start)
        self.to_var.set(end)
        self.orders: list[Order] = []
        self._build()
        self.load_orders()

    def _build(self) -> None:
        toolbar = Card(self, padding=12)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="订单号", style="CardMuted.TLabel").pack(side="left")
        ttk.Entry(toolbar, textvariable=self.keyword_var, width=20).pack(side="left", padx=(4, 12))
        ttk.Label(toolbar, text="开始日期", style="CardMuted.TLabel").pack(side="left")
        ttk.Entry(toolbar, textvariable=self.from_var, width=11).pack(side="left", padx=(4, 4))
        ttk.Label(toolbar, text="至", style="CardMuted.TLabel").pack(side="left")
        ttk.Entry(toolbar, textvariable=self.to_var, width=11).pack(side="left", padx=(4, 12))
        ttk.Label(toolbar, text="状态", style="CardMuted.TLabel").pack(side="left")
        self.status_combo = ttk.Combobox(
            toolbar,
            values=["全部状态", *[item.value for item in OrderStatus]],
            textvariable=self.status_var,
            state="readonly",
            width=10,
        )
        self.status_combo.pack(side="left", padx=(4, 10))
        ttk.Button(toolbar, text="查询", command=self.load_orders).pack(side="left")
        ttk.Button(toolbar, text="刷新", command=self.load_orders).pack(side="left", padx=6)
        ttk.Label(
            toolbar,
            text="可按订单号、时间区间与状态组合查询",
            style="CardMuted.TLabel",
        ).pack(side="right")

        self.table = DataTable(
            self,
            [
                ("order_no", "订单号", 200, "w"),
                ("store", "店铺", 180, "w"),
                ("created", "下单时间", 130, "w"),
                ("total", "订单金额", 90, "e"),
                ("status", "订单状态", 80, "center"),
                ("payment", "支付状态", 80, "center"),
                ("refund", "退款状态", 80, "center"),
            ],
            height=14,
        )
        self.table.pack(fill="both", expand=True, pady=(10, 0))
        self.table.on_double_click(self._detail)
        actions = ttk.Frame(self, style="TFrame")
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="查看详情", command=self._detail).pack(side="left")
        ttk.Button(actions, text="支付", command=self._pay).pack(side="left", padx=6)
        ttk.Button(actions, text="取消订单", command=self._cancel).pack(side="left")
        self.summary = ttk.Label(actions, text="", style="Muted.TLabel")
        self.summary.pack(side="right")

    def load_orders(self, keyword: str | None = None) -> None:
        if keyword is not None:
            self.keyword_var.set(keyword)
        status = None
        if self.status_var.get() != "全部状态":
            status = OrderStatus.from_value(self.status_var.get())
        try:
            self.orders = self.container.order.list_customer_orders(
                self.user,
                self.keyword_var.get().strip(),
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
                    "created": fmt_time(order.created_at),
                    "total": order.total_amount.format(),
                    "status": order.status.value,
                    "payment": order.payment_status.value,
                    "refund": order.refund_text,
                }
            )
            tags.append(tag_for_status(order.status.value))
        self.table.set_rows(rows, tags)
        self.summary.configure(text=f"共 {len(rows)} 条订单")

    def _selected(self) -> Order | None:
        row = self.table.selected()
        if row is None:
            show_error(self, "请先选择订单")
            return None
        for order in self.orders:
            if order.order_no == row["order_no"]:
                return order
        return None

    def _detail(self) -> None:
        order = self._selected()
        if order is None:
            return
        OrderDetailDialog(self, self.container, self.user, order.order_no).show_modal()

    def _pay(self) -> None:
        order = self._selected()
        if order is None:
            return
        if order.payment_status is not PaymentStatus.UNPAID:
            show_info(self, "该订单当前不需要支付")
            return
        channel = PayDialog(self, order.total_amount).show_modal()
        if not channel:
            return
        try:
            self.container.order.pay_order(self.user, order.order_no, channel)
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "支付成功")
        self.load_orders()

    def _cancel(self) -> None:
        order = self._selected()
        if order is None:
            return
        reason = ReasonDialog(
            self, "取消订单", "请输入取消原因（顾客仅可在待接单状态取消）", required=False
        ).show_modal()
        if reason is None:
            return
        try:
            self.container.order.cancel_order(
                self.user, order.order_no, reason or "顾客取消"
            )
        except DomainError as error:
            show_error(self, error)
            return
        show_info(self, "订单已取消")
        self.view.refresh()


class CustomerView(BaseView):
    """顾客端主界面。"""

    def __init__(self, app: Any, user: User) -> None:
        super().__init__(app, user, "顾客端 · 点餐", "浏览菜品、管理购物车并跟踪订单")
        self.notebook = ttk.Notebook(self.body)
        self.notebook.pack(fill="both", expand=True)
        self.menu = MenuPanel(self.notebook, self)
        self.cart = CartPanel(self.notebook, self)
        self.orders = OrdersPanel(self.notebook, self)
        self.notebook.add(self.menu, text="点餐")
        self.notebook.add(self.cart, text="购物车与下单")
        self.notebook.add(self.orders, text="我的订单")

    def refresh(self) -> None:
        self.menu.refresh()
        self.cart.refresh()
        self.orders.load_orders()
