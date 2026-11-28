"""业务对话框：订单详情、地址、菜品编辑、指派与失败登记。"""

from __future__ import annotations

import tkinter as tk
from decimal import InvalidOperation
from tkinter import ttk
from typing import Any, Sequence

from shared.domain.enums import (
    AllocationMethod,
    RefundAction,
    ShelfStatus,
)
from shared.domain.exceptions import DomainError
from shared.domain.models import Address, Dish, Store, User
from shared.domain.money import Money
from frontend.ui.theme import COLORS, FONT_FAMILY
from frontend.ui.widgets import (
    DataTable,
    confirm,
    fmt_time,
    form_row,
    show_error,
    show_info,
    tag_for_status,
    text_area,
)


class BaseDialog(tk.Toplevel):
    """模态对话框基类。"""

    def __init__(self, parent: tk.Misc, title: str, width: int = 560, height: int = 520) -> None:
        super().__init__(parent)
        self.title(title)
        self.configure(bg=COLORS["bg"])
        self.transient(parent.winfo_toplevel())
        self.resizable(True, True)
        self.result: Any = None
        self._width = width
        self._height = height
        self.geometry(f"{width}x{height}")
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.update_idletasks()
        root = parent.winfo_toplevel()
        x = root.winfo_rootx() + max(0, (root.winfo_width() - width) // 2)
        y = root.winfo_rooty() + max(0, (root.winfo_height() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.grab_set()

    def show_modal(self) -> Any:
        self.wait_window(self)
        return self.result

    def _buttons(self, parent: tk.Misc, on_ok: Any, ok_text: str = "保存") -> None:
        button_bar = ttk.Frame(parent, style="TFrame")
        button_bar.pack(fill="x", pady=(14, 0))
        ttk.Button(button_bar, text="取消", command=self.destroy).pack(side="right")
        ttk.Button(button_bar, text=ok_text, style="Primary.TButton", command=on_ok).pack(
            side="right", padx=(0, 8)
        )


class ReasonDialog(BaseDialog):
    """原因输入框。"""

    def __init__(self, parent: tk.Misc, title: str, prompt: str, required: bool = True) -> None:
        super().__init__(parent, title, 480, 280)
        self.required = required
        frame = ttk.Frame(self, style="TFrame", padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=prompt, style="H3.TLabel").pack(anchor="w")
        self.text = text_area(frame, height=5, width=48)
        self.text.pack(fill="both", expand=True, pady=(8, 0))
        self.text.focus_set()
        self._buttons(frame, self._ok, "确认")

    def _ok(self) -> None:
        value = self.text.get("1.0", "end").strip()
        if self.required and not value:
            show_error(self, "请填写原因")
            return
        self.result = value
        self.destroy()


class PayDialog(BaseDialog):
    """选择支付渠道。"""

    def __init__(self, parent: tk.Misc, amount: Money) -> None:
        super().__init__(parent, "支付订单", 420, 220)
        frame = ttk.Frame(self, style="TFrame", padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=f"应付金额 {amount.format()}", style="H2.TLabel").pack(anchor="w")
        ttk.Label(frame, text="选择支付渠道", style="Muted.TLabel").pack(anchor="w", pady=(12, 4))
        self.channel = ttk.Combobox(
            frame,
            values=["微信支付", "支付宝", "余额支付"],
            state="readonly",
            width=24,
        )
        self.channel.current(0)
        self.channel.pack(anchor="w")
        self._buttons(frame, self._ok, "确认支付")

    def _ok(self) -> None:
        self.result = self.channel.get()
        self.destroy()


class AssignDialog(BaseDialog):
    """商家出餐后的配送安排。"""

    def __init__(self, parent: tk.Misc, couriers: Sequence[User], distance: float = 0.0) -> None:
        super().__init__(parent, "安排配送", 500, 320)
        self.couriers = list(couriers)
        frame = ttk.Frame(self, style="TFrame", padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="选择分配方式", style="H3.TLabel").pack(anchor="w")
        self.method = ttk.Combobox(
            frame,
            values=[item.value for item in AllocationMethod],
            state="readonly",
            width=24,
        )
        self.method.current(2)
        self.method.pack(anchor="w", pady=(6, 12))
        ttk.Label(frame, text="配送人员（抢单方式无需选择）", style="Muted.TLabel").pack(anchor="w")
        self.courier = ttk.Combobox(
            frame,
            values=[f"{item.name}（{item.phone}）" for item in self.couriers],
            state="readonly",
            width=30,
        )
        if self.couriers:
            self.courier.current(0)
        self.courier.pack(anchor="w", pady=(6, 8))
        ttk.Label(
            frame,
            text=f"预计配送距离约 {distance:.2f} km。商家指派或平台派单会直接进入待取餐。",
            style="Muted.TLabel",
            wraplength=430,
            justify="left",
        ).pack(anchor="w", pady=(4, 0))
        self.method.bind("<<ComboboxSelected>>", self._sync)
        self._sync()
        self._buttons(frame, self._ok, "确认安排")

    def _sync(self, _event: Any = None) -> None:
        method = AllocationMethod.from_value(self.method.get())
        self.courier.configure(state="disabled" if method is AllocationMethod.GRAB else "readonly")

    def _ok(self) -> None:
        method = AllocationMethod.from_value(self.method.get())
        courier_id = None
        if method is not AllocationMethod.GRAB:
            index = self.courier.current()
            if index < 0 or not self.couriers:
                show_error(self, "请选择配送人员")
                return
            courier_id = self.couriers[index].user_id
        self.result = (method, courier_id)
        self.destroy()


class DeliveryFailDialog(BaseDialog):
    """配送失败登记。"""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, "登记配送失败", 520, 360)
        frame = ttk.Frame(self, style="TFrame", padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="失败原因（必填）", style="H3.TLabel").pack(anchor="w")
        self.text = text_area(frame, height=4, width=50)
        self.text.pack(fill="x", pady=(6, 12))
        ttk.Label(frame, text="处理方式", style="H3.TLabel").pack(anchor="w")
        self.action = tk.StringVar(value=RefundAction.REDISPATCH.value)
        ttk.Radiobutton(
            frame,
            text="重新派单（订单回到待配送）",
            value=RefundAction.REDISPATCH.value,
            variable=self.action,
        ).pack(anchor="w", pady=2)
        ttk.Radiobutton(
            frame,
            text="取消订单并退款（失败出口）",
            value=RefundAction.CANCEL_REFUND.value,
            variable=self.action,
        ).pack(anchor="w", pady=2)
        self._buttons(frame, self._ok, "提交")

    def _ok(self) -> None:
        reason = self.text.get("1.0", "end").strip()
        if not reason:
            show_error(self, "请填写配送失败原因")
            return
        self.result = (reason, RefundAction.from_value(self.action.get()))
        self.destroy()


class RangeDialog(BaseDialog):
    """新增配送范围。"""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, "新增配送范围", 460, 300)
        frame = ttk.Frame(self, style="TFrame", padding=18)
        frame.pack(fill="both", expand=True)
        self.region = tk.StringVar(value="朝阳区")
        self.area = tk.StringVar(value="建国路片区")
        self.distance = tk.StringVar(value="5")
        form_row(frame, "区域编码", ttk.Entry(frame, textvariable=self.region))
        form_row(frame, "片区名称", ttk.Entry(frame, textvariable=self.area))
        form_row(frame, "最大距离(km)", ttk.Entry(frame, textvariable=self.distance))
        ttk.Label(
            frame,
            text="收货地址区域相同且距离不超过上限时，才允许下单。",
            style="Muted.TLabel",
            wraplength=400,
        ).pack(anchor="w", pady=(10, 0))
        self._buttons(frame, self._ok, "添加")

    def _ok(self) -> None:
        try:
            distance = float(self.distance.get())
        except ValueError:
            show_error(self, "距离必须是数字")
            return
        self.result = (self.region.get().strip(), self.area.get().strip(), distance)
        self.destroy()


class DishEditorDialog(BaseDialog):
    """新增或编辑菜品，带顾客视角预览。"""

    def __init__(
        self,
        parent: tk.Misc,
        container: Any,
        merchant: User,
        store: Store,
        categories: Sequence[Any],
        dish: Dish | None = None,
    ) -> None:
        super().__init__(parent, "编辑菜品" if dish else "新增菜品", 660, 600)
        self.container = container
        self.merchant = merchant
        self.store = store
        self.categories = list(categories)
        self.dish = dish
        self.category_map = {item.name: item.category_id for item in self.categories}
        self.name_var = tk.StringVar(value=dish.name if dish else "")
        self.price_var = tk.StringVar(value=f"{dish.price.to_yuan():.2f}" if dish else "0.00")
        self.stock_var = tk.StringVar(value=str(dish.stock) if dish else "0")
        self.category_var = tk.StringVar(
            value=dish.category_name if dish and dish.category_name else (self.categories[0].name if self.categories else "")
        )
        self.shelf_var = tk.StringVar(
            value=dish.shelf_status.value if dish else ShelfStatus.ON_SHELF.value
        )
        self._build()

    def _build(self) -> None:
        outer = ttk.Frame(self, style="TFrame", padding=18)
        outer.pack(fill="both", expand=True)
        left = ttk.Frame(outer, style="Panel.TFrame", padding=16)
        left.pack(side="left", fill="both", expand=True, padx=(0, 12))
        right = ttk.Frame(outer, style="Panel.TFrame", padding=16, width=220)
        right.pack(side="left", fill="y")
        right.pack_propagate(False)

        ttk.Label(left, text="菜品信息", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w", pady=(0, 10))
        form_row(left, "菜品名称", ttk.Entry(left, textvariable=self.name_var), 10)
        category = ttk.Combobox(
            left,
            values=list(self.category_map.keys()),
            textvariable=self.category_var,
            state="readonly",
        )
        form_row(left, "分类", category, 10)
        form_row(left, "单价(元)", ttk.Entry(left, textvariable=self.price_var), 10)
        form_row(left, "库存", ttk.Entry(left, textvariable=self.stock_var), 10)
        shelf = ttk.Combobox(
            left,
            values=[item.value for item in ShelfStatus],
            textvariable=self.shelf_var,
            state="readonly",
        )
        form_row(left, "上架状态", shelf, 10)
        ttk.Label(left, text="菜品描述", style="CardMuted.TLabel").pack(anchor="w", pady=(8, 4))
        self.description = text_area(left, height=5)
        self.description.pack(fill="x")
        if self.dish:
            self.description.insert("1.0", self.dish.description)

        ttk.Label(right, text="顾客视角预览", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w")
        ttk.Frame(right, style="Card.TFrame", height=90).pack(fill="x", pady=(10, 8))
        self.preview_name = ttk.Label(right, text="菜品名称", style="Card.TLabel", font=(FONT_FAMILY, 12, "bold"))
        self.preview_name.pack(anchor="w")
        ttk.Label(right, text=self.store.name, style="CardMuted.TLabel").pack(anchor="w", pady=(2, 6))
        self.preview_price = ttk.Label(right, text="¥0.00", style="CardPrice.TLabel")
        self.preview_price.pack(anchor="w")
        self.preview_stock = ttk.Label(right, text="库存 0", style="CardMuted.TLabel")
        self.preview_stock.pack(anchor="w", pady=(2, 0))
        self.preview_status = ttk.Label(right, text="可售", style="CardSuccess.TLabel")
        self.preview_status.pack(anchor="w", pady=(6, 0))
        ttk.Label(
            right,
            text="改价只影响新订单；\n库存为 0 或售罄时顾客不可下单。",
            style="CardMuted.TLabel",
            wraplength=180,
            justify="left",
        ).pack(anchor="w", pady=(16, 0))
        for variable in (self.name_var, self.price_var, self.stock_var, self.shelf_var):
            variable.trace_add("write", lambda *_: self._update_preview())
        self._update_preview()
        self._buttons(left, self._ok, "保存菜品")

    def _update_preview(self) -> None:
        self.preview_name.configure(text=self.name_var.get() or "菜品名称")
        try:
            price = Money.from_yuan(self.price_var.get() or "0")
            self.preview_price.configure(text=price.format())
        except Exception:
            self.preview_price.configure(text="¥--")
        try:
            stock = int(self.stock_var.get() or "0")
        except ValueError:
            stock = 0
        self.preview_stock.configure(text=f"库存 {stock}")
        if self.shelf_var.get() == ShelfStatus.OFF_SHELF.value:
            self.preview_status.configure(text="已下架", style="CardDanger.TLabel")
        elif stock <= 0:
            self.preview_status.configure(text="售罄", style="CardDanger.TLabel")
        else:
            self.preview_status.configure(text="可售", style="CardSuccess.TLabel")

    def _ok(self) -> None:
        name = self.name_var.get().strip()
        category_name = self.category_var.get()
        if category_name not in self.category_map:
            show_error(self, "请选择分类")
            return
        try:
            price = Money.from_yuan(self.price_var.get().strip())
            stock = int(self.stock_var.get().strip())
        except (InvalidOperation, ValueError):
            show_error(self, "价格或库存格式不正确")
            return
        try:
            dish = self.container.catalog.save_dish(
                self.merchant,
                self.store.store_id,
                self.category_map[category_name],
                name,
                price,
                stock,
                self.description.get("1.0", "end").strip(),
                ShelfStatus.from_value(self.shelf_var.get()),
                self.dish.dish_id if self.dish else None,
            )
        except DomainError as error:
            show_error(self, error)
            return
        self.result = dish
        self.destroy()


class AddressDialog(BaseDialog):
    """顾客地址管理。"""

    def __init__(self, parent: tk.Misc, container: Any, customer: User) -> None:
        super().__init__(parent, "收货地址管理", 820, 620)
        self.container = container
        self.customer = customer
        self.addresses: list[Address] = []
        self.editing_id: str | None = None
        self.contact = tk.StringVar()
        self.phone = tk.StringVar()
        self.detail = tk.StringVar()
        self.region = tk.StringVar(value="朝阳区")
        self.longitude = tk.StringVar(value="116.397")
        self.latitude = tk.StringVar(value="39.908")
        self.is_default = tk.BooleanVar(value=False)
        self._build()
        self.refresh()

    def _build(self) -> None:
        outer = ttk.Frame(self, style="TFrame", padding=16)
        outer.pack(fill="both", expand=True)
        top = ttk.Frame(outer, style="TFrame")
        top.pack(fill="both", expand=True)
        self.table = DataTable(
            top,
            [
                ("contact", "联系人", 90, "w"),
                ("phone", "电话", 120, "w"),
                ("detail", "地址明细", 300, "w"),
                ("region", "区域", 80, "w"),
                ("default", "默认", 60, "center"),
            ],
            height=9,
        )
        self.table.pack(side="left", fill="both", expand=True, padx=(0, 14))
        self.table.tree.bind("<<TreeviewSelect>>", lambda _event: self._load_selected())
        form = ttk.Frame(top, style="Card.TFrame", padding=14, width=320)
        form.pack(side="left", fill="y")
        form.pack_propagate(False)
        ttk.Label(form, text="地址信息", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w", pady=(0, 8))
        form_row(form, "联系人", ttk.Entry(form, textvariable=self.contact), 8)
        form_row(form, "联系电话", ttk.Entry(form, textvariable=self.phone), 8)
        form_row(form, "地址明细", ttk.Entry(form, textvariable=self.detail), 8)
        form_row(form, "区域编码", ttk.Entry(form, textvariable=self.region), 8)
        form_row(form, "经度", ttk.Entry(form, textvariable=self.longitude), 8)
        form_row(form, "纬度", ttk.Entry(form, textvariable=self.latitude), 8)
        ttk.Checkbutton(form, text="设为默认地址", variable=self.is_default).pack(anchor="w", pady=(6, 10))
        ttk.Button(form, text="新增地址", style="Primary.TButton", command=self._new).pack(fill="x", pady=3)
        ttk.Button(form, text="保存当前地址", command=self._save).pack(fill="x", pady=3)
        ttk.Button(form, text="删除选中地址", command=self._delete).pack(fill="x", pady=3)
        ttk.Button(form, text="设为默认", command=self._set_default).pack(fill="x", pady=3)
        ttk.Button(form, text="关闭", command=self._close).pack(fill="x", pady=(12, 3))
        ttk.Label(
            outer,
            text="区域编码需与店铺配送范围的区域一致，例如「朝阳区」。经纬度用于计算配送距离。",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(10, 0))

    def refresh(self) -> None:
        self.addresses = self.container.account.list_addresses(self.customer.user_id)
        rows = [
            {
                "contact": item.contact,
                "phone": item.phone,
                "detail": item.detail,
                "region": item.region_code,
                "default": "是" if item.is_default else "",
            }
            for item in self.addresses
        ]
        self.table.set_rows(rows)
        if self.addresses and self.table.selected() is None:
            self.table.tree.selection_set("0")

    def _load_selected(self) -> None:
        index = self.table.selected_index()
        if index is None or index >= len(self.addresses):
            return
        item = self.addresses[index]
        self.editing_id = item.address_id
        self.contact.set(item.contact)
        self.phone.set(item.phone)
        self.detail.set(item.detail)
        self.region.set(item.region_code)
        self.longitude.set(str(item.longitude))
        self.latitude.set(str(item.latitude))
        self.is_default.set(item.is_default)

    def _new(self) -> None:
        self.editing_id = None
        self.contact.set("")
        self.phone.set("")
        self.detail.set("")
        self.region.set("朝阳区")
        self.longitude.set("116.397")
        self.latitude.set("39.908")
        self.is_default.set(not self.addresses)
        self.table.tree.selection_remove(self.table.tree.selection())

    def _save(self) -> None:
        try:
            lon = float(self.longitude.get() or "0")
            lat = float(self.latitude.get() or "0")
            if self.editing_id:
                address = self.container.account.update_address(
                    self.customer.user_id,
                    self.editing_id,
                    self.contact.get(),
                    self.phone.get(),
                    self.detail.get(),
                    self.region.get(),
                    lon,
                    lat,
                    self.is_default.get(),
                )
            else:
                address = self.container.account.add_address(
                    self.customer.user_id,
                    self.contact.get(),
                    self.phone.get(),
                    self.detail.get(),
                    self.region.get(),
                    lon,
                    lat,
                    self.is_default.get(),
                )
        except DomainError as error:
            show_error(self, error)
            return
        except ValueError:
            show_error(self, "经纬度格式不正确")
            return
        self.result = address.address_id
        self.refresh()
        show_info(self, "地址已保存")

    def _delete(self) -> None:
        index = self.table.selected_index()
        if index is None or index >= len(self.addresses):
            show_error(self, "请选择要删除的地址")
            return
        if not confirm(self, "确定删除该地址吗？"):
            return
        try:
            self.container.account.delete_address(
                self.customer.user_id, self.addresses[index].address_id
            )
        except DomainError as error:
            show_error(self, error)
            return
        self._new()
        self.refresh()

    def _set_default(self) -> None:
        index = self.table.selected_index()
        if index is None or index >= len(self.addresses):
            show_error(self, "请选择地址")
            return
        try:
            self.container.account.set_default(
                self.customer.user_id, self.addresses[index].address_id
            )
        except DomainError as error:
            show_error(self, error)
            return
        self.refresh()

    def _close(self) -> None:
        index = self.table.selected_index()
        if index is not None and index < len(self.addresses):
            self.result = self.addresses[index].address_id
        self.destroy()


class OrderDetailDialog(BaseDialog):
    """订单详情：状态、菜品、地址、支付退款、配送与轨迹。"""

    def __init__(self, parent: tk.Misc, container: Any, viewer: User, order_no: str) -> None:
        super().__init__(parent, f"订单详情 {order_no}", 900, 760)
        self.container = container
        self.viewer = viewer
        self.order_no = order_no
        self._build()

    def _build(self) -> None:
        try:
            detail = self.container.order.get_detail(self.order_no, self.viewer)
        except DomainError as error:
            show_error(self, error)
            self.destroy()
            return
        outer = ttk.Frame(self, style="TFrame", padding=16)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer, style="Panel.TFrame", padding=14)
        header.pack(fill="x")
        order = detail.order
        ttk.Label(header, text=order.order_no, style="Card.TLabel", font=(FONT_FAMILY, 15, "bold")).pack(side="left")
        ttk.Label(
            header,
            text=f"  {order.status.value}  ",
            style="Card.TLabel",
            foreground=COLORS["primary"],
        ).pack(side="left", padx=8)
        ttk.Label(
            header,
            text=f"下单时间 {fmt_time(order.created_at)}   店铺 {order.store_name}",
            style="CardMuted.TLabel",
        ).pack(side="left", padx=12)
        ttk.Label(header, text=order.total_amount.format(), style="CardPrice.TLabel").pack(side="right")

        info = ttk.Frame(outer, style="Panel.TFrame", padding=14)
        info.pack(fill="x", pady=(10, 0))
        left = ttk.Frame(info, style="Card.TFrame")
        left.pack(side="left", fill="x", expand=True)
        right = ttk.Frame(info, style="Card.TFrame")
        right.pack(side="left", fill="x", expand=True)
        self._info(left, "收货人", f"{order.contact_snapshot}  {order.phone_snapshot}")
        self._info(left, "收货地址", order.address_snapshot)
        self._info(left, "订单备注", order.remark or "-")
        self._info(left, "取消原因", order.cancel_reason or "-")
        payment_text = detail.payment.status.value if detail.payment else "-"
        refund_text = detail.refund.status.value if detail.refund else "无"
        self._info(right, "支付状态", f"{payment_text}（{detail.payment.channel if detail.payment else '-'}）")
        self._info(right, "退款状态", refund_text)
        if detail.delivery:
            task = detail.delivery
            courier = detail.courier.name if detail.courier else "待分配"
            self._info(right, "配送状态", f"{task.status.value} / {courier}")
            self._info(right, "配送距离", f"{task.distance_km:.2f} km")
        else:
            self._info(right, "配送状态", "尚未创建配送任务")

        ttk.Label(outer, text="菜品明细", style="H3.TLabel").pack(anchor="w", pady=(12, 4))
        items = DataTable(
            outer,
            [
                ("name", "菜品", 200, "w"),
                ("category", "分类", 90, "w"),
                ("price", "单价", 90, "e"),
                ("qty", "数量", 70, "center"),
                ("amount", "金额", 90, "e"),
                ("remark", "备注", 180, "w"),
            ],
            height=5,
        )
        items.pack(fill="x")
        items.set_rows(
            [
                {
                    "name": item.dish_name,
                    "category": item.category_name,
                    "price": item.unit_price.format(),
                    "qty": item.quantity,
                    "amount": item.amount.format(),
                    "remark": item.remark or "-",
                }
                for item in detail.items
            ]
        )

        bottom = ttk.Frame(outer, style="TFrame")
        bottom.pack(fill="both", expand=True, pady=(12, 0))
        timeline = ttk.Frame(bottom, style="Panel.TFrame", padding=12)
        timeline.pack(side="left", fill="both", expand=True, padx=(0, 10))
        ttk.Label(timeline, text="状态时间线", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w")
        table = DataTable(
            timeline,
            [
                ("time", "时间", 140, "w"),
                ("from", "变更前", 80, "center"),
                ("to", "变更后", 80, "center"),
                ("operator", "操作人", 90, "w"),
                ("reason", "原因", 160, "w"),
            ],
            height=7,
        )
        table.pack(fill="both", expand=True, pady=(6, 0))
        table.set_rows(
            [
                {
                    "time": fmt_time(change.changed_at),
                    "from": change.from_status.value,
                    "to": change.to_status.value,
                    "operator": change.operator_name,
                    "reason": change.reason or "-",
                }
                for change in detail.status_changes
            ],
            [tag_for_status(change.to_status.value) for change in detail.status_changes],
        )
        side = ttk.Frame(bottom, style="Panel.TFrame", padding=12, width=250)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        ttk.Label(side, text="金额与配送", style="Card.TLabel", font=(FONT_FAMILY, 13, "bold")).pack(anchor="w")
        self._info(side, "商品金额", order.goods_amount.format())
        self._info(side, "配送费", order.delivery_fee.format())
        self._info(side, "应付金额", order.total_amount.format())
        if detail.delivery:
            self._info(side, "接单时间", fmt_time(detail.delivery.accepted_at))
            self._info(side, "取餐时间", fmt_time(detail.delivery.picked_at))
            self._info(side, "送达时间", fmt_time(detail.delivery.delivered_at))
            if detail.delivery.failed_reason:
                self._info(side, "失败原因", detail.delivery.failed_reason)
        ttk.Button(side, text="关闭", command=self.destroy).pack(side="bottom", fill="x", pady=(12, 0))

    @staticmethod
    def _info(parent: tk.Misc, label: str, value: str) -> None:
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=2)
        ttk.Label(row, text=label, style="CardMuted.TLabel", width=10).pack(side="left")
        ttk.Label(row, text=value, style="Card.TLabel", wraplength=330, justify="left").pack(side="left", fill="x", expand=True)
