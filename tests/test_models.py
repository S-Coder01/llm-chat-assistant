import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import UserInfo, LLMRequest, LLMs
from app.core.security import get_password_hash


@pytest.mark.asyncio
async def test_create_user_info(db_session):
    """Проверка создания пользователя, полей по умолчанию."""
    user = UserInfo(
        username="alice",
        hashed_password=get_password_hash("secret"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    assert user.id is not None
    assert user.created_at is not None
    assert user.is_active is True


@pytest.mark.asyncio
async def test_unique_username_constraint(db_session):
    """Два пользователя с одинаковым username не могут существовать."""
    user1 = UserInfo(username="bob", hashed_password=get_password_hash("pass1"))
    db_session.add(user1)
    await db_session.commit()

    user2 = UserInfo(username="bob", hashed_password=get_password_hash("pass2"))
    db_session.add(user2)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_llm_request_foreign_key_constraint(db_session, test_user):
    """Создание LLMRequest с корректным user_id должно проходить."""
    llm_req = LLMRequest(
        user_id=test_user.id,
        model=LLMs.CHAT_GPT,
        request_text="Hello",
        response_text="Hi there",
    )
    db_session.add(llm_req)
    await db_session.commit()
    assert llm_req.id is not None

    # Попытка создать с несуществующим user_id (например, 999999) должна вызывать ошибку
    invalid_req = LLMRequest(
        user_id=999999,
        model=LLMs.QWEN,
        request_text="?",
        response_text="?",
    )
    db_session.add(invalid_req)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_llm_request_model_enum_accepts_values(db_session, test_user):
    """Поле model должно принимать только допустимые значения из LLMs."""
    for model in LLMs:
        req = LLMRequest(
            user_id=test_user.id,
            model=model,
            request_text="test",
            response_text="test",
        )
        db_session.add(req)
    await db_session.commit()  # не должно быть ошибки


@pytest.mark.asyncio
async def test_llm_request_auto_created_at(db_session, test_user):
    """Поле created_at заполняется автоматически."""
    import datetime

    req = LLMRequest(
        user_id=test_user.id,
        model=LLMs.CHAT_GPT,
        request_text="test",
        response_text="test",
    )
    db_session.add(req)
    await db_session.commit()
    await db_session.refresh(req)

    assert req.created_at is not None
    assert isinstance(req.created_at, datetime.datetime)


@pytest.mark.asyncio
async def test_relationship_user_requests(db_session, test_user):
    """Проверка получения запросов через пользователя (если есть relationship)."""
    # Добавим два запроса
    req1 = LLMRequest(user_id=test_user.id, model=LLMs.CHAT_GPT, request_text="q1", response_text="a1")
    req2 = LLMRequest(user_id=test_user.id, model=LLMs.QWEN, request_text="q2", response_text="a2")
    db_session.add_all([req1, req2])
    await db_session.commit()

    # В current модели нет явного relationship, но можно сделать запрос вручную
    stmt = select(LLMRequest).where(LLMRequest.user_id == test_user.id)
    result = await db_session.execute(stmt)
    requests = result.scalars().all()
    assert len(requests) == 2
    # Если бы в модели был UserInfo.requests, можно было бы сделать test_user.requests

@pytest.mark.asyncio
async def test_create_inactive_user(db_session):
    """Проверка создания пользователя с is_active=False."""
    user = UserInfo(
        username="inactive_user",
        hashed_password=get_password_hash("pass"),
        is_active=False,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    assert user.is_active is False