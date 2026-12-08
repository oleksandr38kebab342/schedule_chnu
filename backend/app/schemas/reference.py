from datetime import time
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import not_null

# Довжина рядків відповідає колонкам у app/models/ (String(N)); інакше Postgres дає 500.
_ALIAS = Annotated[str, Field(min_length=1, max_length=64)]  # RoomAlias.alias: String(64)


# ---------- Teachers ----------
class TeacherCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=128)
    last_name: str = Field(min_length=1, max_length=128)
    middle_name: str | None = Field(default=None, max_length=128)
    short_name: str | None = Field(default=None, max_length=128)
    degree: str | None = Field(default=None, max_length=128)
    position: str | None = Field(default=None, max_length=128)
    department_ids: list[int] = Field(default_factory=list)
    primary_department_id: int | None = None


class TeacherUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=128)
    last_name: str | None = Field(default=None, min_length=1, max_length=128)
    middle_name: str | None = Field(default=None, max_length=128)
    short_name: str | None = Field(default=None, max_length=128)
    degree: str | None = Field(default=None, max_length=128)
    position: str | None = Field(default=None, max_length=128)
    is_active: bool | None = None
    department_ids: list[int] | None = None
    primary_department_id: int | None = None

    @field_validator("first_name", "last_name", "is_active", "department_ids")
    @classmethod
    def _no_null(cls, value):
        return not_null(value)


class TeacherRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    middle_name: str | None
    short_name: str | None
    full_name: str
    degree: str | None
    position: str | None
    is_active: bool
    department_ids: list[int] = Field(default_factory=list)
    primary_department_id: int | None = None


# ---------- Groups / subgroups / streams ----------
class GroupCreate(BaseModel):
    department_id: int
    name: str = Field(min_length=1, max_length=64)  # Group.name: String(64)
    course: int | None = Field(default=None, ge=1, le=6)
    students_count: int | None = Field(default=None, gt=0)


class GroupUpdate(BaseModel):
    department_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=64)
    course: int | None = Field(default=None, ge=1, le=6)
    students_count: int | None = Field(default=None, gt=0)
    is_active: bool | None = None

    @field_validator("department_id", "name", "is_active")
    @classmethod
    def _no_null(cls, value):
        return not_null(value)


class GroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    department_id: int
    name: str
    course: int | None
    students_count: int | None
    is_active: bool


class SubgroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)  # Subgroup.name: String(64)


class SubgroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    group_id: int
    name: str


class StreamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    group_ids: list[int] = Field(default_factory=list)


class StreamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_active: bool
    group_ids: list[int] = Field(default_factory=list)


# ---------- Subjects / lesson types ----------
class SubjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    code: str = Field(min_length=1, max_length=32)
    short_name: str | None = Field(default=None, max_length=64)
    department_ids: list[int] = Field(default_factory=list)


class SubjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    short_name: str | None
    is_active: bool


class LessonTypeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    short_name: str | None = Field(default=None, max_length=32)


class LessonTypeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    short_name: str | None


# ---------- Buildings / rooms / times ----------
class BuildingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    code: str = Field(min_length=1, max_length=32)
    address: str | None = Field(default=None, max_length=255)


class BuildingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    address: str | None


class RoomCreate(BaseModel):
    building_id: int
    number: str = Field(min_length=1, max_length=64)
    capacity: int | None = Field(default=None, gt=0)
    room_type: str | None = Field(default=None, max_length=64)
    floor: int | None = None
    aliases: list[_ALIAS] = Field(default_factory=list)


class RoomRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    building_id: int
    number: str
    normalized: str
    capacity: int | None
    room_type: str | None
    floor: int | None
    is_active: bool
    aliases: list[str] = Field(default_factory=list)


PAIR_TIME_ORDER_MESSAGE = "Час завершення пари має бути пізнішим за початок"


class PairTimeCreate(BaseModel):
    number: int = Field(ge=1, le=20)
    starts_at: time
    ends_at: time
    label: str | None = Field(default=None, max_length=64)  # PairTime.label: String(64)

    @model_validator(mode="after")
    def _ends_after_start(self):
        if self.ends_at <= self.starts_at:
            raise ValueError(PAIR_TIME_ORDER_MESSAGE)
        return self


class PairTimeUpdate(BaseModel):
    # Порядок start/end перевіряє роут: після часткового PATCH схема бачить не всі поля.
    starts_at: time | None = None
    ends_at: time | None = None
    label: str | None = Field(default=None, max_length=64)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _no_null(cls, value):
        return not_null(value)


class PairTimeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    number: int
    starts_at: time
    ends_at: time
    label: str | None
