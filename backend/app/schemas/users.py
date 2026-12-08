from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.security import check_password_policy
from app.schemas.auth import NormalizedEmail, RoleAssignmentRead

ScopeType = Literal["faculty", "department"]


def _clean_full_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Імʼя не може бути порожнім")
    return value


def _reject_nulls(data: Any) -> Any:
    """Поля користувача не приймають null: відсутнє поле — без змін, null — помилка."""
    if isinstance(data, dict):
        for key, value in data.items():
            if value is None:
                raise ValueError(f"Поле «{key}» не може бути null")
    return data


class RoleAssignment(BaseModel):
    """Роль користувача з областю: глобальна (усі поля scope null) або факультет/кафедра."""

    role: str = Field(min_length=1, max_length=32)
    scope_type: ScopeType | None = None
    scope_id: int | None = None

    @model_validator(mode="after")
    def _check_scope_pair(self) -> "RoleAssignment":
        if (self.scope_type is None) != (self.scope_id is None):
            raise ValueError("scope_type і scope_id мають бути задані разом або обидва null")
        return self


class RoleRead(BaseModel):
    code: str
    name: str
    # Рівень ієрархії ролі (app/core/scope.py, ROLE_LEVELS).
    level: int
    # Допустимі області ролі; null — глобальна роль.
    allowed_scopes: list[ScopeType | None] = Field(default_factory=list)
    # Чи може поточний користувач видати роль хоча б в якійсь області.
    grantable: bool


class UserRead(BaseModel):
    id: int
    email: NormalizedEmail
    full_name: str
    is_active: bool
    roles: list[str] = Field(default_factory=list)
    role_names: list[str] = Field(default_factory=list)
    assignments: list[RoleAssignmentRead] = Field(default_factory=list)
    # Чи може поточний користувач редагувати цього користувача (сам себе — ні).
    can_manage: bool = False


def _check_roles_or_assignments(
    assignments: list[RoleAssignment] | None, roles: list[str] | None, *, required: bool
) -> None:
    if assignments is not None and roles is not None:
        raise ValueError("Вкажіть або assignments, або roles, а не обидва поля")
    if required and assignments is None and roles is None:
        raise ValueError("Вкажіть assignments (або застарілий roles)")
    if assignments is not None and not assignments:
        raise ValueError("Оберіть хоча б одну роль")
    if roles is not None and not roles:
        raise ValueError("Оберіть хоча б одну роль")


class UserCreate(BaseModel):
    email: NormalizedEmail
    full_name: str = Field(min_length=1, max_length=255)
    password: str
    is_active: bool = True
    # Новий формат — assignments. Застарілий roles (список кодів) означає глобальні ролі.
    assignments: list[RoleAssignment] | None = None
    roles: list[str] | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_nulls(cls, data: Any) -> Any:
        return _reject_nulls(data)

    @model_validator(mode="after")
    def _one_of_assignments_or_roles(self) -> "UserCreate":
        _check_roles_or_assignments(self.assignments, self.roles, required=True)
        return self

    @field_validator("full_name")
    @classmethod
    def _check_full_name(cls, value: str) -> str:
        return _clean_full_name(value)

    @field_validator("password")
    @classmethod
    def _check_password(cls, value: str) -> str:
        return check_password_policy(value)


class UserUpdate(BaseModel):
    """Часткове оновлення: передані поля мають бути ненульовими.

    Поле, відсутнє в запиті, не змінюється; поле з null — помилка 422, бо всі
    поля користувача не приймають null. assignments (або застарілий roles)
    замінює всі призначені ролі.
    """

    email: NormalizedEmail | None = None
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    password: str | None = None
    is_active: bool | None = None
    assignments: list[RoleAssignment] | None = None
    roles: list[str] | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_nulls(cls, data: Any) -> Any:
        return _reject_nulls(data)

    @model_validator(mode="after")
    def _at_most_one_of_assignments_or_roles(self) -> "UserUpdate":
        if self.assignments is None and self.roles is None:
            return self
        _check_roles_or_assignments(self.assignments, self.roles, required=False)
        return self

    @field_validator("full_name")
    @classmethod
    def _check_full_name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_full_name(value)

    @field_validator("password")
    @classmethod
    def _check_password(cls, value: str | None) -> str | None:
        return None if value is None else check_password_policy(value)
