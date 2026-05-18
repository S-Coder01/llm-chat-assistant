import sys
import os
import asyncio
from typing import AsyncGenerator
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

# Сначала отключаем лимитер в модуле, из которого он будет импортирован
from app.core.rate_limit import limiter
def no_limit(*args, **kwargs):
    def decorator(func):
        return func
    return decorator
limiter.limit = no_limit

# Теперь импортируем приложение (оно использует limiter)
from app.db.database import Base, get_async_session
from main import app
from app.core.security import create_jwt_token
from app.db.models import UserInfo
from app.utils.external_api import LLMClient

os.environ["RATE_LIMIT_KEY_TYPE"] = "global"

TEST_DATABASE_URL = "postgresql+asyncpg://test_user:test_pass@localhost/test_db"

engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
TestingSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Создаёт таблицы один раз перед всеми тестами (синхронно)."""
    async def create_all():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    asyncio.run(create_all())
    yield
    async def drop_all():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    asyncio.run(drop_all())


@pytest.fixture(autouse=True)
async def clean_tables():
    """Очищает все таблицы перед каждым тестом."""
    async with TestingSessionLocal() as session:
        for table in reversed(Base.metadata.sorted_tables):
            await session.execute(table.delete())
        await session.commit()


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Возвращает сессию БД для каждого теста."""
    async with TestingSessionLocal() as session:
        yield session


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_async_session() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_async_session] = override_get_async_session

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture
async def test_user(db_session: AsyncSession) -> UserInfo:
    from app.core.security import get_password_hash
    user = UserInfo(
        username="testuser",
        hashed_password=get_password_hash("testpass"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def auth_token(test_user: UserInfo) -> str:
    return create_jwt_token({"sub": test_user.username})


@pytest.fixture
async def authenticated_client(client: AsyncClient, auth_token: str) -> AsyncClient:
    client.headers["Authorization"] = f"Bearer {auth_token}"
    return client


@pytest.fixture
async def inactive_user(db_session: AsyncSession) -> UserInfo:
    from app.core.security import get_password_hash
    user = UserInfo(
        username="inactive_user",
        hashed_password=get_password_hash("testpass"),
        is_active=False,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def inactive_auth_token(inactive_user: UserInfo) -> str:
    return create_jwt_token({"sub": inactive_user.username})


@pytest.fixture
def mock_llm_client(monkeypatch):
    mock = AsyncMock(return_value="Mocked LLM response")
    monkeypatch.setattr(LLMClient, "make_request", mock)
    return mock