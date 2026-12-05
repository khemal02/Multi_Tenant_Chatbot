from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, verify_password
from app.models import PlatformAdmin, User
from app.schemas.auth import AuthUser, SuperAdminAuthResponse, SuperAdminLogin


async def login_super_admin(data: SuperAdminLogin, db: AsyncSession) -> SuperAdminAuthResponse:
    query = (
        select(User, PlatformAdmin)
        .join(PlatformAdmin, PlatformAdmin.user_id == User.id)
        .where(User.email == str(data.email).strip().lower())
    )
    result = (await db.execute(query)).first()
    if result is None:
        raise _invalid_credentials()

    user, admin = result
    if (
        not verify_password(data.password, user.password_hash)
        or user.is_active is not True
        or admin.is_active is not True
    ):
        raise _invalid_credentials()

    token, expires_in = create_access_token({
        "sub": str(user.id), "scope": "super_admin", "admin_role": admin.admin_role,
    })
    return SuperAdminAuthResponse(
        access_token=token, expires_in=expires_in,
        user=AuthUser(id=user.id, name=user.name, email=user.email), admin_role=admin.admin_role,
    )


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password.",
        headers={"WWW-Authenticate": "Bearer"},
    )
