# 🤖 LLM Chat Assistant

Контекстный чат-бот с поддержкой нескольких LLM (GPT-4.1 Nano, Qwen 30B) через API OpenRouter.  
Реализована аутентификация пользователей (JWT), история запросов, rate limiting, миграции базы данных, тесты и полная контейнеризация.

## Технологии

- **Backend**: FastAPI, SQLAlchemy 2.0, Alembic, asyncpg
- **Frontend**: HTML, CSS, vanilla JavaScript
- **База данных**: PostgreSQL 15
- **Аутентификация**: JWT (python-jose, passlib)
- **Лимитирование**: SlowAPI (ограничение 1 запрос в 5 секунд на IP)
- **Тестирование**: pytest, pytest-asyncio, httpx
- **Интеграция с LLM**: OpenRouter API (async)
- **Контейнеризация**: Docker, docker-compose

## Функциональность

- Регистрация и вход пользователей
- Отправка сообщений в LLM с сохранением контекста диалога
- Выбор модели (GPT-4.1 Nano / Qwen 30B)
- История всех запросов с фильтрацией по модели и дате
- Удаление отдельных запросов из истории
- Ограничение частоты запросов (1 раз в 5 секунд на IP)
- Полное покрытие API тестами (29 тестов)
- Готовность к развёртыванию через Docker

## Установка и запуск

### 1. Клонирование репозитория



```bash
git clone https://github.com/S-Coder01/llm-chat-assistant.git
cd llm-chat-assistant
```

### 2. Настройка переменных окружения

Скопируйте `.env.example` в `.env` и заполните реальными значениями:

```bash
cp .env.example .env
```

Пример содержимого `.env`:

```ini
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASS=strongpassword
DB_NAME=llm_db
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
OPENROUTER_API_KEY=your-openrouter-api-key
RATE_LIMIT_KEY_TYPE=ip
```

### 3. Запуск с помощью Docker (рекомендуется)

Убедитесь, что установлены Docker и docker-compose. Затем:

```bash
docker-compose up --build
```

Приложение будет доступно по адресу `http://localhost:8000`.  
База данных автоматически поднимется, миграции применятся.

Остановка: `Ctrl+C` или `docker-compose down`.

### 4. Локальный запуск (без Docker)

- Требования: Python 3.11+, PostgreSQL 15+

- Создайте и активируйте виртуальное окружение:

```bash
python -m venv venv
source venv/bin/activate   # Linux/Mac
venv\Scripts\activate      # Windows
```

- Установите зависимости:

```bash
pip install -r requirements.txt
```

- Выполните миграции:

```bash
alembic upgrade head
```

- Запустите сервер:

```bash
uvicorn main:app --reload
```

- Откройте `http://localhost:8000`.

## Тестирование

```bash
pytest tests/ -v
```

Все тесты должны проходить успешно (29 тестов).

## 📁 Структура проекта

```
.
├── app/
│   ├── api/               # эндпоинты и схемы
│   ├── core/              # конфигурация, безопасность, rate_limit
│   ├── db/                # модели и подключение к БД
│   └── utils/             # клиент для LLM
├── migrations/            # Alembic миграции
├── static/                # фронтенд (HTML, CSS, JS)
├── tests/                 # тесты (моделей и эндпоинтов)
├── .dockerignore          # исключения для Docker-образа
├── .env.example           # пример переменных окружения
├── .gitattributes
├── .gitignore
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── entrypoint.sh
├── LICENSE
├── main.py
├── pytest.ini
├── README.md
└── requirements.txt
```

## 📌 Примечания

- Для работы с OpenRouter требуется API-ключ (получить бесплатно на [openrouter.ai](https://openrouter.ai)).
- Модель Qwen 30B может быть заменена на другую бесплатную модель при необходимости (измените значение в `app/db/models.py`).
- Rate limiting настроен на 1 запрос в 5 секунд на IP. При необходимости измените в `app/api/endpoints/llm.py`.
- Файл статики скопирован внутрь Docker-образа, изменения фронтенда требуют пересборки образа.

## 👤 Автор

Артём Мордвинов – amordvinov856@gmail.com – [\[ссылка на GitHub\]](https://github.com/S-Coder01)

## 📄 Лицензия

MIT