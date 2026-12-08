"""Єдині обробники помилок API.

- IntegrityError (порушення FK/унікальності, що не перехоплене явною перевіркою)
  -> 409 з JSON-повідомленням замість 500; оригінальна помилка йде в лог.
- lessons_in_use_conflict — 409 для спроб видалити довідник, на який посилаються заняття.

register_error_handlers(app) викликається в app/main.py.
"""

import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)

INTEGRITY_CONFLICT_DETAIL = "Конфлікт даних: запис використовується або порушує унікальність"


async def _integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    logger.warning(
        "IntegrityError у %s %s: %s", request.method, request.url.path, exc.orig, exc_info=exc
    )
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": INTEGRITY_CONFLICT_DETAIL},
    )


def register_error_handlers(app: FastAPI) -> None:
    """Реєструє обробники помилок на застосунку (викликати один раз при старті)."""
    app.add_exception_handler(IntegrityError, _integrity_error_handler)


def _lessons_word(count: int) -> str:
    """Форма слова «заняття» для числа: 1/2-4 -> «заняття», 5+ і 11-14 -> «занять»."""
    last_two = count % 100
    last = count % 10
    if last == 1 and last_two != 11:
        return "заняття"
    if last in (2, 3, 4) and last_two not in (12, 13, 14):
        return "заняття"
    return "занять"


def lessons_in_use_conflict(lessons: int, link: str) -> HTTPException:
    """409: видалення заблоковано, бо з об'єктом пов'язано lessons занять розкладу.

    link — прикметниково-прийменникова фраза, напр. "з цією групою".
    """
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            f"Неможливо видалити: {link} пов'язано {lessons} {_lessons_word(lessons)} розкладу. "
            "Спочатку видаліть або перенесіть ці заняття."
        ),
    )
