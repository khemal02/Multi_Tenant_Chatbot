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
