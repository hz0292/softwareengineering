"""收货地址与个人资料服务。"""

from __future__ import annotations

from backend.data.user_repo import AddressRepository, UserRepository
from shared.domain.exceptions import NotFoundError, ValidationError
from shared.domain.ids import new_address_id
from shared.domain.models import Address, User


class AccountService:
    """顾客地址管理。"""

    def __init__(self, addresses: AddressRepository, users: UserRepository) -> None:
        self.addresses = addresses
        self.users = users

    def list_addresses(self, customer_id: str) -> list[Address]:
        return self.addresses.list_by_customer(customer_id)

    def get(self, address_id: str, customer_id: str) -> Address:
        address = self.addresses.get(address_id)
        if address is None or address.customer_id != customer_id:
            raise NotFoundError("收货地址不存在")
        return address

    def default_address(self, customer_id: str) -> Address | None:
        addresses = self.addresses.list_by_customer(customer_id)
        return addresses[0] if addresses else None

    def add_address(
        self,
        customer_id: str,
        contact: str,
        phone: str,
        detail: str,
        region_code: str,
        longitude: float = 0.0,
        latitude: float = 0.0,
        is_default: bool = False,
    ) -> Address:
        address = Address(
            address_id=new_address_id(),
            customer_id=customer_id,
            contact=contact.strip(),
            phone=phone.strip(),
            detail=detail.strip(),
            region_code=region_code.strip(),
            longitude=longitude,
            latitude=latitude,
            is_default=is_default,
        )
        self._validate(address)
        self.addresses.add(address)
        return address

    def update_address(
        self,
        customer_id: str,
        address_id: str,
        contact: str,
        phone: str,
        detail: str,
        region_code: str,
        longitude: float,
        latitude: float,
        is_default: bool,
    ) -> Address:
        address = self.get(address_id, customer_id)
        address.contact = contact.strip()
        address.phone = phone.strip()
        address.detail = detail.strip()
        address.region_code = region_code.strip()
        address.longitude = longitude
        address.latitude = latitude
        address.is_default = is_default
        self._validate(address)
        self.addresses.update(address)
        return address

    def delete_address(self, customer_id: str, address_id: str) -> None:
        self.get(address_id, customer_id)
        self.addresses.delete(address_id, customer_id)

    def set_default(self, customer_id: str, address_id: str) -> None:
        self.get(address_id, customer_id)
        self.addresses.set_default(address_id, customer_id)

    def get_user(self, user_id: str) -> User:
        user = self.users.get(user_id)
        if user is None:
            raise NotFoundError("用户不存在")
        return user

    @staticmethod
    def _validate(address: Address) -> None:
        if not address.contact:
            raise ValidationError("请填写联系人")
        if not address.phone.isdigit() or len(address.phone) < 6:
            raise ValidationError("请填写有效的联系电话")
        if not address.detail:
            raise ValidationError("请填写地址明细")
        if not address.region_code:
            raise ValidationError("请填写区域编码，例如「朝阳区」")
        if not (-90 <= address.latitude <= 90 and -180 <= address.longitude <= 180):
            raise ValidationError("经纬度不合法")
