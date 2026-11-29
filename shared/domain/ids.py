"""业务标识生成器。

订单号采用「SO + 年月日时分秒 + 3 位随机数」，既便于阅读又降低碰撞概率；
其他实体使用带前缀的短 UUID。
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime


def new_id(prefix: str) -> str:
    """生成带前缀的短标识。"""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def new_order_no(moment: datetime | None = None) -> str:
    """生成订单号，例如 ``SO20261127123045123456``（含微秒，避免同秒撞号）。"""
    moment = moment or datetime.now()
    return f"SO{moment:%Y%m%d%H%M%S}{moment.microsecond:06d}"


def new_payment_id() -> str:
    return new_id("PAY")


def new_refund_id() -> str:
    return new_id("REF")


def new_task_id() -> str:
    return new_id("TSK")


def new_cart_id() -> str:
    return new_id("CART")


def new_address_id() -> str:
    return new_id("ADDR")


def new_store_id() -> str:
    return new_id("STORE")


def new_category_id() -> str:
    return new_id("CAT")


def new_dish_id() -> str:
    return new_id("DISH")


def new_range_id() -> str:
    return new_id("RANGE")


def new_user_id() -> str:
    return new_id("USR")


def new_account_request_id() -> str:
    return new_id("REQ")


def new_change_request_id() -> str:
    return new_id("CHG")


def transaction_no() -> str:
    """模拟支付渠道流水号。"""
    return f"TXN{datetime.now():%Y%m%d%H%M%S}{secrets.randbelow(100000):05d}"
