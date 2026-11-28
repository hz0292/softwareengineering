"""前后端共用的 JSON 编解码协议。

后端把领域对象编码为带类型标记的 JSON，前端再还原成相同的
dataclass；这样界面层既能继续使用强类型对象，又不需要直接访问数据库。
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from shared.domain import enums, models
from shared.domain import money as money_module

TYPE_REGISTRY: dict[str, type[Any]] = {}
for _module in (models, money_module):
    for _name, _value in vars(_module).items():
        if (
            isinstance(_value, type)
            and is_dataclass(_value)
            and _value.__module__ == _module.__name__
        ):
            TYPE_REGISTRY[_name] = _value

ENUM_REGISTRY: dict[str, type[Enum]] = {
    _name: _value
    for _name, _value in vars(enums).items()
    if isinstance(_value, type) and issubclass(_value, Enum)
}


def encode(value: Any) -> Any:
    """把领域对象编码为 JSON 可序列化结构。"""
    if value is None:
        return None
    if isinstance(value, Enum):
        return {"__enum__": type(value).__name__, "value": value.value}
    if isinstance(value, datetime):
        return {"__datetime__": value.isoformat()}
    if isinstance(value, (str, int, float, bool)):
        return value
    if is_dataclass(value):
        data: dict[str, Any] = {"__type__": type(value).__name__}
        for field_info in fields(value):
            if field_info.name == "password_hash":
                continue
            data[field_info.name] = encode(getattr(value, field_info.name))
        return data
    if isinstance(value, dict):
        return {"__map__": [[encode(key), encode(item)] for key, item in value.items()]}
    if isinstance(value, (list, tuple, set)):
        return [encode(item) for item in value]
    raise TypeError(f"无法序列化的类型：{type(value).__name__}")


def decode(value: Any) -> Any:
    """把 ``encode`` 生成的 JSON 结构还原为领域对象。"""
    if isinstance(value, list):
        return [decode(item) for item in value]
    if not isinstance(value, dict):
        return value
    if "__type__" in value:
        type_name = value["__type__"]
        target = TYPE_REGISTRY.get(type_name)
        if target is None:
            raise ValueError(f"未知对象类型：{type_name}")
        payload = {key: decode(item) for key, item in value.items() if key != "__type__"}
        return target(**payload)
    if "__enum__" in value:
        enum_name = value["__enum__"]
        target_enum = ENUM_REGISTRY.get(enum_name)
        if target_enum is None:
            raise ValueError(f"未知枚举类型：{enum_name}")
        return target_enum(value["value"])
    if "__datetime__" in value:
        return datetime.fromisoformat(value["__datetime__"])
    if "__map__" in value:
        return {decode(key): decode(item) for key, item in value["__map__"]}
    return {key: decode(item) for key, item in value.items()}


def encode_argument(value: Any) -> Any:
    """编码 RPC 参数；当前登录用户只发送占位符，由后端替换。"""
    if value is None:
        return None
    if isinstance(value, models.User):
        return {"__user__": True}
    if isinstance(value, Enum):
        return {"__enum__": type(value).__name__, "value": value.value}
    if isinstance(value, datetime):
        return {"__datetime__": value.isoformat()}
    if isinstance(value, (str, int, float, bool)):
        return value
    if is_dataclass(value):
        return encode(value)
    if isinstance(value, dict):
        return {"__map__": [[encode_argument(key), encode_argument(item)] for key, item in value.items()]}
    if isinstance(value, (list, tuple, set)):
        return [encode_argument(item) for item in value]
    raise TypeError(f"无法发送的参数类型：{type(value).__name__}")
