from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.auth import SuperAdminAuthResponse, SuperAdminLogin
from app.services.super_admin_auth import login_super_admin


router = APIRouter(prefix="/auth/super-admin", tags=["super-admin authentication"])


@router.post("/login", response_model=SuperAdminAuthResponse)
async def login(data: SuperAdminLogin, db: AsyncSession = Depends(get_db)) -> SuperAdminAuthResponse:
    return await login_super_admin(data, db)
