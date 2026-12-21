import os
from collections.abc import AsyncGenerator
from urllib.parse import urlsplit

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.session import get_db, prepare_asyncpg_url_and_args
from app.main import app

_LOCAL_TEST_HOSTS = {"localhost", "127.0.0.1", "::1", "postgres"}


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    settings = get_settings()
    db_url, connect_args = prepare_asyncpg_url_and_args(settings.database_url)
    host = (urlsplit(db_url).hostname or "").lower()
    allow_remote = os.getenv("ALLOW_DESTRUCTIVE_INTEGRATION_TESTS", "").lower() == "true"

    if host not in _LOCAL_TEST_HOSTS and not allow_remote:
        pytest.skip(
            f"Refusing to run destructive integration tests against non-local host '{host}'. "
            "Use a local test database or set ALLOW_DESTRUCTIVE_INTEGRATION_TESTS=true."
        )

    engine = create_async_engine(db_url, poolclass=NullPool, connect_args=connect_args)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        await engine.dispose()
        if os.getenv("CI", "").lower() == "true":
            pytest.fail(f"PostgreSQL must be reachable in CI: {exc}")
        pytest.skip(f"PostgreSQL not available locally for integration tests: {exc}")

    truncate_sql = (
        "TRUNCATE TABLE application_events, applications, job_matches, "
        "job_offers, candidate_profiles, users RESTART IDENTITY CASCADE"
    )
    async with session_factory() as session:
        await session.execute(text(truncate_sql))
        await session.commit()
        yield session

    await engine.dispose()


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client
    app.dependency_overrides.clear()
