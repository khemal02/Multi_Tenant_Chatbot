from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.auth import TenantAuthResponse, TenantLogin, TenantRegistration
from app.services.tenant_auth import login_tenant, register_tenant


router = APIRouter(prefix="/auth/tenant", tags=["tenant authentication"])


@router.post("/register", response_model=TenantAuthResponse, status_code=status.HTTP_201_CREATED)
async def register(data: TenantRegistration, db: AsyncSession = Depends(get_db)) -> TenantAuthResponse:
    return await register_tenant(data, db)


@router.post("/login", response_model=TenantAuthResponse)
async def login(data: TenantLogin, db: AsyncSession = Depends(get_db)) -> TenantAuthResponse:
    return await login_tenant(data, db)
