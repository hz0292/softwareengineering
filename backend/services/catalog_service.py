"""店铺、菜品与配送范围服务。

该服务同时服务顾客端（查询）与商家端（维护），所有写操作都校验
「当前商家是否拥有该店铺」，避免越权修改。
"""

from __future__ import annotations

from backend.data.catalog_repo import (
    CategoryRepository,
    DeliveryRangeRepository,
    DishRepository,
    StoreRepository,
)
from backend.data.user_repo import UserRepository
from shared.domain.enums import BusinessStatus, ShelfStatus, UserRole
from shared.domain.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from shared.domain.ids import new_category_id, new_dish_id, new_range_id
from shared.domain.models import Category, DeliveryRange, Dish, Store, User, now
from shared.domain.money import Money

MAX_DISH_NAME_LENGTH = 30
"""菜品名称的最大字数，前后端共用同一限制。"""

MAX_DISH_NAME_TEXT = "三十"

MAX_DISH_IMAGE_LENGTH = 800_000
"""菜品图片字段的最大长度，约等于 500KB 图片编码后的字符串长度。"""

_IMAGE_PREFIXES = ("http://", "https://", "data:image/")


def _validate_image_url(image_url: str) -> str:
    """图片只允许外链或内联图片，拒绝脚本等危险协议。"""
    image_url = image_url.strip()
    if not image_url:
        return ""
    if not image_url.lower().startswith(_IMAGE_PREFIXES):
        raise ValidationError("图片地址需以 http://、https:// 或 data:image/ 开头")
    if len(image_url) > MAX_DISH_IMAGE_LENGTH:
        raise ValidationError("图片过大，请压缩后再上传（不超过 500KB）")
    return image_url


class CatalogService:
    """店铺与菜品目录。"""

    def __init__(
        self,
        stores: StoreRepository,
        ranges: DeliveryRangeRepository,
        categories: CategoryRepository,
        dishes: DishRepository,
        users: UserRepository,
    ) -> None:
        self.stores = stores
        self.ranges = ranges
        self.categories = categories
        self.dishes = dishes
        self.users = users

    # ---------- 顾客查询 ----------

    def list_stores(self, keyword: str = "") -> list[Store]:
        """顾客可见的店铺列表：已关店不再展示。"""
        return self.stores.list_all(keyword, include_closed=False)

    def get_store(self, store_id: str) -> Store:
        store = self.stores.get(store_id)
        if store is None:
            raise NotFoundError("店铺不存在")
        return store

    def list_categories(self, store_id: str | None = None) -> list[Category]:
        if store_id:
            return self.categories.list_by_store(store_id)
        return self.categories.list_all()

    def search_dishes(
        self,
        keyword: str = "",
        category_id: str | None = None,
        sort: str = "default",
        store_id: str | None = None,
    ) -> list[Dish]:
        return self.dishes.search(
            keyword=keyword,
            category_id=category_id,
            sort=sort,
            store_id=store_id,
        )

    def get_dish(self, dish_id: str) -> Dish:
        dish = self.dishes.get(dish_id)
        if dish is None:
            raise NotFoundError("菜品不存在")
        return dish

    # ---------- 商家维护 ----------

    def merchant_stores(self, merchant_id: str) -> list[Store]:
        """返回商家名下的全部店铺，按名称排序。"""
        stores = self.stores.list_by_merchant(merchant_id)
        if not stores:
            raise NotFoundError("当前商家尚未创建店铺")
        return stores

    def merchant_store(self, merchant_id: str) -> Store:
        return self.merchant_stores(merchant_id)[0]

    def get_owned_store(self, merchant_id: str, store_id: str) -> Store:
        store = self.get_store(store_id)
        if store.merchant_id != merchant_id:
            raise PermissionDeniedError("无权操作其他商家的店铺")
        return store

    def update_store(
        self,
        merchant: User,
        store_id: str,
        name: str,
        business_hours: str,
        contact: str,
        address: str,
        region_code: str,
        area_name: str,
        longitude: float,
        latitude: float,
        description: str,
    ) -> Store:
        store = self.get_owned_store(merchant.user_id, store_id)
        if not name.strip():
            raise ValidationError("店铺名称不能为空")
        if not address.strip():
            raise ValidationError("店铺地址不能为空")
        if not region_code.strip():
            raise ValidationError("区域不能为空")
        if not area_name.strip():
            raise ValidationError("片区不能为空")
        store.name = name.strip()
        store.business_hours = business_hours.strip()
        store.contact = contact.strip()
        store.address = address.strip()
        store.region_code = region_code.strip()
        store.area_name = area_name.strip()
        store.longitude = longitude
        store.latitude = latitude
        store.description = description.strip()
        self.stores.update_profile(store)
        return store

    def set_business_status(
        self, merchant: User, store_id: str, status: BusinessStatus
    ) -> None:
        self.get_owned_store(merchant.user_id, store_id)
        self.stores.update_status(store_id, status)

    def list_ranges(self, store_id: str) -> list[DeliveryRange]:
        return self.ranges.list_by_store(store_id)

    def add_range(
        self,
        merchant: User,
        store_id: str,
        region_code: str,
        area_name: str,
        max_distance_km: float,
    ) -> DeliveryRange:
        self.get_owned_store(merchant.user_id, store_id)
        if not region_code.strip() or not area_name.strip():
            raise ValidationError("区域编码与片区名称不能为空")
        if max_distance_km <= 0 or max_distance_km > 50:
            raise ValidationError("配送距离应在 0 到 50 公里之间")
        delivery_range = DeliveryRange(
            range_id=new_range_id(),
            store_id=store_id,
            region_code=region_code.strip(),
            area_name=area_name.strip(),
            max_distance_km=max_distance_km,
        )
        self.ranges.add(delivery_range)
        return delivery_range

    def delete_range(self, merchant: User, store_id: str, range_id: str) -> None:
        self.get_owned_store(merchant.user_id, store_id)
        self.ranges.delete(range_id, store_id)

    def create_category(self, merchant: User, store_id: str, name: str) -> Category:
        self.get_owned_store(merchant.user_id, store_id)
        if not name.strip():
            raise ValidationError("分类名称不能为空")
        category = Category(
            category_id=new_category_id(),
            store_id=store_id,
            name=name.strip(),
            sort_order=len(self.categories.list_by_store(store_id)) + 1,
        )
        self.categories.add(category)
        return category

    def list_merchant_dishes(
        self,
        merchant_id: str,
        store_id: str,
        keyword: str = "",
        category_id: str | None = None,
        shelf_status: ShelfStatus | None = None,
    ) -> list[Dish]:
        self.get_owned_store(merchant_id, store_id)
        return self.dishes.list_by_store(store_id, keyword, category_id, shelf_status)

    def save_dish(
        self,
        merchant: User,
        store_id: str,
        category_id: str,
        name: str,
        price: Money,
        description: str,
        shelf_status: ShelfStatus,
        dish_id: str | None = None,
        image_url: str = "",
    ) -> Dish:
        """新增或编辑菜品。"""
        self.get_owned_store(merchant.user_id, store_id)
        category = self.categories.get(category_id)
        if category is None or category.store_id != store_id:
            raise ValidationError("请选择本店的有效分类")
        if not name.strip():
            raise ValidationError("菜品名称不能为空")
        if len(name.strip()) > MAX_DISH_NAME_LENGTH:
            raise ValidationError(
                f"菜品名称不能超过{MAX_DISH_NAME_TEXT}个字"
            )
        if price.cents <= 0:
            raise ValidationError("菜品单价必须大于 0")
        image_url = _validate_image_url(image_url)
        if dish_id:
            dish = self.dishes.get(dish_id)
            if dish is None or dish.store_id != store_id:
                raise NotFoundError("菜品不存在或不属于当前店铺")
        else:
            dish = Dish(
                dish_id=new_dish_id(),
                store_id=store_id,
                category_id=category_id,
                name=name.strip(),
                price=price,
                sold_out=False,
                shelf_status=shelf_status,
                sales=0,
                description=description.strip(),
                image_url=image_url,
                updated_at=now(),
            )
            self.dishes.add(dish)
            return dish
        dish.category_id = category_id
        dish.name = name.strip()
        dish.price = price
        dish.shelf_status = shelf_status
        dish.description = description.strip()
        dish.image_url = image_url
        dish.updated_at = now()
        self.dishes.update(dish)
        return dish

    def delete_dish(self, merchant: User, dish_id: str) -> None:
        """删除本店菜品；历史订单保留菜品快照，购物车中的对应条目会被清理。"""
        dish = self.get_dish(dish_id)
        self.get_owned_store(merchant.user_id, dish.store_id)
        self.dishes.delete(dish_id, dish.store_id)

    def set_dish_shelf(
        self, merchant: User, dish_id: str, status: ShelfStatus
    ) -> None:
        dish = self.get_dish(dish_id)
        self.get_owned_store(merchant.user_id, dish.store_id)
        self.dishes.set_shelf_status(dish_id, status)

    def set_dish_sold_out(self, merchant: User, dish_id: str, sold_out: bool) -> None:
        dish = self.get_dish(dish_id)
        self.get_owned_store(merchant.user_id, dish.store_id)
        self.dishes.set_sold_out(dish_id, sold_out)

    def list_couriers(self) -> list[User]:
        return self.users.list_by_role(UserRole.COURIER)
