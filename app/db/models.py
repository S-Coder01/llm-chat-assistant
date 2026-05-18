from sqlalchemy import String, BigInteger, DateTime, Boolean, func, Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.db.database import Base
from enum import Enum as PyEnum

class LLMs(PyEnum):
    CHAT_GPT = "gpt-4.1-nano"
    QWEN = "qwen3-30b-a3b"

class UserInfo(Base):
    __tablename__ = "user_info"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(150), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

class LLMRequest(Base):  # переименовано
    __tablename__ = "llm_request"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    # Внешний ключ на user_info.id
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("user_info.id"), nullable=False, index=True)
    model: Mapped[LLMs] = mapped_column(
        Enum(LLMs, values_callable=lambda x: [e.value for e in x], name="llms_enum"),
        nullable=False,
        server_default=LLMs.CHAT_GPT.value
    )
    request_text: Mapped[str] = mapped_column(nullable=False)
    response_text: Mapped[str] = mapped_column(nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())