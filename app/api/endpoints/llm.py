from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from app.utils.external_api import LLMClient
from app.db.database import get_async_session
from app.db.models import LLMRequest, LLMs
from app.core.security import get_current_user
from app.db.models import UserInfo
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.schemas.llm import ChatRequest, HistoryFilters
from app.core.rate_limit import limiter
from sqlalchemy import select
import datetime

router = APIRouter()
llm_client = LLMClient()

@router.post("/chat")
@limiter.limit("1/5 seconds")
async def chat(
    request: Request,
    req: ChatRequest,
    current_user: UserInfo = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    # 1. Проверка модели
    allowed_models = [LLMs.CHAT_GPT, LLMs.QWEN]
    if req.model not in allowed_models:
        raise HTTPException(status_code=400, detail="Invalid model")
    
    # 2. Запрос к LLM с историей
    messages_for_api = [msg.model_dump() for msg in req.messages]
    try:
        answer = await llm_client.make_request(req.model.value, messages_for_api)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"LLM service error: {str(e)}")
    
    # 3. Сохранение в БД (последний запрос пользователя и ответ)
    # Находим последнее сообщение пользователя
    last_user_message = next((m.content for m in reversed(req.messages) if m.role == 'user'), None)
    new_request = LLMRequest(
        user_id=current_user.id,
        model=req.model,
        request_text=last_user_message or "No user message",
        response_text=answer
    )
    db.add(new_request)
    await db.commit()
    await db.refresh(new_request)
    
    return {
        "response": answer,
        "request_id": new_request.id
    }



@router.get("/history")
async def get_history(
    filters: HistoryFilters = Depends(),
    current_user: UserInfo = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    # Базовый запрос: только запросы текущего пользователя
    stmt = select(LLMRequest).where(LLMRequest.user_id == current_user.id)

    # Фильтр по модели (если указана)
    if filters.model:
        stmt = stmt.where(LLMRequest.model == filters.model)

    # Фильтр по начальной дате (created_at >= start_date)
    if filters.start_date:
        # Если дата без времени, считаем с начала дня
        start = filters.start_date
        if isinstance(start, datetime.datetime):
            stmt = stmt.where(LLMRequest.created_at >= start)
        else:
            # если это date, преобразуем в datetime с 00:00:00
            stmt = stmt.where(LLMRequest.created_at >= datetime.datetime.combine(start, datetime.time.min))

    # Фильтр по конечной дате (created_at <= end_date)
    if filters.end_date:
        end = filters.end_date
        if isinstance(end, datetime.datetime):
            stmt = stmt.where(LLMRequest.created_at <= end)
        else:
            stmt = stmt.where(LLMRequest.created_at <= datetime.datetime.combine(end, datetime.time.max))

    # Сортировка: сначала новые (по убыванию created_at)
    stmt = stmt.order_by(LLMRequest.created_at.desc())

    # Выполнение запроса
    result = await db.execute(stmt)
    requests = result.scalars().all()

    # Преобразование ORM-объектов в список словарей
    return [
        {
            "id": req.id,
            "model": req.model.value if hasattr(req.model, 'value') else req.model,
            "request_text": req.request_text,
            "response_text": req.response_text,
            "created_at": req.created_at.isoformat()
        }
        for req in requests
    ]



@router.delete("/history/{request_id}")
async def delete_history(
    request_id: int,
    current_user: UserInfo = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session)
):
    # 1. Найти запись по ID
    stmt = select(LLMRequest).where(LLMRequest.id == request_id)
    result = await db.execute(stmt)
    llm_request = result.scalar_one_or_none()

    # 2. Проверка существования записи
    if not llm_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Request not found"
        )

    # 3. Проверка прав: запись должна принадлежать текущему пользователю
    if llm_request.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own requests"
        )

    # 4. Удаление записи
    await db.delete(llm_request)
    await db.commit()

    return {"message": "Request deleted successfully"}