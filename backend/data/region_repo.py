"""区域参考数据。

区域字段是自由文本，没有独立的字典表；这里把店铺、配送范围、收货地址和
历史订单中出现过的区域汇总起来，供筛选下拉框使用。这样商家把店铺改到
新区域（例如「姑苏区」）后，即使暂时没有开放任务，该区域也能被选到。
"""

from __future__ import annotations

from backend.data.database import Database


class RegionRepository:
    """汇总系统中出现过的全部区域。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def list_all(self) -> list[str]:
        rows = self.db.query_all(
            """
            SELECT region_code FROM stores WHERE TRIM(region_code) <> ''
            UNION
            SELECT region_code FROM delivery_ranges WHERE TRIM(region_code) <> ''
            UNION
            SELECT region_code FROM addresses WHERE TRIM(region_code) <> ''
            UNION
            SELECT region_code FROM orders WHERE TRIM(region_code) <> ''
            ORDER BY region_code
            """
        )
        return [str(row[0]).strip() for row in rows if str(row[0]).strip()]
