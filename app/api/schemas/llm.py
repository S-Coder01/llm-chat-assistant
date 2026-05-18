from pydantic import BaseModel, Field, field_validator
from typing import List, Literal
from app.db.models import LLMs
import datetime

class Message(BaseModel):
    role: Literal['user', 'assistant']
    content: str

class ChatRequest(BaseModel):
    model: LLMs
    messages: List[Message]

class HistoryFilters(BaseModel):
    model: LLMs | None = None
    start_date: datetime.datetime | None = Field(None, description="Начало периода")
    end_date: datetime.datetime | None = Field(None, description="Конец периода")

    @field_validator('end_date')
    @classmethod
    def validate_date_range(cls, end_date, info):
        start_date = info.data.get('start_date')
        if start_date and end_date and start_date > end_date:
            raise ValueError('start_date must be less than or equal to end_date')
        return end_date