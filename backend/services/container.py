"""后端服务容器。

集中装配仓储与服务，HTTP 路由层只依赖这个容器，方便替换为测试数据库。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend.data.audit_repo import NotificationRepository, OperationLogRepository
from backend.data.account_request_repo import AccountRequestRepository
from backend.data.cart_repo import CartRepository
from backend.data.catalog_repo import (
    CategoryRepository,
    DeliveryRangeRepository,
    DishRepository,
    StoreRepository,
)
from backend.data.database import Database
from backend.data.delivery_repo import DeliveryTaskRepository
from backend.data.order_repo import (
    OrderRepository,
    PaymentRepository,
    RefundRepository,
)
from backend.data.profile_change_repo import ProfileChangeRepository
from backend.data.region_repo import RegionRepository
from backend.data.seed import seed_demo_data
from backend.data.user_repo import AddressRepository, UserRepository
from backend.services.account_service import AccountService
from backend.services.admin_service import AdminService
from backend.services.approval_service import ApprovalService
from backend.services.audit_service import AuditService
from backend.services.auth_service import AuthService
from backend.services.cart_service import CartService
from backend.services.catalog_service import CatalogService
from backend.services.delivery_service import DeliveryService
from backend.services.notification_service import NotificationService
from backend.services.order_service import OrderService
from backend.services.payment_service import PaymentService
from backend.services.registration_service import RegistrationService
from backend.services.stats_service import StatsService

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "app.db"


@dataclass
class ServiceContainer:
    """应用级服务定位器。"""

    db: Database
    users: UserRepository
    addresses: AddressRepository
    stores: StoreRepository
    ranges: DeliveryRangeRepository
    categories: CategoryRepository
    dishes: DishRepository
    carts: CartRepository
    orders: OrderRepository
    payments: PaymentRepository
    refunds: RefundRepository
    tasks: DeliveryTaskRepository
    notifications_repo: NotificationRepository
    logs_repo: OperationLogRepository
    account_requests: AccountRequestRepository
    profiles: ProfileChangeRepository
    regions: RegionRepository
    audit: AuditService
    notice: NotificationService
    auth: AuthService
    account: AccountService
    catalog: CatalogService
    cart: CartService
    payment: PaymentService
    order: OrderService
    delivery: DeliveryService
    admin: AdminService
    stats: StatsService
    registration: RegistrationService
    approval: ApprovalService

    @classmethod
    def create(
        cls,
        db_path: str | Path = DEFAULT_DB_PATH,
        *,
        seed: bool = True,
        reset: bool = False,
    ) -> "ServiceContainer":
        """装配全部依赖，并按需写入演示数据。"""
        db = Database(db_path)
        if seed:
            seed_demo_data(db, force=reset)
        users = UserRepository(db)
        addresses = AddressRepository(db)
        stores = StoreRepository(db)
        ranges = DeliveryRangeRepository(db)
        categories = CategoryRepository(db)
        dishes = DishRepository(db)
        carts = CartRepository(db)
        orders = OrderRepository(db)
        payments = PaymentRepository(db)
        refunds = RefundRepository(db)
        tasks = DeliveryTaskRepository(db)
        notifications_repo = NotificationRepository(db)
        logs_repo = OperationLogRepository(db)
        account_requests = AccountRequestRepository(db)
        profiles = ProfileChangeRepository(db)
        regions = RegionRepository(db)
        audit = AuditService(logs_repo)
        notice = NotificationService(notifications_repo)
        auth = AuthService(users)
        account = AccountService(addresses, users)
        catalog = CatalogService(stores, ranges, categories, dishes, users)
        cart = CartService(carts, dishes, stores, addresses, ranges)
        payment = PaymentService(
            db, orders, payments, refunds, stores, audit, notice
        )
        order = OrderService(
            db,
            orders,
            carts,
            dishes,
            stores,
            users,
            tasks,
            cart,
            payment,
            audit,
            notice,
        )
        delivery = DeliveryService(
            db, tasks, orders, stores, users, regions, order, audit, notice
        )
        admin = AdminService(
            stores, dishes, orders, users, tasks, logs_repo, audit, notice
        )
        stats = StatsService(orders, refunds)
        registration = RegistrationService(
            db, users, stores, categories, account_requests, audit, notice
        )
        approval = ApprovalService(
            db, profiles, stores, ranges, users, audit, notice
        )
        return cls(
            db=db,
            users=users,
            addresses=addresses,
            stores=stores,
            ranges=ranges,
            categories=categories,
            dishes=dishes,
            carts=carts,
            orders=orders,
            payments=payments,
            refunds=refunds,
            tasks=tasks,
            notifications_repo=notifications_repo,
            logs_repo=logs_repo,
            account_requests=account_requests,
            profiles=profiles,
            regions=regions,
            audit=audit,
            notice=notice,
            auth=auth,
            account=account,
            catalog=catalog,
            cart=cart,
            payment=payment,
            order=order,
            delivery=delivery,
            admin=admin,
            stats=stats,
            registration=registration,
            approval=approval,
        )

    def close(self) -> None:
        self.db.close()
