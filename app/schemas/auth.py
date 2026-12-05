from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


class TenantRegistration(BaseModel):
    tenant_name: str = Field(min_length=2, max_length=255)
    name: str = Field(min_length=1, max_length=150)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

    @field_validator("tenant_name", "name")
    @classmethod
    def strip_names(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value


class TenantLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class SuperAdminLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AuthUser(BaseModel):
    id: UUID
    name: str
    email: EmailStr


class TenantAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthUser
    tenant_id: UUID
    role: str


class SuperAdminAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthUser
    admin_role: str
