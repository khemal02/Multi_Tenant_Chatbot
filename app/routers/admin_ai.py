from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import and_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import encrypt_api_key
from app.core.dependencies import require_super_admin
from app.database import get_db
from app.models import AIModel, AIProvider, AIProviderConfig, PlatformAdmin
from app.schemas.admin_ai import AIModelStatus, ProviderKeyStatus, SaveAIModel, SaveProviderKey
from app.services.ai_adapters import ADAPTERS, list_available_models


router = APIRouter(tags=["super-admin AI providers"])
_UI_FILE = Path(__file__).resolve().parents[1] / "ui" / "super_admin_ai.html"


@router.get("/admin/ai", response_class=HTMLResponse, include_in_schema=False)
async def admin_ai_page() -> HTMLResponse:
    return HTMLResponse(_UI_FILE.read_text(encoding="utf-8"))


@router.get("/api/admin/ai/providers", response_model=list[ProviderKeyStatus])
async def list_providers(
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ProviderKeyStatus]:
    query = (
        select(AIProvider, AIProviderConfig)
        .outerjoin(
            AIProviderConfig,
            and_(
                AIProviderConfig.provider_id == AIProvider.id,
                AIProviderConfig.is_active.is_(True),
            ),
        )
        .where(AIProvider.provider_name.in_(ADAPTERS))
        .order_by(AIProvider.provider_name, AIProviderConfig.updated_at.desc().nullslast())
    )
    rows = (await db.execute(query)).all()
    statuses: dict[str, ProviderKeyStatus] = {}
    for provider, config in rows:
        statuses.setdefault(
            provider.provider_name,
            ProviderKeyStatus(
                provider_name=provider.provider_name,
                active=provider.is_active is True,
                configured=config is not None,
                config_name=config.config_name if config else None,
            ),
        )
    return list(statuses.values())


@router.put(
    "/api/admin/ai/providers/{provider_name}/key",
    response_model=ProviderKeyStatus,
)
async def save_provider_key(
    provider_name: str,
    data: SaveProviderKey,
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> ProviderKeyStatus:
    name = provider_name.strip().lower()
    if name not in ADAPTERS:
        raise HTTPException(status_code=404, detail="Unsupported AI provider.")

    provider = await db.scalar(
        select(AIProvider).where(
            AIProvider.provider_name == name,
            AIProvider.is_active.is_(True),
        )
    )
    if provider is None:
        raise HTTPException(status_code=404, detail="Active AI provider was not found.")

    config_name = data.config_name.strip()
    api_key = data.api_key.strip()
    if not config_name or not api_key:
        raise HTTPException(status_code=422, detail="Config name and API key cannot be blank.")

    # Serialize writes for this provider/config pair without requiring a schema migration.
    lock_id = f"ai-provider-config:{provider.id}:{config_name}"
    await db.execute(text("select pg_advisory_xact_lock(hashtext(:lock_id))"), {"lock_id": lock_id})
    config = await db.scalar(
        select(AIProviderConfig)
        .where(
            AIProviderConfig.provider_id == provider.id,
            AIProviderConfig.config_name == config_name,
        )
        .with_for_update()
    )

    await db.execute(
        update(AIProviderConfig)
        .where(AIProviderConfig.provider_id == provider.id)
        .values(is_active=False)
    )
    if config is None:
        config = AIProviderConfig(
            id=uuid4(),
            provider_id=provider.id,
            config_name=config_name,
            api_key_encrypted=encrypt_api_key(api_key),
            is_active=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        db.add(config)
    else:
        config.api_key_encrypted = encrypt_api_key(api_key)
        config.is_active = True
        config.updated_at = datetime.utcnow()

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not save provider configuration.",
        ) from exc

    return ProviderKeyStatus(
        provider_name=name,
        active=True,
        configured=True,
        config_name=config_name,
    )


@router.get("/api/admin/ai/providers/{provider_name}/available-models", response_model=list[str])
async def get_available_models(
    provider_name: str,
    config_name: str = "default",
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> list[str]:
    try:
        return await list_available_models(db, provider_name, config_name)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not fetch models from the provider API.") from exc


@router.get("/api/admin/ai/providers/{provider_name}/models", response_model=list[AIModelStatus])
async def get_configured_models(
    provider_name: str,
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AIModelStatus]:
    provider = await db.scalar(select(AIProvider).where(AIProvider.provider_name == provider_name.lower()))
    if provider is None:
        raise HTTPException(status_code=404, detail="AI provider was not found.")
    rows = (
        await db.scalars(select(AIModel).where(AIModel.provider_id == provider.id).order_by(AIModel.model_name))
    ).all()
    return [AIModelStatus(id=row.id, model_name=row.model_name, model_type=row.model_type, active=row.is_active is True) for row in rows]


@router.put("/api/admin/ai/providers/{provider_name}/models", response_model=AIModelStatus)
async def save_configured_model(
    provider_name: str,
    data: SaveAIModel,
    config_name: str = "default",
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> AIModelStatus:
    name = provider_name.strip().lower()
    provider = await db.scalar(
        select(AIProvider).where(AIProvider.provider_name == name, AIProvider.is_active.is_(True))
    )
    if provider is None:
        raise HTTPException(status_code=404, detail="Active AI provider was not found.")
    model_name = data.model_name.strip()
    if not model_name:
        raise HTTPException(status_code=422, detail="Model name cannot be blank.")
    try:
        available = await list_available_models(db, name, config_name)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not fetch models from the provider API.") from exc
    if model_name not in available:
        raise HTTPException(status_code=422, detail="Select a model returned by the provider API.")

    model = await db.scalar(
        select(AIModel).where(AIModel.provider_id == provider.id, AIModel.model_name == model_name)
    )
    if model is None:
        model = AIModel(id=uuid4(), provider_id=provider.id, model_name=model_name, model_type=data.model_type, is_active=True)
        db.add(model)
    else:
        model.model_type = data.model_type
        model.is_active = True
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail="This provider model is already being configured.") from exc
    return AIModelStatus(id=model.id, model_name=model.model_name, model_type=model.model_type, active=True)


@router.patch("/api/admin/ai/providers/{provider_name}/models/{model_id}", response_model=AIModelStatus)
async def set_model_active(
    provider_name: str,
    model_id: UUID,
    active: bool,
    _: PlatformAdmin = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> AIModelStatus:
    provider = await db.scalar(select(AIProvider).where(AIProvider.provider_name == provider_name.lower()))
    if provider is None:
        raise HTTPException(status_code=404, detail="AI provider was not found.")
    model = await db.scalar(select(AIModel).where(AIModel.id == model_id, AIModel.provider_id == provider.id))
    if model is None:
        raise HTTPException(status_code=404, detail="Configured model was not found.")
    model.is_active = active
    await db.commit()
    return AIModelStatus(id=model.id, model_name=model.model_name, model_type=model.model_type, active=active)
