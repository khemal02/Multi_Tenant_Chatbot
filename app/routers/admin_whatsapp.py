from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import encrypt_api_key
from app.core.dependencies import require_super_admin
from app.database import get_db
from app.models import InstagramConnection, InstagramCredential, PlatformAdmin, Tenant, WhatsAppConnection, WhatsAppCredential
from app.schemas.whatsapp import (
    WhatsAppConnectionCreate,
    WhatsAppConnectionSummary,
    WhatsAppTenantOption,
    InstagramConnectionCreate,
    InstagramConnectionSummary,
)


router = APIRouter(prefix="/api/admin/whatsapp", tags=["super-admin WhatsApp"])


@router.get("/tenants", response_model=list[WhatsAppTenantOption])
async def list_tenants(
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> list[WhatsAppTenantOption]:
    tenants = (await db.scalars(select(Tenant).order_by(Tenant.name))).all()
    return [WhatsAppTenantOption(id=t.id, name=t.name, slug=t.slug) for t in tenants]


@router.get("/connections", response_model=list[WhatsAppConnectionSummary])
async def list_connections(
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> list[WhatsAppConnectionSummary]:
    rows = (
        await db.execute(
            select(WhatsAppConnection, Tenant.name)
            .join(Tenant, Tenant.id == WhatsAppConnection.tenant_id)
            .order_by(Tenant.name, WhatsAppConnection.created_at.desc())
        )
    ).all()
    return [
        WhatsAppConnectionSummary(
            id=connection.id,
            tenant_id=connection.tenant_id,
            tenant_name=tenant_name,
            waba_id=connection.waba_id,
            phone_number_id=connection.phone_number_id,
            display_phone_number=connection.display_phone_number,
            business_name=connection.business_name,
            status=connection.status,
        )
        for connection, tenant_name in rows
    ]


@router.post("/connections", response_model=WhatsAppConnectionSummary, status_code=201)
async def create_connection(
    data: WhatsAppConnectionCreate,
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> WhatsAppConnectionSummary:
    tenant = await db.get(Tenant, data.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant was not found.")

    connection = WhatsAppConnection(
        id=uuid4(),
        tenant_id=tenant.id,
        waba_id=data.waba_id.strip(),
        phone_number_id=data.phone_number_id.strip(),
        display_phone_number=data.display_phone_number,
        business_name=data.business_name,
        status="connected",
        connected_at=datetime.utcnow(),
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    credential = WhatsAppCredential(
        id=uuid4(),
        connection_id=connection.id,
        access_token_encrypted=encrypt_api_key(data.access_token.strip()),
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add_all([connection, credential])
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="That WhatsApp phone number is already connected.") from exc

    return WhatsAppConnectionSummary(
        id=connection.id,
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        waba_id=connection.waba_id,
        phone_number_id=connection.phone_number_id,
        display_phone_number=connection.display_phone_number,
        business_name=connection.business_name,
        status=connection.status,
    )


@router.get("/instagram/connections", response_model=list[InstagramConnectionSummary])
async def list_instagram_connections(
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> list[InstagramConnectionSummary]:
    rows = (
        await db.execute(
            select(InstagramConnection, Tenant.name)
            .join(Tenant, Tenant.id == InstagramConnection.tenant_id)
            .order_by(Tenant.name, InstagramConnection.created_at.desc())
        )
    ).all()
    return [
        InstagramConnectionSummary(
            id=connection.id,
            tenant_id=connection.tenant_id,
            tenant_name=tenant_name,
            instagram_user_id=connection.instagram_user_id,
            page_id=connection.page_id,
            username=connection.username,
            status=connection.status,
        )
        for connection, tenant_name in rows
    ]


@router.post("/instagram/connections", response_model=InstagramConnectionSummary, status_code=201)
async def create_instagram_connection(
    data: InstagramConnectionCreate,
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> InstagramConnectionSummary:
    tenant = await db.get(Tenant, data.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant was not found.")
    connection = InstagramConnection(
        id=uuid4(),
        tenant_id=tenant.id,
        instagram_user_id=data.instagram_user_id.strip(),
        page_id=data.page_id.strip() if data.page_id else None,
        username=data.username.strip().lstrip("@") if data.username else None,
        status="connected",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    credential = InstagramCredential(
        id=uuid4(),
        connection_id=connection.id,
        access_token_encrypted=encrypt_api_key(data.access_token.strip()),
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add_all([connection, credential])
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="That Instagram professional account is already connected.") from exc
    return InstagramConnectionSummary(
        id=connection.id,
        tenant_id=tenant.id,
        tenant_name=tenant.name,
        instagram_user_id=connection.instagram_user_id,
        page_id=connection.page_id,
        username=connection.username,
        status=connection.status,
    )
