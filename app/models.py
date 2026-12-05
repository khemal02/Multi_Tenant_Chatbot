"""SQLAlchemy mappings for the existing public schema in Neon."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ENUM, INET, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


tenant_status = ENUM("active", "inactive", "suspended", name="tenant_status", create_type=False)
membership_status = ENUM("active", "invited", "suspended", name="membership_status", create_type=False)
conversation_channel = ENUM("web", "whatsapp", name="conversation_channel", create_type=False)
message_role = ENUM("system", "user", "assistant", "tool", name="message_role", create_type=False)
message_status = ENUM("received", "queued", "sent", "delivered", "read", "failed", name="message_status", create_type=False)
document_status = ENUM("uploaded", "processing", "completed", "failed", name="document_status", create_type=False)
whatsapp_connection_status = ENUM("pending", "connected", "disconnected", "failed", name="whatsapp_connection_status", create_type=False)
message_direction = ENUM("inbound", "outbound", name="message_direction", create_type=False)


class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = (UniqueConstraint("slug", name="tenants_slug_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str | None] = mapped_column(tenant_status)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="users_email_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text)
    is_email_verified: Mapped[bool | None] = mapped_column(Boolean)
    is_active: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("role_name", name="roles_role_name_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    role_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("permission_name", name="permissions_permission_name_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    permission_name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[UUID] = mapped_column(ForeignKey("roles.id"), primary_key=True)
    permission_id: Mapped[UUID] = mapped_column(ForeignKey("permissions.id"), primary_key=True)


class PlatformAdmin(Base):
    __tablename__ = "platform_admins"
    __table_args__ = (UniqueConstraint("user_id", name="platform_admins_user_id_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    admin_role: Mapped[str] = mapped_column(String(50), nullable=False)
    is_active: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class TenantMembership(Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="tenant_memberships_tenant_id_user_id_key"),
        UniqueConstraint("tenant_id", "id", name="tenant_memberships_tenant_id_id_key"),
        UniqueConstraint("tenant_id", "user_id", "id", name="tenant_memberships_tenant_id_user_id_id_key"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    role_id: Mapped[UUID] = mapped_column(ForeignKey("roles.id"), nullable=False)
    status: Mapped[str | None] = mapped_column(membership_status)
    joined_at: Mapped[datetime | None] = mapped_column(DateTime)


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="conversations_tenant_id_id_key"),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "external_contact_id"],
            ["whatsapp_contacts.tenant_id", "whatsapp_contacts.id"],
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(Uuid)
    channel: Mapped[str] = mapped_column(conversation_channel, nullable=False)
    title: Mapped[str | None] = mapped_column(String(255))
    external_contact_id: Mapped[UUID | None] = mapped_column(Uuid)
    is_active: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (ForeignKeyConstraint(["tenant_id", "conversation_id"], ["conversations.tenant_id", "conversations.id"]),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    conversation_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    role: Mapped[str] = mapped_column(message_role, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    token_usage: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str | None] = mapped_column(message_status)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class AIProvider(Base):
    __tablename__ = "ai_providers"
    __table_args__ = (UniqueConstraint("provider_name", name="ai_providers_provider_name_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    provider_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class AIProviderConfig(Base):
    __tablename__ = "ai_provider_configs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    provider_id: Mapped[UUID] = mapped_column(ForeignKey("ai_providers.id"), nullable=False)
    config_name: Mapped[str] = mapped_column(String(150), nullable=False)
    api_key_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class AIModel(Base):
    __tablename__ = "ai_models"
    __table_args__ = (UniqueConstraint("provider_id", "model_name", name="ai_models_provider_id_model_name_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    provider_id: Mapped[UUID] = mapped_column(ForeignKey("ai_providers.id"), nullable=False)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    model_type: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class TenantAISetting(Base):
    __tablename__ = "tenant_ai_settings"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    provider_config_id: Mapped[UUID] = mapped_column(ForeignKey("ai_provider_configs.id"), nullable=False)
    model_id: Mapped[UUID] = mapped_column(ForeignKey("ai_models.id"), nullable=False)
    is_enabled: Mapped[bool | None] = mapped_column(Boolean)
    temperature: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    max_tokens: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="documents_tenant_id_id_key"),
        ForeignKeyConstraint(["tenant_id", "uploaded_by"], ["tenant_memberships.tenant_id", "tenant_memberships.user_id"]),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str | None] = mapped_column(String(100))
    file_url: Mapped[str | None] = mapped_column(Text)
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str | None] = mapped_column(document_status)
    uploaded_by: Mapped[UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="document_chunks_document_id_chunk_index_key"),
        ForeignKeyConstraint(["tenant_id", "document_id"], ["documents.tenant_id", "documents.id"]),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class WhatsAppConnection(Base):
    __tablename__ = "whatsapp_connections"
    __table_args__ = (
        UniqueConstraint("phone_number_id", name="whatsapp_connections_phone_number_id_key"),
        UniqueConstraint("tenant_id", "id", name="whatsapp_connections_tenant_id_id_key"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    waba_id: Mapped[str] = mapped_column(String(150), nullable=False)
    phone_number_id: Mapped[str] = mapped_column(String(150), nullable=False)
    display_phone_number: Mapped[str | None] = mapped_column(String(30))
    business_name: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str | None] = mapped_column(whatsapp_connection_status)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class WhatsAppContact(Base):
    __tablename__ = "whatsapp_contacts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="whatsapp_contacts_tenant_id_id_key"),
        UniqueConstraint("tenant_id", "phone_number", name="whatsapp_contacts_tenant_id_phone_number_key"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(30), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(150))
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class WhatsAppMessage(Base):
    __tablename__ = "whatsapp_messages"
    __table_args__ = (
        UniqueConstraint("message_id", name="whatsapp_messages_message_id_key"),
        ForeignKeyConstraint(["tenant_id", "connection_id"], ["whatsapp_connections.tenant_id", "whatsapp_connections.id"]),
        ForeignKeyConstraint(["tenant_id", "contact_id"], ["whatsapp_contacts.tenant_id", "whatsapp_contacts.id"]),
        ForeignKeyConstraint(["tenant_id", "conversation_id"], ["conversations.tenant_id", "conversations.id"]),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    connection_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    contact_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    conversation_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    message_id: Mapped[str | None] = mapped_column(String(255))
    direction: Mapped[str] = mapped_column(message_direction, nullable=False)
    message_type: Mapped[str | None] = mapped_column(String(50))
    content: Mapped[str | None] = mapped_column(Text)
    media_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(message_status)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class PlatformConfig(Base):
    __tablename__ = "platform_configs"
    __table_args__ = (UniqueConstraint("config_key", name="platform_configs_config_key_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    config_key: Mapped[str] = mapped_column(String(150), nullable=False)
    config_value: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class UsageLog(Base):
    __tablename__ = "usage_logs"
    __table_args__ = (ForeignKeyConstraint(["tenant_id", "conversation_id"], ["conversations.tenant_id", "conversations.id"]),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    conversation_id: Mapped[UUID | None] = mapped_column(Uuid)
    provider_id: Mapped[UUID | None] = mapped_column(ForeignKey("ai_providers.id"))
    model_name: Mapped[str | None] = mapped_column(String(150))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    channel: Mapped[str | None] = mapped_column(conversation_channel)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID | None] = mapped_column(ForeignKey("tenants.id"))
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(150), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(100))
    entity_id: Mapped[UUID | None] = mapped_column(Uuid)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class WhatsAppCredential(Base):
    __tablename__ = "whatsapp_credentials"
    __table_args__ = (UniqueConstraint("connection_id", name="whatsapp_credentials_connection_id_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    connection_id: Mapped[UUID] = mapped_column(ForeignKey("whatsapp_connections.id"), nullable=False)
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class WhatsAppTemplate(Base):
    __tablename__ = "whatsapp_templates"
    __table_args__ = (UniqueConstraint("tenant_id", "template_name", "language_code", name="whatsapp_templates_tenant_id_template_name_language_code_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    template_name: Mapped[str] = mapped_column(String(255), nullable=False)
    language_code: Mapped[str | None] = mapped_column(String(20))
    category: Mapped[str | None] = mapped_column(String(50))
    meta_template_id: Mapped[str | None] = mapped_column(String(150))
    status: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class WhatsAppWebhookEvent(Base):
    __tablename__ = "whatsapp_webhook_events"
    __table_args__ = (UniqueConstraint("event_id", name="whatsapp_webhook_events_event_id_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    connection_id: Mapped[UUID | None] = mapped_column(ForeignKey("whatsapp_connections.id"))
    event_id: Mapped[str | None] = mapped_column(String(255))
    event_type: Mapped[str | None] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    processed: Mapped[bool | None] = mapped_column(Boolean)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class InstagramConnection(Base):
    __tablename__ = "instagram_connections"
    __table_args__ = (
        UniqueConstraint("instagram_user_id", name="instagram_connections_instagram_user_id_key"),
        UniqueConstraint("tenant_id", "id", name="instagram_connections_tenant_id_id_key"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    instagram_user_id: Mapped[str] = mapped_column(String(150), nullable=False)
    page_id: Mapped[str | None] = mapped_column(String(150))
    username: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class InstagramCredential(Base):
    __tablename__ = "instagram_credentials"
    __table_args__ = (UniqueConstraint("connection_id", name="instagram_credentials_connection_id_key"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    connection_id: Mapped[UUID] = mapped_column(ForeignKey("instagram_connections.id"), nullable=False)
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class InstagramContact(Base):
    __tablename__ = "instagram_contacts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="instagram_contacts_tenant_id_id_key"),
        UniqueConstraint("connection_id", "instagram_scoped_id", name="instagram_contacts_connection_id_user_key"),
        ForeignKeyConstraint(["tenant_id", "connection_id"], ["instagram_connections.tenant_id", "instagram_connections.id"]),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    connection_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    instagram_scoped_id: Mapped[str] = mapped_column(String(150), nullable=False)
    username: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class InstagramMessage(Base):
    __tablename__ = "instagram_messages"
    __table_args__ = (
        UniqueConstraint("message_id", name="instagram_messages_message_id_key"),
        ForeignKeyConstraint(["tenant_id", "connection_id"], ["instagram_connections.tenant_id", "instagram_connections.id"]),
        ForeignKeyConstraint(["tenant_id", "contact_id"], ["instagram_contacts.tenant_id", "instagram_contacts.id"]),
        ForeignKeyConstraint(["tenant_id", "conversation_id"], ["conversations.tenant_id", "conversations.id"]),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    connection_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    contact_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    conversation_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    message_id: Mapped[str | None] = mapped_column(String(255))
    direction: Mapped[str] = mapped_column(message_direction, nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(message_status)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class InstagramWebhookEvent(Base):
    __tablename__ = "instagram_webhook_events"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    connection_id: Mapped[UUID | None] = mapped_column(ForeignKey("instagram_connections.id"))
    event_type: Mapped[str | None] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    processed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime | None] = mapped_column(DateTime)
