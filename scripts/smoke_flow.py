"""无界面冒烟脚本：完整跑通一次下单—接单—配送—送达。"""

from __future__ import annotations

# pylint: disable=wrong-import-position
import sys
from pathlib import Path
from tempfile import gettempdir

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from shared.domain.enums import AllocationMethod, OrderStatus, UserRole
from backend.services.container import ServiceContainer


def main() -> None:
    db_path = Path(gettempdir()) / "waimai_smoke.db"
    if db_path.exists():
        db_path.unlink()
    container = ServiceContainer.create(db_path, reset=True)
    try:
        customer = container.auth.login("customer1", "123456", UserRole.CUSTOMER)
        merchant = container.auth.login("merchant1", "123456", UserRole.MERCHANT)
        courier = container.auth.login("courier1", "123456", UserRole.COURIER)
        admin = container.auth.login("admin", "123456", UserRole.ADMIN)

        cart = container.cart.add_dish(customer.user_id, "d1", 2)
        address = container.account.default_address(customer.user_id)
        assert address is not None
        quote = container.cart.quote(customer.user_id, cart.cart_id, address.address_id)
        assert quote.can_submit, quote.errors
        print("试算：", quote.goods_amount.format(), quote.delivery_fee.format(), quote.total_amount.format())

        order = container.order.place_order(
            customer, cart.cart_id, address.address_id, "少辣", "微信支付"
        )
        print("下单：", order.order_no, order.status.value, order.payment_status.value)

        container.order.accept_order(merchant, order.order_no)
        print("接单：", container.orders.get(order.order_no).status.value)

        task = container.order.mark_ready(
            merchant, order.order_no, AllocationMethod.MERCHANT_ASSIGN, courier.user_id
        )
        print("出餐：", container.orders.get(order.order_no).status.value, task.status.value)

        container.delivery.pickup(courier, order.order_no)
        print("取餐：", container.orders.get(order.order_no).status.value)
        container.delivery.deliver(courier, order.order_no)
        done = container.orders.get(order.order_no)
        print("送达：", done.status.value, done.completed_at)

        summary = container.stats.summary(*container.stats.default_range(30))
        print(
            "统计：",
            summary.order_count,
            summary.sales_amount.format(),
            summary.refund_count,
            summary.valid_order_count,
        )
        print("管理员登录：", admin.name)
        assert done.status is OrderStatus.COMPLETED
    finally:
        container.close()
        if db_path.exists():
            db_path.unlink()
    print("冒烟测试通过")


if __name__ == "__main__":
    main()
