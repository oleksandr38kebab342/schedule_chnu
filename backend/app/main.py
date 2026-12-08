from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.router import api_router
from app.core.config import settings, validate_production_settings
from app.core.errors import register_error_handlers
from app.services import cache

# Методи, після яких можуть змінитися дані розкладу.
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# Вхід (логін), експорт і керування користувачами не змінюють розклад, тож версію
# публічного кешу не скидаємо. Перевірка за повним сегментом: /api/v1/authority — це не /auth.
_NON_INVALIDATING_PREFIXES = ("/api/v1/auth", "/api/v1/export", "/api/v1/users")


def _invalidates_public_cache(scope: Scope) -> bool:
    if scope["type"] != "http" or scope["method"] not in _MUTATING_METHODS:
        return False
    path = scope["path"]
    return not any(path == p or path.startswith(p + "/") for p in _NON_INVALIDATING_PREFIXES)


class InvalidateScheduleCacheMiddleware:
    """Після успішної зміни даних (статус < 400) збільшує версію публічного кешу.

    Версію збільшуємо ДО відправки заголовків відповіді: до моменту
    http.response.start зміна вже закомічена в БД, тож клієнт, який одразу
    перезавантажив сторінку, не отримає стару відповідь із кешу.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not _invalidates_public_cache(scope):
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start" and message["status"] < 400:
                # Redis може бути недоступний — bump тоді тихо пропускається.
                await run_in_threadpool(cache.bump_version)
            await send(message)

        await self.app(scope, receive, send_wrapper)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # У production не стартуємо з секретами за замовчуванням (RuntimeError з понятним текстом).
    validate_production_settings(settings)
    yield


app = FastAPI(
    title="Система управління навчальним розкладом",
    description="API для формування, перевірки та відображення розкладу занять.",
    version="0.2.0",
    lifespan=lifespan,
)

# Фронтенд живе на іншому порту (Vite / Nginx), тому браузеру потрібен CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(InvalidateScheduleCacheMiddleware)
register_error_handlers(app)

app.include_router(api_router)


@app.get("/health", tags=["service"])
def health() -> dict[str, str]:
    return {"status": "ok"}
