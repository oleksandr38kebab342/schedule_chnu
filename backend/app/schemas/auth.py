from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field

from app.core.security import normalize_email


def _strip_lower(value: object) -> object:
    return normalize_email(value) if isinstance(value, str) else value


# Email, який перед валідацією обрізається й приводиться до нижнього регістру.
NormalizedEmail = Annotated[EmailStr, BeforeValidator(_strip_lower)]


class LoginRequest(BaseModel):
    email: NormalizedEmail
    # Мінімальна довжина й ліміт байтів тут не перевіряються: політика паролів діє
    # при їх встановленні, а вхід на будь-який непідходящий пароль має давати 401,
    # а не 422, щоб не розкривати вимоги й не блокувати старі паролі.
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RoleAssignmentRead(BaseModel):
    """Призначена роль з областю: scope_name — назва факультету/кафедри (null для глобальної)."""

    role: str
    role_name: str
    scope_type: str | None = None
    scope_id: int | None = None
    scope_name: str | None = None


class CurrentUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    is_active: bool
    roles: list[str]
    permissions: list[str]
    assignments: list[RoleAssignmentRead] = Field(default_factory=list)
    # Найвищий рівень ієрархії серед ролей (app/core/scope.py, ROLE_LEVELS).
    level: int = 0
