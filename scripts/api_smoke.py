"""前后端联调冒烟测试：启动 HTTP 后端，用客户端跑通完整订单流程。"""

from __future__ import annotations

# pylint: disable=wrong-import-position
import sys
from pathlib import Path
from tempfile import gettempdir

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from backend.server import ApiServer
from backend.services.container import ServiceContainer
from frontend.api_client import ApiClient
from shared.domain.enums import AllocationMethod, OrderStatus, UserRole


def main() -> None:
    db_path = Path(gettempdir()) / "waimai_api_smoke.db"
    if db_path.exists():
        db_path.unlink()
    container = ServiceContainer.create(db_path, reset=True)
    server = ApiServer(container, port=0)
    server.start_background()
    clients: list[ApiClient] = []
    try:
        customer = ApiClient(server.base_url)
        merchant = ApiClient(server.base_url)
        courier = ApiClient(server.base_url)
        admin = ApiClient(server.base_url)
        clients.extend([customer, merchant, courier, admin])

        customer_user = customer.auth.login("customer1", "123456", UserRole.CUSTOMER)
        merchant_user = merchant.auth.login("merchant1", "123456", UserRole.MERCHANT)
        courier_user = courier.auth.login("courier1", "123456", UserRole.COURIER)
        admin.auth.login("admin", "123456", UserRole.ADMIN)

        dishes = customer.catalog.search_dishes()
        assert dishes
        cart = customer.cart.add_dish(customer_user.user_id, dishes[0].dish_id, 2)
        address = customer.account.default_address(customer_user.user_id)
        assert address is not None
        quote = customer.cart.quote(customer_user.user_id, cart.cart_id, address.address_id)
        assert quote.can_submit, quote.errors
        print("试算：", quote.total_amount.format())

        order = customer.order.place_order(
            customer_user, cart.cart_id, address.address_id, "少辣", "微信支付"
        )
        print("下单：", order.order_no, order.status.value, order.payment_status.value)

        merchant.order.accept_order(merchant_user, order.order_no)
        task = merchant.order.mark_ready(
            merchant_user, order.order_no, AllocationMethod.GRAB
        )
        print("出餐：", task.status.value)

        board = courier.delivery.board(courier_user)
        assert any(item.order.order_no == order.order_no for item in board)
        courier.delivery.grab(courier_user, order.order_no)
        courier.delivery.pickup(courier_user, order.order_no)
        courier.delivery.deliver(courier_user, order.order_no)
        detail = customer.order.get_detail(order.order_no, customer_user)
        assert detail.order.status is OrderStatus.COMPLETED
        print("送达：", detail.order.status.value)

        summary = admin.stats.summary(*admin.stats.default_range(30))
        print("统计：", summary.order_count, summary.sales_amount.format())
        print("前后端联调冒烟测试通过")
    finally:
        for client in clients:
            client.close()
        server.shutdown()
        container.close()
        if db_path.exists():
            db_path.unlink()


if __name__ == "__main__":
    main()
