from fastapi import FastAPI

from app.routers.admin_ai import router as admin_ai_router
from app.routers.admin_whatsapp import router as admin_whatsapp_router
from app.routers.instagram_webhook import router as instagram_webhook_router
from app.routers.instagram_oauth import router as instagram_oauth_router
from app.routers.super_admin_auth import router as super_admin_auth_router
from app.routers.tenant_auth import router as tenant_auth_router
from app.routers.tenant_chat import router as tenant_chat_router
from app.routers.whatsapp_webhook import router as whatsapp_webhook_router

app = FastAPI(
    title="Multi-tenant Chatbot API",
    version="0.1.0",
)

app.include_router(tenant_auth_router)
app.include_router(tenant_chat_router)
app.include_router(admin_ai_router)
app.include_router(admin_whatsapp_router)
app.include_router(instagram_webhook_router)
app.include_router(instagram_oauth_router)
app.include_router(super_admin_auth_router)
app.include_router(whatsapp_webhook_router)


@app.get("/", tags=["health"])
async def root() -> dict[str, str]:
    return {"message": "API is running"}


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
