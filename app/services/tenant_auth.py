import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password, verify_password
from app.models import Role, Tenant, TenantMembership, User
from app.schemas.auth import AuthUser, TenantAuthResponse, TenantLogin, TenantRegistration


def _make_slug(name: str, tenant_id: UUID) -> str:
    """Internal, unique slug for the tenants.slug column (not exposed via the API)."""
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:140].strip("-")
    return f"{base or 'tenant'}-{tenant_id.hex[:8]}"


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _conflict_from_integrity_error(exc: IntegrityError) -> HTTPException | None:
    """Translate known Postgres unique constraints into actionable 409s.

    Returns None for anything else (e.g. FK violations) so the real error surfaces.
    """
    candidates = [exc.orig]
    candidates.extend(
        value
        for value in (getattr(exc.orig, "__cause__", None), getattr(exc.orig, "__context__", None))
        if value is not None
    )
    constraint = None
    for error in candidates:
        constraint = getattr(error, "constraint_name", None)
        if constraint is None:
            constraint = getattr(getattr(error, "diag", None), "constraint_name", None)
        if constraint:
            break

    if constraint == "users_email_key":
        detail = "An account with this email already exists."
    else:
        return None
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _auth_response(
    user: User,
    tenant: Tenant,
    membership: TenantMembership,
    role: Role,
) -> TenantAuthResponse:
    token, expires_in = create_access_token(
        {
            "sub": str(user.id),
            "scope": "tenant",
            "tenant_id": str(tenant.id),
            "membership_id": str(membership.id),
            "role": role.role_name,
        }
    )
    return TenantAuthResponse(
        access_token=token,
        expires_in=expires_in,
        user=AuthUser(id=user.id, name=user.name, email=user.email),
        tenant_id=tenant.id,
        role=role.role_name,
    )


async def register_tenant(
    data: TenantRegistration,
    db: AsyncSession,
) -> TenantAuthResponse:
    email = str(data.email).strip().lower()
    if await db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role = await db.scalar(select(Role).where(Role.role_name == "tenant_admin"))
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Tenant administrator role is not configured.",
        )

    tenant_id = uuid4()
    user_id = uuid4()
    user = User(
        id=user_id,
        name=data.name,
        email=email,
        password_hash=hash_password(data.password),
        is_email_verified=False,
        is_active=True,
    )
    tenant = Tenant(
        id=tenant_id,
        name=data.tenant_name,
        slug=_make_slug(data.tenant_name, tenant_id),
        email=email,
        status="active",
    )
    membership = TenantMembership(
        id=uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        role_id=role.id,
        status="active",
        joined_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )

    # Build the token before committing so missing JWT configuration cannot
    # leave an account created without returning its login token.
    response = _auth_response(user, tenant, membership, role)
    try:
        # The models have no relationship() mappings, so SQLAlchemy cannot infer
        # insert order. Flush parents first or the membership FK insert fails.
        db.add_all([user, tenant])
        await db.flush()
        db.add(membership)
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        conflict = _conflict_from_integrity_error(exc)
        if conflict is None:
            raise
        raise conflict from exc

    return response


async def login_tenant(
    data: TenantLogin,
    db: AsyncSession,
) -> TenantAuthResponse:
    query = (
        select(User, Tenant, TenantMembership, Role)
        .join(TenantMembership, TenantMembership.user_id == User.id)
        .join(Tenant, Tenant.id == TenantMembership.tenant_id)
        .join(Role, Role.id == TenantMembership.role_id)
        .where(
            User.email == str(data.email).strip().lower(),
            Tenant.status == "active",
            TenantMembership.status == "active",
        )
    )
    rows = (await db.execute(query)).all()
    if not rows:
        raise _invalid_credentials()

    user = rows[0][0]
    if not (verify_password(data.password, user.password_hash) and user.is_active is True):
        raise _invalid_credentials()

    # Only reported after the password is verified, so it leaks nothing.
    if len(rows) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account belongs to multiple tenants; tenant selection is not supported yet.",
        )

    _, tenant, membership, role = rows[0]
    return _auth_response(user, tenant, membership, role)
