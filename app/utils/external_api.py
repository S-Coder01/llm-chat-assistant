import asyncio
from openai import AsyncOpenAI
from app.core.config import settings

class LLMClient:
    def __init__(self):
        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.OPENROUTER_API_KEY,
        )
    
    async def make_request(self, model: str, messages: list[dict]) -> str:
        """Асинхронно отправляет запрос к LLM и возвращает ответ."""
        try:
            response = await self.client.chat.completions.create(
                model=model,
                messages=messages
            )
            return response.choices[0].message.content
        except Exception as e:
            raise RuntimeError(f"LLM request failed: {str(e)}")