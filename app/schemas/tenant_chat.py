from uuid import UUID

from pydantic import BaseModel, Field


class ChatSend(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    system_prompt: str | None = Field(default=None, max_length=4000)
    conversation_id: UUID | None = None


class ChatReply(BaseModel):
    conversation_id: UUID
    reply: str


