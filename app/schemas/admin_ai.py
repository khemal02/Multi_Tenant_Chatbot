from uuid import UUID

from pydantic import BaseModel, Field


class SaveProviderKey(BaseModel):
    api_key: str = Field(min_length=8, max_length=4096)
    config_name: str = Field(default="default", min_length=1, max_length=150)


class ProviderKeyStatus(BaseModel):
    provider_name: str
    active: bool
    configured: bool
    config_name: str | None = None


class SaveAIModel(BaseModel):
    model_name: str = Field(min_length=1, max_length=150)
    model_type: str = Field(default="chat", max_length=50)


class AIModelStatus(BaseModel):
    id: UUID
    model_name: str
    model_type: str | None
    active: bool
