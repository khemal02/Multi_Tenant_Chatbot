import os
from collections.abc import AsyncGenerator

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

load_dotenv()


def _database_url() -> URL | None:
    value = os.getenv("DATABASE_URL")
    if not value:
        return None

    url = make_url(value)
    # Neon provides a standard PostgreSQL URL. Use asyncpg with TLS for async access.
    query = dict(url.query)
    query.pop("sslmode", None)
    # libpq connection strings may include this option, which asyncpg does not accept.
    query.pop("channel_binding", None)
    return url.set(drivername="postgresql+asyncpg", query=query)


_url = _database_url()
engine = (
    create_async_engine(_url, connect_args={"ssl": "require"}, pool_pre_ping=True)
    if _url
    else None
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False) if engine else None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL is not set. Add your Neon connection string to .env.")

    async with SessionLocal() as session:
        yield session
