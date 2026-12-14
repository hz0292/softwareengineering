"""关键词搜索的公共辅助函数。

各仓储的关键词查询都使用 ``LIKE '%关键词%'``。如果直接把用户输入拼进模式，
超长且包含大量 ``%``/``_`` 的关键词会让 SQLite 的状态机爆栈，抛出
``LIKE or GLOB pattern too complex``；这里统一截断长度，保证模式规模可控。
"""

from __future__ import annotations

# 关键词最大长度（字符）。正常店名/菜名/日志内容远小于该值。
MAX_SEARCH_KEYWORD_LENGTH = 50


def like_pattern(keyword: object) -> str:
    """返回用于 ``LIKE ?`` 的安全模式，超长关键词截断到上限。"""
    text = str(keyword)[:MAX_SEARCH_KEYWORD_LENGTH]
    return f"%{text}%"
