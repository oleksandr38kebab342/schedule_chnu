import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.errors import (
    INTEGRITY_CONFLICT_DETAIL,
    _lessons_word,
    lessons_in_use_conflict,
    register_error_handlers,
)


def _app_raising(exc: Exception) -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/boom")
    def boom():
        raise exc

    return app


def test_integrity_error_is_returned_as_409_json():
    error = IntegrityError("INSERT INTO rooms", {}, Exception("UNIQUE constraint failed"))
    client = TestClient(_app_raising(error))

    response = client.get("/boom")
    assert response.status_code == 409
    assert response.json() == {"detail": INTEGRITY_CONFLICT_DETAIL}


def test_integrity_error_detail_is_ukrainian_message():
    assert INTEGRITY_CONFLICT_DETAIL == (
        "Конфлікт даних: запис використовується або порушує унікальність"
    )


def test_other_exceptions_are_not_swallowed_by_integrity_handler():
    client = TestClient(_app_raising(ValueError("інша помилка")), raise_server_exceptions=False)
    assert client.get("/boom").status_code == 500


@pytest.mark.parametrize(
    "count, word",
    [
        (1, "заняття"),
        (2, "заняття"),
        (4, "заняття"),
        (5, "занять"),
        (11, "занять"),
        (12, "занять"),
        (21, "заняття"),
        (22, "заняття"),
        (25, "занять"),
        (101, "заняття"),
        (111, "занять"),
    ],
)
def test_lessons_word_plural_forms(count, word):
    assert _lessons_word(count) == word


def test_lessons_in_use_conflict_is_409_with_count_and_link():
    error = lessons_in_use_conflict(5, "з цією аудиторією")
    assert error.status_code == 409
    assert error.detail == (
        "Неможливо видалити: з цією аудиторією пов'язано 5 занять розкладу. "
        "Спочатку видаліть або перенесіть ці заняття."
    )
