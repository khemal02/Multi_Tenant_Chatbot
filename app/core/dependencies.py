from uuid import UUID
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.database import get_db
from app.models import PlatformAdmin, Tenant, TenantMembership, User


async def require_super_admin(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> PlatformAdmin:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Super-admin authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization[7:].strip()
    try:
        claims = decode_access_token(token)
        if claims.get("scope") != "super_admin":
            raise ValueError("Wrong token scope")
        user_id = UUID(claims["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired super-admin token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    result = await db.execute(
        select(PlatformAdmin)
        .join(User, User.id == PlatformAdmin.user_id)
        .where(
            PlatformAdmin.user_id == user_id,
            PlatformAdmin.is_active.is_(True),
            User.is_active.is_(True),
        )
    )
    admin = result.scalar_one_or_none()
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active super-admin access required.",
        )
    return admin


@dataclass(frozen=True)
class TenantIdentity:
    user_id: UUID
    tenant_id: UUID
    membership_id: UUID


async def require_tenant_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> TenantIdentity:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Tenant authentication required.", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = decode_access_token(authorization[7:].strip())
        if claims.get("scope") != "tenant":
            raise ValueError("Wrong token scope")
        identity = TenantIdentity(
            user_id=UUID(claims["sub"]),
            tenant_id=UUID(claims["tenant_id"]),
            membership_id=UUID(claims["membership_id"]),
        )
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired tenant token.", headers={"WWW-Authenticate": "Bearer"}) from exc

    membership = await db.scalar(
        select(TenantMembership)
        .join(User, User.id == TenantMembership.user_id)
        .join(Tenant, Tenant.id == TenantMembership.tenant_id)
        .where(
            TenantMembership.id == identity.membership_id,
            TenantMembership.tenant_id == identity.tenant_id,
            TenantMembership.user_id == identity.user_id,
            TenantMembership.status == "active",
            Tenant.status == "active",
            User.is_active.is_(True),
        )
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="Active tenant membership required.")
    return identity
