import hashlib
import hmac
import json
import os

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse

from app.services.instagram import process_instagram_webhook


router = APIRouter(prefix="/webhooks/instagram", tags=["Instagram Meta webhooks"])


@router.get("")
async def verify_webhook(
    mode: str | None = Query(default=None, alias="hub.mode"),
    verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> PlainTextResponse:
    expected = os.getenv("INSTAGRAM_VERIFY_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Instagram webhook verification is not configured.")
    if mode == "subscribe" and verify_token and challenge and hmac.compare_digest(verify_token, expected):
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail="Webhook verification failed.")


@router.post("")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks) -> Response:
    app_secret = os.getenv("META_APP_SECRET")
    if not app_secret:
        raise HTTPException(status_code=503, detail="Meta webhook signing secret is not configured.")
    raw_body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")
    if not signature.startswith("sha256="):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature[7:], expected):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")
    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook payload.") from exc
    if not isinstance(payload, dict) or payload.get("object") not in {
        "instagram", "instagram_business_account", "page",
    }:
        raise HTTPException(status_code=400, detail="Unexpected webhook object.")
    background_tasks.add_task(process_instagram_webhook, payload)
    return Response(status_code=200)
