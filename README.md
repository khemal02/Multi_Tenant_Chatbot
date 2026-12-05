# Multi-tenant Chatbot API

Minimal FastAPI starter.

## Run locally

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set DATABASE_URL to your Neon pooled connection string.
fastapi dev app/main.py
```

The app uses SQLAlchemy's async engine with `asyncpg` and TLS for Neon. Inject `get_db` into route handlers to receive an `AsyncSession`:

```python
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db


@app.get("/example")
async def example(db: AsyncSession = Depends(get_db)):
    ...
```

`app/models.py` maps the existing Neon schema, including tenants, memberships, conversations, messages, AI configuration, documents and vector embeddings, WhatsApp, usage, and audit records. These are mappings to the database already present; the app does not create or migrate tables on startup.

Open `http://127.0.0.1:8000/docs` for the interactive API docs. Keep `.env` private; it contains database credentials.

## Authentication

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/auth/tenant/register` | Register a tenant and its first `tenant_admin` user |
| `POST` | `/auth/tenant/login` | Sign in using email and password |
| `POST` | `/auth/super-admin/login` | Sign in an existing active platform admin |

Tenant registration body:

```json
{
  "tenant_name": "Acme",
  "name": "Owner Name",
  "email": "owner@example.com",
  "password": "use-a-long-unique-password"
}
```

Tenant login body uses `email` and `password`; the tenant is resolved from the user's membership. Super-admin login uses `email` and `password`. There is intentionally no super-admin registration endpoint; platform administrators must already exist in `platform_admins`. Passwords are hashed with Argon2 and successful requests return a short-lived bearer JWT. Set a private `JWT_SECRET_KEY` in `.env` before deployment.

## Super-admin AI provider keys

Open `http://127.0.0.1:8000/admin/ai` and sign in with an existing super-admin account. The page lists active `openai`, `groq`, `gemini`, and `openrouter` providers. Save or replace a key there; the API encrypts it using `API_KEY_ENCRYPTION_KEY` before writing to `ai_provider_configs.api_key_encrypted`. The super admin can then fetch the provider API model list and enable chat models. The tenant chat tries providers in this order: OpenRouter, Groq, Gemini, then OpenAI. It falls back to the next enabled model when a provider fails. Key values are never returned by the API and are only used by server-side adapters in `app/services/ai_adapters.py`.

Set `API_KEY_ENCRYPTION_KEY` to a generated Fernet key in `.env` and keep it backed up separately from the database. For a new deployment, generate one with:

```powershell
py -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Changing or losing the encryption key makes already stored provider keys unreadable. The adapters expose `generate_chat_completion(db, provider_name, model, messages)` for application services.

## Tenant chat

Tenants can open `http://127.0.0.1:8000/chat`, sign in with their email and password, and send messages with live token streaming; provider selection happens automatically in this order: OpenRouter, Groq, Gemini, then OpenAI, with fallback across enabled configurations. The API stores messages in that tenant's conversation and rejects conversation IDs that belong to another tenant. Chat uses the shared active provider key on the server; it is never sent to the browser. If no provider key is configured, the chat page asks the super admin to configure one.

## WhatsApp Cloud API channel

Set these values in `.env` before configuring a Meta webhook:

```dotenv
META_APP_SECRET=your-meta-app-secret
WHATSAPP_VERIFY_TOKEN=your-private-webhook-verification-token
WHATSAPP_GRAPH_API_VERSION=v27.0
INSTAGRAM_VERIFY_TOKEN=your-private-instagram-webhook-verification-token
INSTAGRAM_GRAPH_API_VERSION=v27.0
```

`META_APP_SECRET` is used to validate Meta's `X-Hub-Signature-256` webhook signature. `WHATSAPP_VERIFY_TOKEN` is the shared value Meta sends during webhook setup. Choose your own private value and enter the same value in Meta's webhook settings. The Graph API version can be changed as Meta releases newer supported versions.

Sign in at `/admin/ai` as a super admin and use **WhatsApp Cloud API connections** to select a tenant and save its WABA ID, phone number ID, display details, and access token. The token is encrypted with `API_KEY_ENCRYPTION_KEY`, and the UI never displays it again. The database schema must already include the mapped WhatsApp tables.

In Meta's app dashboard, set the callback URL to `https://<your-public-host>/webhooks/whatsapp`, enter the matching verify token, and subscribe the WhatsApp Business Account webhook to the `messages` field. Meta requires an HTTPS reachable callback. The app verifies the GET challenge and signed POST payloads. Inbound text messages create tenant-scoped WhatsApp conversations, use enabled AI models with fallback in the configured provider order, and send replies through the WhatsApp Cloud API. Delivery status callbacks update stored message statuses. The integration supports text replies; other incoming message types are recorded as a short type notice for the assistant.

## Instagram DM channel

Instagram messaging requires an Instagram professional account. For Facebook Login, the account must be linked to a Facebook Page and the send API uses that Page ID, the recipient's Instagram-scoped ID, and a Page access token. The account owner must initiate a conversation, and replies are limited to Meta's standard 24-hour messaging window. See Meta's [Instagram Messaging guide](https://developers.facebook.com/documentation/business-messaging/instagram-messaging) and [send-message policy](https://developers.facebook.com/docs/messenger-platform/send-messages/).

Set `INSTAGRAM_VERIFY_TOKEN` in `.env` to a private value and configure the same value in Meta's webhook settings. The shared `META_APP_SECRET` validates Instagram webhook signatures. Set the callback URL to `https://<your-public-host>/webhooks/instagram` and subscribe to the Instagram `messages` webhook field. The receiver also accepts `messaging_postbacks` when configured.

For Instagram Business Login, configure `INSTAGRAM_APP_ID`, `INSTAGRAM_CONFIG_ID`, and `META_APP_SECRET` in the deployment environment. Set `INSTAGRAM_REDIRECT_URI` to `https://multitenantchatbot-production.up.railway.app/auth/instagram/callback` (or the equivalent URL for your deployment), and register that exact URL under Meta's valid OAuth redirect URIs. This OAuth redirect is separate from the webhook callback `/webhooks/instagram`. Tenant administrators can open `/chat` and choose **Continue with Instagram**; Meta returns to the OAuth callback, which exchanges the authorization code and saves linked professional account(s) and encrypted Page access token(s) for the signed-in tenant.

As a super admin, use **Instagram DM connections** in `/admin/ai`, select a tenant, and choose **Continue with Instagram**. The OAuth callback associates the granted professional Instagram account(s) and encrypted Page token(s) with that tenant. Incoming text DMs create tenant-scoped shared chat history and trigger an AI reply using that tenant's enabled models and the configured OpenRouter, Groq, Gemini, OpenAI fallback order. Instagram-specific identity, credentials, messages, and webhook events are stored separately. The existing database conversation enum does not include Instagram, so Instagram threads currently use the shared conversation table's `web` channel label.

Before deploying/using Instagram, run [`sql/instagram_schema.sql`](sql/instagram_schema.sql) in the Neon SQL Editor (or with `psql`) against the same database as `DATABASE_URL`. This creates the five Instagram tables if they are missing. The application does not run migrations automatically; otherwise the admin page fails with `relation "instagram_connections" does not exist`.
