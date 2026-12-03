import uuid

from pydantic import BaseModel

from app.models.enums import RoleName


class UserRoleUpdateRequest(BaseModel):
    role_name: RoleName


class UserStatusUpdateRequest(BaseModel):
    is_active: bool


class UserFactoryUpdateRequest(BaseModel):
    factory_id: uuid.UUID | None = None
