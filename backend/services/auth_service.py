"""登录与权限校验。"""

from __future__ import annotations

from backend.data.user_repo import UserRepository
from shared.domain.enums import UserRole
from shared.domain.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
    ValidationError,
)
from shared.domain.models import User
from shared.domain.security import hash_password, verify_password


class AuthService:
    """账号登录与角色校验。"""

    def __init__(self, users: UserRepository) -> None:
        self.users = users

    def login(self, account: str, password: str, role: UserRole) -> User:
        """校验账号、密码与所选角色，返回登录用户。"""
        account = account.strip()
        if not account or not password:
            raise ValidationError("请输入账号和密码")
        user = self.users.get_by_account(account)
        if user is None or not verify_password(password, user.password_hash):
            raise ValidationError("账号或密码错误")
        if not user.is_active:
            raise AuthenticationError("该账号已注销，无法登录")
        if user.role is not role:
            raise PermissionDeniedError(f"该账号的角色是「{user.role.value}」，与所选角色不符")
        return user

    def change_password(self, user: User, old_password: str, new_password: str) -> None:
        """修改密码。"""
        if not verify_password(old_password, user.password_hash):
            raise ValidationError("原密码错误")
        if len(new_password) < 6:
            raise ValidationError("新密码至少 6 位")
        self.users.update_password(user.user_id, hash_password(new_password))

    @staticmethod
    def require_role(user: User | None, *roles: UserRole) -> User:
        """要求当前用户属于指定角色。"""
        if user is None:
            raise PermissionDeniedError("请先登录")
        if user.role not in roles:
            raise PermissionDeniedError(f"当前角色「{user.role.value}」无权执行该操作")
        return user
