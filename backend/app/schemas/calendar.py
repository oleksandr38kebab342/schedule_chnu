from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import ExceptionKind, Parity
from app.schemas.common import not_null

SEMESTER_RANGE_MESSAGE = "Дата завершення семестру не може бути раніше дати початку"
EXCEPTION_RANGE_MESSAGE = "Кінцева дата винятку не може бути раніше початкової"


class AcademicYearCreate(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    starts_on: date
    ends_on: date


class AcademicYearRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    starts_on: date
    ends_on: date


class SemesterCreate(BaseModel):
    academic_year_id: int
    ordinal: int = Field(ge=1, le=2)
    name: str = Field(min_length=1, max_length=64)  # Semester.name: String(64)
    start_date: date
    end_date: date
    first_week_parity: Parity = Parity.ODD

    @model_validator(mode="after")
    def _end_not_before_start(self):
        if self.end_date < self.start_date:
            raise ValueError(SEMESTER_RANGE_MESSAGE)
        return self


class SemesterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    academic_year_id: int
    ordinal: int
    name: str
    start_date: date
    end_date: date
    first_week_parity: Parity


class SemesterUpdate(BaseModel):
    # Діапазон дат перевіряє роут: часткове оновлення бачить не обидві дати.
    name: str | None = Field(default=None, min_length=1, max_length=64)
    start_date: date | None = None
    end_date: date | None = None
    first_week_parity: Parity | None = None

    @field_validator("name", "start_date", "end_date", "first_week_parity")
    @classmethod
    def _no_null(cls, value):
        return not_null(value)


class AcademicWeekRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    semester_id: int
    number: int
    parity: Parity
    starts_on: date
    ends_on: date


class WeekForDateRead(BaseModel):
    number: int
    parity: Parity
    starts_on: date
    ends_on: date


class CalendarExceptionCreate(BaseModel):
    kind: ExceptionKind
    date_from: date
    date_to: date
    description: str | None = Field(default=None, max_length=255)  # CalendarException: String(255)

    @model_validator(mode="after")
    def _to_not_before_from(self):
        if self.date_to < self.date_from:
            raise ValueError(EXCEPTION_RANGE_MESSAGE)
        return self


class CalendarExceptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    semester_id: int
    kind: ExceptionKind
    date_from: date
    date_to: date
    description: str | None
