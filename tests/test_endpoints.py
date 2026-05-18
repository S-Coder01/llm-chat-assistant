import pytest
from httpx import AsyncClient
from sqlalchemy import select
from datetime import datetime, timezone, timedelta
import asyncio

from app.db.models import LLMRequest, LLMs, UserInfo
from app.core.security import create_jwt_token
from app.api.schemas.llm import ChatRequest

# ----- Регистрация и логин -----

@pytest.mark.asyncio
async def test_register_success(client: AsyncClient, db_session):
    response = await client.post("/api/auth/register/", json={
        "username": "newuser",
        "password": "newpass"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "New user created"
    assert "user_id" in data

    # Проверяем, что пользователь появился в БД
    stmt = select(UserInfo).where(UserInfo.username == "newuser")
    result = await db_session.execute(stmt)
    user = result.scalar_one_or_none()
    assert user is not None


@pytest.mark.asyncio
async def test_register_duplicate_username(client: AsyncClient, test_user):
    response = await client.post("/api/auth/register/", json={
        "username": test_user.username,
        "password": "anything"
    })
    assert response.status_code == 409
    assert "User already exists" in response.text


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient, test_user):
    response = await client.post("/api/auth/login", data={
        "username": test_user.username,
        "password": "testpass"
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient, test_user):
    response = await client.post("/api/auth/login", data={
        "username": test_user.username,
        "password": "wrong"
    })
    assert response.status_code == 401
    assert "Incorrect username or password" in response.text


@pytest.mark.asyncio
async def test_login_nonexistent_user(client: AsyncClient):
    response = await client.post("/api/auth/login", data={
        "username": "ghost",
        "password": "abc"
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_inactive_user(client: AsyncClient, db_session):
    """Неактивный пользователь не должен логиниться."""
    from app.core.security import get_password_hash
    inactive_user = UserInfo(
        username="inactive",
        hashed_password=get_password_hash("testpass"),
        is_active=False,
    )
    db_session.add(inactive_user)
    await db_session.commit()

    response = await client.post("/api/auth/login", data={
        "username": "inactive",
        "password": "testpass"
    })
    assert response.status_code == 401
    assert "Incorrect username or password" in response.text


# ----- Эндпоинт /chat -----

@pytest.mark.asyncio
async def test_chat_success(authenticated_client: AsyncClient, db_session, mock_llm_client):
    """Успешный запрос к LLM."""
    payload = {
        "model": "gpt-4.1-nano",
        "messages": [{"role": "user", "content": "Hello, LLM!"}]
    }
    response = await authenticated_client.post("/api/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["response"] == "Mocked LLM response"
    request_id = data["request_id"]
    assert request_id is not None

    # Проверяем, что запись сохранилась в БД
    stmt = select(LLMRequest).where(LLMRequest.id == request_id)
    result = await db_session.execute(stmt)
    llm_req = result.scalar_one()
    assert llm_req.request_text == "Hello, LLM!"
    assert llm_req.model == LLMs.CHAT_GPT


@pytest.mark.asyncio
async def test_chat_invalid_model(authenticated_client: AsyncClient):
    response = await authenticated_client.post("/api/chat", json={
        "model": "invalid-model",
        "messages": [{"role": "user", "content": "Hi"}]
    })
    # Pydantic выдаст 422 (Validation Error), так как model не соответствует Enum
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_llm_service_error(authenticated_client: AsyncClient, mock_llm_client):
    mock_llm_client.side_effect = Exception("OpenRouter timeout")
    response = await authenticated_client.post("/api/chat", json={
        "model": "gpt-4.1-nano",
        "messages": [{"role": "user", "content": "Will this fail?"}]
    })
    assert response.status_code == 503
    assert "LLM service error" in response.text


@pytest.mark.asyncio
async def test_chat_unauthenticated(client: AsyncClient):
    response = await client.post("/api/chat", json={
        "model": "gpt-4.1-nano",
        "messages": [{"role": "user", "content": "No token"}]
    })
    assert response.status_code == 401
    assert "Not authenticated" in response.text


@pytest.mark.asyncio
async def test_chat_inactive_user(authenticated_client: AsyncClient, inactive_auth_token: str):
    """Неактивный пользователь не должен иметь доступ к /chat, даже с валидным токеном."""
    client_with_inactive_token = authenticated_client
    client_with_inactive_token.headers["Authorization"] = f"Bearer {inactive_auth_token}"
    response = await client_with_inactive_token.post("/api/chat", json={
        "model": "gpt-4.1-nano",
        "messages": [{"role": "user", "content": "test"}]
    })
    assert response.status_code == 401


# ----- Эндпоинт /history -----

@pytest.mark.asyncio
async def test_history_no_filters(authenticated_client: AsyncClient, db_session, test_user, mock_llm_client):
    # Создаём несколько запросов для пользователя
    for i in range(3):
        req = LLMRequest(
            user_id=test_user.id,
            model=LLMs.CHAT_GPT if i % 2 == 0 else LLMs.QWEN,
            request_text=f"Query {i}",
            response_text=f"Response {i}"
        )
        db_session.add(req)
    await db_session.commit()

    response = await authenticated_client.get("/api/history")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3
    # Сортировка по убыванию created_at
    dates = [item["created_at"] for item in data]
    assert dates == sorted(dates, reverse=True)


@pytest.mark.asyncio
async def test_history_filter_by_model(authenticated_client: AsyncClient, db_session, test_user):
    # Создаём запросы с разными моделями
    req1 = LLMRequest(user_id=test_user.id, model=LLMs.CHAT_GPT, request_text="gpt", response_text="ok")
    req2 = LLMRequest(user_id=test_user.id, model=LLMs.QWEN, request_text="qwen", response_text="ok")
    db_session.add_all([req1, req2])
    await db_session.commit()

    response = await authenticated_client.get("/api/history?model=gpt-4.1-nano")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["model"] == "gpt-4.1-nano"


@pytest.mark.asyncio
async def test_history_filter_by_date_range(authenticated_client: AsyncClient, db_session, test_user):

    # Создаём первую запись
    req1 = LLMRequest(user_id=test_user.id, model=LLMs.CHAT_GPT, request_text="first", response_text="ok")
    db_session.add(req1)
    await db_session.commit()
    await db_session.refresh(req1)
    t1 = req1.created_at

    await asyncio.sleep(1)  # чтобы даты гарантированно различались

    # Создаём вторую запись
    req2 = LLMRequest(user_id=test_user.id, model=LLMs.CHAT_GPT, request_text="second", response_text="ok")
    db_session.add(req2)
    await db_session.commit()
    await db_session.refresh(req2)
    t2 = req2.created_at

    # Интервал, включающий обе записи (от t1 - 1 сек до t2 + 1 сек)
    start_wide = (t1 - timedelta(seconds=1)).isoformat()
    end_wide = (t2 + timedelta(seconds=1)).isoformat()
    resp_wide = await authenticated_client.get(f"/api/history?start_date={start_wide}&end_date={end_wide}")
    assert resp_wide.status_code == 200
    data_wide = resp_wide.json()
    assert len(data_wide) == 2
    texts_wide = [item["request_text"] for item in data_wide]
    assert "first" in texts_wide
    assert "second" in texts_wide

    # Интервал, начинающийся после t2 (на 1 секунду позже), должен вернуть пустой список
    start_after = (t2 + timedelta(seconds=1)).isoformat()
    resp_after = await authenticated_client.get(f"/api/history?start_date={start_after}")
    assert resp_after.status_code == 200
    data_after = resp_after.json()
    assert len(data_after) == 0


@pytest.mark.asyncio
async def test_history_invalid_date_range(authenticated_client: AsyncClient):
    # Создаём даты с часовым поясом UTC
    now = datetime.now(timezone.utc)
    start = (now + timedelta(days=1)).isoformat()
    end = now.isoformat()
    response = await authenticated_client.get(f"/api/history?start_date={start}&end_date={end}")
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_history_does_not_show_other_users_requests(authenticated_client, db_session, test_user):
    # Другой пользователь
    from app.core.security import get_password_hash
    other_user = UserInfo(username="other", hashed_password=get_password_hash("pass"))
    db_session.add(other_user)
    await db_session.commit()
    # Запрос другого пользователя
    other_req = LLMRequest(user_id=other_user.id, model=LLMs.CHAT_GPT, request_text="secret", response_text="xxx")
    db_session.add(other_req)
    # Запрос текущего
    my_req = LLMRequest(user_id=test_user.id, model=LLMs.CHAT_GPT, request_text="mine", response_text="ok")
    db_session.add(my_req)
    await db_session.commit()

    response = await authenticated_client.get("/api/history")
    data = response.json()
    assert len(data) == 1
    assert data[0]["request_text"] == "mine"


@pytest.mark.asyncio
async def test_history_inactive_user(authenticated_client: AsyncClient, inactive_auth_token: str):
    """Неактивный пользователь не должен иметь доступ к /history."""
    client_with_inactive_token = authenticated_client
    client_with_inactive_token.headers["Authorization"] = f"Bearer {inactive_auth_token}"
    response = await client_with_inactive_token.get("/api/history")
    assert response.status_code == 401


# ----- Эндпоинт DELETE /history/{request_id} -----

@pytest.mark.asyncio
async def test_delete_own_request_success(authenticated_client: AsyncClient, db_session, test_user):
    req = LLMRequest(user_id=test_user.id, model=LLMs.CHAT_GPT, request_text="to delete", response_text="bye")
    db_session.add(req)
    await db_session.commit()
    request_id = req.id

    response = await authenticated_client.delete(f"/api/history/{request_id}")
    assert response.status_code == 200
    assert response.json()["message"] == "Request deleted successfully"

    # Проверяем, что запись удалена
    stmt = select(LLMRequest).where(LLMRequest.id == request_id)
    result = await db_session.execute(stmt)
    assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_not_found(authenticated_client: AsyncClient):
    response = await authenticated_client.delete("/api/history/999999")
    assert response.status_code == 404
    assert "Request not found" in response.text


@pytest.mark.asyncio
async def test_delete_other_users_request(authenticated_client, db_session, test_user):
    # Создаём другого пользователя и его запрос
    from app.core.security import get_password_hash
    other_user = UserInfo(username="other2", hashed_password=get_password_hash("pass"))
    db_session.add(other_user)
    await db_session.commit()
    other_req = LLMRequest(user_id=other_user.id, model=LLMs.CHAT_GPT, request_text="not mine", response_text="no")
    db_session.add(other_req)
    await db_session.commit()

    response = await authenticated_client.delete(f"/api/history/{other_req.id}")
    assert response.status_code == 403
    assert "You can only delete your own requests" in response.text

    # Запись осталась в БД
    stmt = select(LLMRequest).where(LLMRequest.id == other_req.id)
    result = await db_session.execute(stmt)
    assert result.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_delete_unauthenticated(client: AsyncClient, db_session, test_user):
    # Создаём запрос
    req = LLMRequest(user_id=test_user.id, model=LLMs.CHAT_GPT, request_text="temp", response_text="temp")
    db_session.add(req)
    await db_session.commit()

    response = await client.delete(f"/api/history/{req.id}")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_delete_inactive_user(authenticated_client: AsyncClient, db_session, test_user, inactive_auth_token: str):
    """Неактивный пользователь не может удалять записи."""
    # Создаём запрос от активного пользователя
    req = LLMRequest(user_id=test_user.id, model=LLMs.CHAT_GPT, request_text="temp", response_text="temp")
    db_session.add(req)
    await db_session.commit()
    client_with_inactive_token = authenticated_client
    client_with_inactive_token.headers["Authorization"] = f"Bearer {inactive_auth_token}"
    response = await client_with_inactive_token.delete(f"/api/history/{req.id}")
    assert response.status_code == 401