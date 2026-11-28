"""领域异常定义。

服务层只抛出这些异常，界面层统一捕获并展示为可读提示。
"""


class DomainError(Exception):
    """所有业务异常的基类。"""


class ValidationError(DomainError):
    """输入或业务规则校验失败。"""


class NotFoundError(DomainError):
    """请求的实体不存在。"""


class PermissionDeniedError(DomainError):
    """当前用户无权执行该操作。"""


class InvalidTransitionError(DomainError):
    """订单状态机不允许的迁移。"""

    def __init__(self, current: str, target: str, action: str) -> None:
        super().__init__(f"订单状态不能从「{current}」通过「{action}」变更为「{target}」")
        self.current = current
        self.target = target
        self.action = action


class InsufficientStockError(DomainError):
    """库存不足。"""


class StoreUnavailableError(DomainError):
    """店铺当前不可接单。"""


class OutOfDeliveryRangeError(DomainError):
    """收货地址不在配送范围内。"""


class ConcurrentUpdateError(DomainError):
    """并发条件下更新失败，例如抢单被他人抢先。"""


class PaymentError(DomainError):
    """支付或退款失败。"""


class AuthenticationError(DomainError):
    """未登录或登录状态失效。"""


class BackendUnavailableError(DomainError):
    """无法连接后端服务。"""
