"""OAuth onboarding for Instagram accounts configured with Meta Business Login."""

import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import UUID, uuid4

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import encrypt_api_key
from app.core.dependencies import TenantIdentity, require_super_admin, require_tenant_user
from app.database import get_db
from app.models import (
    InstagramConnection,
    InstagramCredential,
    PlatformAdmin,
    Role,
    Tenant,
    TenantMembership,
)


router = APIRouter(tags=["Instagram OAuth"])
_AUTHORIZE_URL = "https://www.facebook.com/dialog/oauth"
_DEFAULT_APP_ID = "1633709065196392"
_DEFAULT_CONFIG_ID = "2091058831555700"
_DEFAULT_REDIRECT_URI = "https://multitenantchatbot-production.up.railway.app/auth/instagram/callback"


def _oauth_settings() -> tuple[str, str, str, str]:
    app_id = os.getenv("INSTAGRAM_APP_ID", _DEFAULT_APP_ID).strip()
    config_id = os.getenv("INSTAGRAM_CONFIG_ID", _DEFAULT_CONFIG_ID).strip()
    app_secret = os.getenv("META_APP_SECRET", "").strip()
    redirect_uri = os.getenv("INSTAGRAM_REDIRECT_URI", _DEFAULT_REDIRECT_URI).strip()
    if not redirect_uri:
        base_url = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
        if base_url:
            redirect_uri = f"{base_url}/auth/instagram/callback"
    if not app_id or not config_id or not app_secret or not redirect_uri:
        raise HTTPException(
            status_code=503,
            detail="Instagram OAuth is not configured. Set INSTAGRAM_APP_ID, INSTAGRAM_CONFIG_ID, META_APP_SECRET, and INSTAGRAM_REDIRECT_URI.",
        )
    return app_id, config_id, app_secret, redirect_uri


def _state_secret() -> str:
    secret = os.getenv("JWT_SECRET_KEY", "")
    if len(secret) < 32:
        raise HTTPException(status_code=503, detail="Instagram OAuth state signing is not configured.")
    return secret


def _authorization_url(tenant_id: UUID) -> str:
    app_id, config_id, _, redirect_uri = _oauth_settings()
    now = datetime.now(timezone.utc)
    state = jwt.encode(
        {
            "purpose": "instagram_oauth",
            "tenant_id": str(tenant_id),
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        _state_secret(),
        algorithm="HS256",
    )
    params = urlencode(
        {
            "client_id": app_id,
            "config_id": config_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
            "display": "popup",
        }
    )
    return f"{_AUTHORIZE_URL}?{params}"


@router.get("/api/admin/instagram/oauth/start")
async def instagram_oauth_start(
    tenant_id: UUID = Query(),
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant was not found.")
    return {"authorization_url": _authorization_url(tenant.id)}


@router.get("/api/tenant/instagram/oauth/start")
async def tenant_instagram_oauth_start(
    identity: TenantIdentity = Depends(require_tenant_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    role_name = await db.scalar(
        select(Role.role_name)
        .join(TenantMembership, TenantMembership.role_id == Role.id)
        .where(
            TenantMembership.id == identity.membership_id,
            TenantMembership.tenant_id == identity.tenant_id,
            TenantMembership.user_id == identity.user_id,
        )
    )
    if role_name != "tenant_admin":
        raise HTTPException(status_code=403, detail="Tenant administrator access is required to connect Instagram.")
    return {"authorization_url": _authorization_url(identity.tenant_id)}


@router.get("/auth/instagram/callback", response_class=HTMLResponse)
async def instagram_oauth_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    if error:
        detail = error_description or error
        return HTMLResponse(
            f"<h1>Instagram connection cancelled</h1><p>{_escape(detail)}</p><p>Close this tab and return to the tenant workspace to try again.</p>",
            status_code=400,
        )
    if not code or not state:
        raise HTTPException(status_code=400, detail="Instagram did not return an authorization code.")
    try:
        claims = jwt.decode(state, _state_secret(), algorithms=["HS256"])
        if claims.get("purpose") != "instagram_oauth":
            raise ValueError("Unexpected OAuth state")
        tenant_id = UUID(claims["tenant_id"])
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail="Instagram login state is invalid or expired.") from exc

    app_id, _, app_secret, redirect_uri = _oauth_settings()
    graph_version = os.getenv("INSTAGRAM_GRAPH_API_VERSION", "v27.0")
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            token_response = await client.get(
                f"https://graph.facebook.com/{graph_version}/oauth/access_token",
                params={
                    "client_id": app_id,
                    "client_secret": app_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            token_response.raise_for_status()
            user_token = token_response.json()["access_token"]
            pages_response = await client.get(
                f"https://graph.facebook.com/{graph_version}/me/accounts",
                params={
                    "fields": "id,name,access_token,instagram_business_account{id,username}",
                    "access_token": user_token,
                },
            )
            pages_response.raise_for_status()
            pages = pages_response.json().get("data", [])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise HTTPException(
                status_code=502,
                detail="Could not complete Instagram login. Check the Meta app configuration and granted permissions.",
            ) from exc

    accounts = []
    for page in pages:
        instagram = page.get("instagram_business_account") or {}
        if instagram.get("id") and page.get("access_token"):
            accounts.append((instagram, page))
    if not accounts:
        return HTMLResponse(
            "<h1>No Instagram professional account found</h1><p>Link a Business or Creator Instagram account to a Facebook Page, grant the requested Instagram messaging permissions, then try again.</p><p>Close this tab to return to the admin dashboard.</p>",
            status_code=400,
        )

    # The app-level webhook callback/fields are configured in Meta. Subscribe each
    # Instagram professional account so its DM events are delivered to this app.
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for instagram, page in accounts:
                subscription = await client.post(
                    f"https://graph.facebook.com/{graph_version}/{page['id']}/subscribed_apps",
                    params={
                        "subscribed_fields": "messages,messaging_postbacks",
                        "access_token": page["access_token"],
                    },
                )
                subscription.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail="Instagram login succeeded, but Meta could not subscribe the account to messaging webhooks. Check messaging permissions and try again.",
        ) from exc

    tenant = await db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Tenant was removed during Instagram login.")
    saved = []
    try:
        for instagram, page in accounts:
            connection = await db.scalar(
                select(InstagramConnection).where(
                    InstagramConnection.instagram_user_id == str(instagram["id"])
                )
            )
            now = datetime.utcnow()
            if connection is not None and connection.tenant_id != tenant.id:
                continue
            if connection is None:
                connection = InstagramConnection(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    instagram_user_id=str(instagram["id"]),
                    page_id=str(page["id"]),
                    username=instagram.get("username"),
                    status="connected",
                    created_at=now,
                    updated_at=now,
                )
                db.add(connection)
                await db.flush()
                credential = InstagramCredential(
                    id=uuid4(), connection_id=connection.id,
                    access_token_encrypted=encrypt_api_key(page["access_token"]),
                    created_at=now, updated_at=now,
                )
                db.add(credential)
            else:
                connection.page_id = str(page["id"])
                connection.username = instagram.get("username") or connection.username
                connection.status = "connected"
                connection.updated_at = now
                credential = await db.scalar(
                    select(InstagramCredential).where(InstagramCredential.connection_id == connection.id)
                )
                encrypted = encrypt_api_key(page["access_token"])
                if credential is None:
                    db.add(InstagramCredential(
                        id=uuid4(), connection_id=connection.id, access_token_encrypted=encrypted,
                        created_at=now, updated_at=now,
                    ))
                else:
                    credential.access_token_encrypted = encrypted
                    credential.updated_at = now
            saved.append(instagram.get("username") or str(instagram["id"]))
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="An Instagram account is already connected to another tenant.") from exc

    if not saved:
        return HTMLResponse(
            "<h1>No new Instagram accounts connected</h1><p>The selected Instagram account may already belong to another tenant.</p><p>Close this tab to return to the admin dashboard.</p>",
            status_code=409,
        )
    labels = ", ".join(_escape(item) for item in saved)
    return HTMLResponse(
        f"<h1>Instagram connected</h1><p>Connected {labels} to tenant {_escape(tenant.name)}.</p><p>You can close this tab and return to the admin dashboard.</p>"
    )


def _escape(value: str) -> str:
    return (
        str(value).replace("&", "&amp;").replace("<", "&lt;")
        .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#x27;")
    )
