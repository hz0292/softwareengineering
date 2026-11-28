"""购物车与结算试算服务。

结算试算不写数据库，只做规则校验与金额计算；
真正下单时订单服务会在同一事务内再次校验并锁定库存。
"""

from __future__ import annotations

from backend.data.cart_repo import CartRepository
from backend.data.catalog_repo import DeliveryRangeRepository, DishRepository, StoreRepository
from backend.data.user_repo import AddressRepository
from shared.domain.enums import BusinessStatus
from shared.domain.exceptions import (
    InsufficientStockError,
    NotFoundError,
    StoreUnavailableError,
    ValidationError,
)
from shared.domain.models import Address, Cart, CartLine, CheckoutQuote, distance_km
from shared.domain.money import Money

DELIVERY_FEE = Money.from_cents(300)


class CartService:
    """购物车操作与结算试算。"""

    def __init__(
        self,
        carts: CartRepository,
        dishes: DishRepository,
        stores: StoreRepository,
        addresses: AddressRepository,
        ranges: DeliveryRangeRepository,
    ) -> None:
        self.carts = carts
        self.dishes = dishes
        self.stores = stores
        self.addresses = addresses
        self.ranges = ranges

    def list_carts(self, customer_id: str) -> list[Cart]:
        return self.carts.list_by_customer(customer_id)

    def get_cart(self, customer_id: str, store_id: str) -> Cart | None:
        return self.carts.get_by_customer_store(customer_id, store_id)

    def lines(self, cart_id: str) -> list[CartLine]:
        return self.carts.get_lines(cart_id)

    def add_dish(self, customer_id: str, dish_id: str, quantity: int = 1) -> Cart:
        """加入购物车；库存按「已在购物车的数量 + 本次数量」校验。"""
        if quantity <= 0:
            raise ValidationError("数量必须大于 0")
        dish = self.dishes.get(dish_id)
        if dish is None:
            raise NotFoundError("菜品不存在")
        if dish.store_status is not BusinessStatus.OPEN:
            raise StoreUnavailableError(f"店铺当前「{dish.store_status.value}」，暂不接单")
        if not dish.is_available:
            raise ValidationError(f"「{dish.name}」当前不可售（{dish.availability_text}）")
        cart = self.carts.get_or_create(customer_id, dish.store_id)
        current = self.carts.item_quantity(cart.cart_id, dish_id)
        if current + quantity > dish.stock:
            raise InsufficientStockError(f"「{dish.name}」库存仅剩 {dish.stock} 份")
        self.carts.add_item(cart.cart_id, dish_id, quantity)
        return cart

    def set_quantity(
        self, customer_id: str, cart_id: str, dish_id: str, quantity: int
    ) -> None:
        cart = self._owned_cart(customer_id, cart_id)
        dish = self.dishes.get(dish_id)
        if dish is None:
            raise NotFoundError("菜品不存在")
        if quantity < 0:
            raise ValidationError("数量不能为负数")
        if quantity > 0 and not dish.is_available:
            raise ValidationError(f"「{dish.name}」当前不可售")
        if quantity > dish.stock:
            raise InsufficientStockError(f"「{dish.name}」库存仅剩 {dish.stock} 份")
        self.carts.set_quantity(cart.cart_id, dish_id, quantity)

    def remove_item(self, customer_id: str, cart_id: str, dish_id: str) -> None:
        cart = self._owned_cart(customer_id, cart_id)
        self.carts.remove_item(cart.cart_id, dish_id)

    def clear(self, customer_id: str, cart_id: str) -> None:
        cart = self._owned_cart(customer_id, cart_id)
        self.carts.clear(cart.cart_id)

    def quote(self, customer_id: str, cart_id: str, address_id: str) -> CheckoutQuote:
        """计算金额并返回地址、营业状态、库存、配送范围校验结果。"""
        cart = self._owned_cart(customer_id, cart_id)
        store = self.stores.get(cart.store_id)
        if store is None:
            raise NotFoundError("店铺不存在")
        lines = self.carts.get_lines(cart_id)
        address = self.addresses.get(address_id)
        errors: list[str] = []
        if address is not None and address.customer_id != customer_id:
            address = None
        if not lines:
            errors.append("购物车为空")
        if store.status is not BusinessStatus.OPEN:
            errors.append(f"店铺当前「{store.status.value}」，不可提交新订单")
        for line in lines:
            if not line.dish.is_available:
                errors.append(f"「{line.dish.name}」当前不可售（{line.dish.availability_text}）")
            elif line.quantity > line.dish.stock:
                errors.append(f"「{line.dish.name}」库存仅剩 {line.dish.stock} 份")
        address_ok = address is not None and address.is_complete
        if address is None:
            errors.append("请选择收货地址")
        elif not address_ok:
            errors.append("收货地址信息不完整")
        distance = 0.0
        range_ok = False
        if address is not None:
            distance = distance_km(
                store.latitude, store.longitude, address.latitude, address.longitude
            )
            ranges = self.ranges.list_by_store(store.store_id)
            if ranges:
                range_ok = any(item.contains(address, distance) for item in ranges)
            else:
                range_ok = address.region_code == store.region_code and distance <= 5.0
            if not range_ok:
                errors.append("收货地址超出配送范围")
        goods = sum((line.subtotal for line in lines), Money.zero())
        total = goods + DELIVERY_FEE if lines else Money.zero()
        return CheckoutQuote(
            store=store,
            address=address,
            lines=lines,
            goods_amount=goods,
            delivery_fee=DELIVERY_FEE if lines else Money.zero(),
            total_amount=total,
            address_ok=address_ok,
            range_ok=range_ok,
            distance_km=distance,
            errors=errors,
        )

    def _owned_cart(self, customer_id: str, cart_id: str) -> Cart:
        cart = self.carts.get(cart_id)
        if cart is None or cart.customer_id != customer_id:
            raise NotFoundError("购物车不存在")
        return cart

    def address_for_customer(self, customer_id: str, address_id: str) -> Address:
        address = self.addresses.get(address_id)
        if address is None or address.customer_id != customer_id:
            raise NotFoundError("收货地址不存在")
        return address
