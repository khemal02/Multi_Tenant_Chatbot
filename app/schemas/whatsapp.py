from uuid import UUID

from pydantic import BaseModel, Field


class WhatsAppConnectionCreate(BaseModel):
    tenant_id: UUID
    waba_id: str = Field(min_length=1, max_length=150)
    phone_number_id: str = Field(min_length=1, max_length=150)
    access_token: str = Field(min_length=8, max_length=4096)
    display_phone_number: str | None = Field(default=None, max_length=30)
    business_name: str | None = Field(default=None, max_length=255)


class WhatsAppTenantOption(BaseModel):
    id: UUID
    name: str
    slug: str


class WhatsAppConnectionSummary(BaseModel):
    id: UUID
    tenant_id: UUID
    tenant_name: str
    waba_id: str
    phone_number_id: str
    display_phone_number: str | None
    business_name: str | None
    status: str | None


class InstagramConnectionCreate(BaseModel):
    tenant_id: UUID
    instagram_user_id: str = Field(min_length=1, max_length=150)
    page_id: str | None = Field(default=None, max_length=150)
    username: str | None = Field(default=None, max_length=255)
    access_token: str = Field(min_length=8, max_length=4096)


class InstagramConnectionSummary(BaseModel):
    id: UUID
    tenant_id: UUID
    tenant_name: str
    instagram_user_id: str
    page_id: str | None
    username: str | None
    status: str
