"""店铺与菜品目录测试。"""

from __future__ import annotations

import unittest

from shared.domain.enums import BusinessStatus, ShelfStatus
from shared.domain.exceptions import (
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from shared.domain.money import Money
from shared.domain.models import Store
from tests.base import ServiceTestCase


class CatalogQueryTest(ServiceTestCase):
    def test_search_only_on_shelf_by_default(self) -> None:
        dishes = self.container.catalog.search_dishes()
        ids = {dish.dish_id for dish in dishes}
        self.assertIn("d1", ids)
        self.assertIn("d2", ids)  # 售罄但仍上架，需要展示给顾客
        self.assertNotIn("d3", ids)  # 已下架
        self.assertIn("d4", ids)

    def test_search_include_off_shelf(self) -> None:
        dishes = self.container.dishes.search(include_off_shelf=True)
        self.assertIn("d3", {dish.dish_id for dish in dishes})

    def test_search_keyword_and_category(self) -> None:
        by_name = self.container.catalog.search_dishes("牛肉")
        self.assertEqual([dish.dish_id for dish in by_name], ["d1"])
        by_store = self.container.catalog.search_dishes("一面之缘")
        self.assertEqual([dish.dish_id for dish in by_store], ["d4"])
        by_category = self.container.catalog.search_dishes(category_id="c1")
        self.assertEqual([dish.dish_id for dish in by_category], ["d1"])

    def test_search_by_store(self) -> None:
        dishes = self.container.catalog.search_dishes(store_id="s1")
        self.assertTrue(dishes)
        self.assertTrue(all(dish.store_id == "s1" for dish in dishes))
        ids = {dish.dish_id for dish in dishes}
        self.assertIn("d1", ids)
        self.assertNotIn("d3", ids)  # 已下架菜品不返回
        self.assertNotIn("d4", ids)  # 其他店铺的菜品不返回

    def test_sort(self) -> None:
        ascending = self.container.catalog.search_dishes(sort="price_asc")
        self.assertEqual([dish.dish_id for dish in ascending], ["d1", "d4", "d2"])
        descending = self.container.catalog.search_dishes(sort="price_desc")
        self.assertEqual([dish.dish_id for dish in descending], ["d4", "d1", "d2"])
        sales = self.container.catalog.search_dishes(sort="sales")
        self.assertEqual(sales[0].dish_id, "d1")

    def test_sold_out_dishes_sorted_last(self) -> None:
        for sort in ("default", "price_asc", "price_desc", "sales"):
            dishes = self.container.catalog.search_dishes(sort=sort)
            self.assertEqual(dishes[-1].dish_id, "d2", sort)
            self.assertTrue(all(not dish.sold_out for dish in dishes[:-1]), sort)

    def test_store_list_hides_closed_stores(self) -> None:
        self.container.db.execute(
            "UPDATE stores SET sales = 999 WHERE store_id = 's2'"
        )
        self.container.stores.update_status("s2", BusinessStatus.SUSPENDED)
        stores = self.container.catalog.list_stores()
        self.assertEqual([store.store_id for store in stores], ["s1", "s2"])

        self.container.stores.update_status("s2", BusinessStatus.CLOSED)
        stores = self.container.catalog.list_stores()
        self.assertEqual([store.store_id for store in stores], ["s1"])

        self.container.stores.update_status("s2", BusinessStatus.OPEN)
        stores = self.container.catalog.list_stores()
        self.assertEqual([store.store_id for store in stores], ["s2", "s1"])

    def test_merchant_stores_lists_all_branches(self) -> None:
        self.container.stores.add(
            Store(
                store_id="s6",
                merchant_id="u_mer",
                name="川味小馆（分店）",
                business_hours="10:00-22:00",
                contact="010-88880006",
                status=BusinessStatus.OPEN,
                sales=0,
                address="朝阳区建国路100号",
                region_code="朝阳区",
                longitude=116.3980,
                latitude=39.9085,
                description="分店",
            )
        )
        stores = self.container.catalog.merchant_stores(self.merchant.user_id)
        self.assertEqual({store.store_id for store in stores}, {"s1", "s6"})
        self.assertEqual(
            self.container.catalog.merchant_store(self.merchant.user_id).store_id,
            stores[0].store_id,
        )
        with self.assertRaises(NotFoundError):
            self.container.catalog.merchant_stores("u_cust")

    def test_availability(self) -> None:
        self.assertTrue(self.container.catalog.get_dish("d1").is_available)
        self.assertFalse(self.container.catalog.get_dish("d2").is_available)
        self.assertFalse(self.container.catalog.get_dish("d3").is_available)
        self.assertEqual(self.container.catalog.get_dish("d2").availability_text, "售罄")
        self.assertEqual(self.container.catalog.get_dish("d3").availability_text, "已下架")

    def test_get_missing_dish(self) -> None:
        with self.assertRaises(NotFoundError):
            self.container.catalog.get_dish("missing")

    def test_list_stores_and_categories(self) -> None:
        stores = self.container.catalog.list_stores()
        self.assertEqual(len(stores), 2)
        self.assertEqual(len(self.container.catalog.list_stores("一面")), 1)
        categories = self.container.catalog.list_categories("s1")
        self.assertEqual({item.name for item in categories}, {"主食", "饮品"})


class StoreMaintenanceTest(ServiceTestCase):
    def test_update_store(self) -> None:
        store = self.container.catalog.update_store(
            self.merchant,
            "s1",
            "新店名",
            "09:00-23:00",
            "010-1",
            "朝阳区新地址",
            "朝阳区",
            "建国路片区",
            116.4,
            39.9,
            "新简介",
        )
        self.assertEqual(store.name, "新店名")
        self.assertEqual(store.business_hours, "09:00-23:00")
        self.assertEqual(store.area_name, "建国路片区")

    def test_update_store_permission(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.catalog.update_store(
                self.merchant2, "s1", "x", "", "", "x", "朝阳区", "建国路片区", 0, 0, ""
            )

    def test_update_store_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.catalog.update_store(
                self.merchant, "s1", "", "", "", "x", "朝阳区", "建国路片区", 0, 0, ""
            )
        with self.assertRaises(ValidationError):
            self.container.catalog.update_store(
                self.merchant, "s1", "x", "", "", "x", "朝阳区", "", 0, 0, ""
            )

    def test_set_business_status(self) -> None:
        self.container.catalog.set_business_status(
            self.merchant, "s1", BusinessStatus.SUSPENDED
        )
        self.assertEqual(
            self.container.catalog.get_store("s1").status, BusinessStatus.SUSPENDED
        )
        with self.assertRaises(PermissionDeniedError):
            self.container.catalog.set_business_status(
                self.merchant2, "s1", BusinessStatus.OPEN
            )

    def test_ranges(self) -> None:
        ranges = self.container.catalog.list_ranges("s1")
        self.assertEqual(len(ranges), 1)
        new_range = self.container.catalog.add_range(
            self.merchant, "s1", "海淀区", "中关村片区", 8
        )
        self.assertEqual(new_range.max_distance_km, 8)
        self.container.catalog.delete_range(
            self.merchant, "s1", new_range.range_id
        )
        self.assertEqual(len(self.container.catalog.list_ranges("s1")), 1)

    def test_range_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.catalog.add_range(self.merchant, "s1", "", "x", 5)
        with self.assertRaises(ValidationError):
            self.container.catalog.add_range(self.merchant, "s1", "朝阳区", "x", 0)
        with self.assertRaises(ValidationError):
            self.container.catalog.add_range(self.merchant, "s1", "朝阳区", "x", 51)
        with self.assertRaises(PermissionDeniedError):
            self.container.catalog.add_range(self.merchant2, "s1", "朝阳区", "x", 5)


class DishMaintenanceTest(ServiceTestCase):
    def test_create_and_update_dish(self) -> None:
        dish = self.container.catalog.save_dish(
            self.merchant,
            "s1",
            "c1",
            "新菜品",
            Money.from_yuan("19.90"),
            "描述",
            ShelfStatus.ON_SHELF,
        )
        self.assertEqual(dish.price.cents, 1990)
        self.assertFalse(dish.sold_out)
        updated = self.container.catalog.save_dish(
            self.merchant,
            "s1",
            "c1",
            "改名菜品",
            Money.from_yuan("20.00"),
            "新描述",
            ShelfStatus.OFF_SHELF,
            dish.dish_id,
        )
        self.assertEqual(updated.name, "改名菜品")
        self.assertFalse(updated.sold_out)
        self.assertEqual(updated.shelf_status, ShelfStatus.OFF_SHELF)

    def test_create_dish_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.catalog.save_dish(
                self.merchant, "s1", "c1", "", Money.from_yuan("1"), "", ShelfStatus.ON_SHELF
            )
        with self.assertRaises(ValidationError):
            self.container.catalog.save_dish(
                self.merchant, "s1", "c1", "x", Money.from_yuan("0"), "", ShelfStatus.ON_SHELF
            )
        with self.assertRaises(ValidationError):
            self.container.catalog.save_dish(
                self.merchant, "s1", "c3", "x", Money.from_yuan("1"), "", ShelfStatus.ON_SHELF
            )
        with self.assertRaises(PermissionDeniedError):
            self.container.catalog.save_dish(
                self.merchant2, "s1", "c1", "x", Money.from_yuan("1"), "", ShelfStatus.ON_SHELF
            )

    def test_edit_other_store_dish(self) -> None:
        with self.assertRaises(NotFoundError):
            self.container.catalog.save_dish(
                self.merchant,
                "s1",
                "c1",
                "x",
                Money.from_yuan("1"),
                "",
                ShelfStatus.ON_SHELF,
                "d4",
            )

    def test_shelf_and_sold_out(self) -> None:
        self.container.catalog.set_dish_shelf(
            self.merchant, "d1", ShelfStatus.OFF_SHELF
        )
        self.assertEqual(
            self.container.catalog.get_dish("d1").shelf_status, ShelfStatus.OFF_SHELF
        )
        self.container.catalog.set_dish_sold_out(self.merchant, "d1", True)
        self.assertTrue(self.container.catalog.get_dish("d1").sold_out)
        self.container.catalog.set_dish_sold_out(self.merchant, "d1", False)
        self.assertFalse(self.container.catalog.get_dish("d1").sold_out)

    def test_list_merchant_dishes(self) -> None:
        dishes = self.container.catalog.list_merchant_dishes(
            self.merchant.user_id, "s1"
        )
        self.assertEqual(len(dishes), 3)
        filtered = self.container.catalog.list_merchant_dishes(
            self.merchant.user_id, "s1", shelf_status=ShelfStatus.OFF_SHELF
        )
        self.assertEqual([item.dish_id for item in filtered], ["d3"])
        with self.assertRaises(PermissionDeniedError):
            self.container.catalog.list_merchant_dishes(
                self.merchant2.user_id, "s1"
            )

    def test_list_couriers(self) -> None:
        couriers = self.container.catalog.list_couriers()
        self.assertEqual(len(couriers), 2)
        self.assertTrue(all(item.role.value == "配送人员" for item in couriers))

    def test_delete_dish(self) -> None:
        order = self.place_default_order("d1", 1)
        cart = self.add_to_cart("d1", 2, self.customer2)
        self.container.catalog.delete_dish(self.merchant, "d1")
        with self.assertRaises(NotFoundError):
            self.container.catalog.get_dish("d1")
        remaining = {dish.dish_id for dish in self.container.catalog.search_dishes()}
        self.assertNotIn("d1", remaining)
        self.assertEqual(self.container.carts.get_lines(cart.cart_id), [])
        # 历史订单保留菜品快照，不随菜单删除而消失
        items = self.container.orders.list_items(order.order_no)
        self.assertEqual([item.dish_name for item in items], ["香辣牛肉面"])

    def test_delete_dish_permission_and_missing(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.catalog.delete_dish(self.merchant2, "d1")
        with self.assertRaises(NotFoundError):
            self.container.catalog.delete_dish(self.merchant, "missing")

    def test_dish_image_url(self) -> None:
        dish = self.container.catalog.save_dish(
            self.merchant,
            "s1",
            "c1",
            "带图片的菜",
            Money.from_yuan("18.00"),
            "",
            ShelfStatus.ON_SHELF,
            None,
            "https://example.com/dish.png",
        )
        self.assertEqual(dish.image_url, "https://example.com/dish.png")
        stored = self.container.catalog.get_dish(dish.dish_id)
        self.assertEqual(stored.image_url, "https://example.com/dish.png")

        inline = "data:image/png;base64,iVBORw0KGgo="
        updated = self.container.catalog.save_dish(
            self.merchant,
            "s1",
            "c1",
            "换成内联图片",
            Money.from_yuan("18.00"),
            "",
            ShelfStatus.ON_SHELF,
            dish.dish_id,
            inline,
        )
        self.assertEqual(updated.image_url, inline)
        self.assertEqual(
            self.container.catalog.get_dish(dish.dish_id).image_url, inline
        )

        with self.assertRaises(ValidationError):
            self.container.catalog.save_dish(
                self.merchant,
                "s1",
                "c1",
                "非法图片",
                Money.from_yuan("1"),
                "",
                ShelfStatus.ON_SHELF,
                None,
                "javascript:alert(1)",
            )
        with self.assertRaises(ValidationError):
            self.container.catalog.save_dish(
                self.merchant,
                "s1",
                "c1",
                "太大图片",
                Money.from_yuan("1"),
                "",
                ShelfStatus.ON_SHELF,
                None,
                "data:image/png;base64," + "A" * 800_000,
            )

    def test_dish_name_length(self) -> None:
        longest = self.container.catalog.save_dish(
            self.merchant,
            "s1",
            "c1",
            "菜" * 30,
            Money.from_yuan("1"),
            "",
            ShelfStatus.ON_SHELF,
        )
        self.assertEqual(len(longest.name), 30)
        with self.assertRaises(ValidationError):
            self.container.catalog.save_dish(
                self.merchant,
                "s1",
                "c1",
                "菜" * 31,
                Money.from_yuan("1"),
                "",
                ShelfStatus.ON_SHELF,
            )
        with self.assertRaises(ValidationError):
            self.container.catalog.save_dish(
                self.merchant,
                "s1",
                "c1",
                "菜" * 31,
                Money.from_yuan("1"),
                "",
                ShelfStatus.ON_SHELF,
                "d1",
            )


if __name__ == "__main__":
    unittest.main()
