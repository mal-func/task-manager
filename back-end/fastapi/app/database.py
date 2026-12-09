from collections.abc import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from app.config import settings

engine_options = {"poolclass": NullPool} if settings.database_url.startswith("sqlite") else {}
if settings.mysql_allow_public_key_retrieval:
    engine_options["connect_args"] = {"allow_public_key_retrieval": True}
engine = create_async_engine(settings.database_url, pool_pre_ping=True, **engine_options)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

class Base(DeclarativeBase):
    pass

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
