from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import not_null


class FacultyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    code: str = Field(min_length=1, max_length=32)
    short_name: str | None = Field(default=None, max_length=64)


class FacultyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    short_name: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None

    @field_validator("name", "is_active")
    @classmethod
    def _no_null(cls, value):
        return not_null(value)


class FacultyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    short_name: str | None
    is_active: bool


class DepartmentCreate(BaseModel):
    faculty_id: int
    name: str = Field(min_length=1, max_length=255)
    code: str = Field(min_length=1, max_length=32)
    short_name: str | None = Field(default=None, max_length=64)
    parent_id: int | None = None


class DepartmentUpdate(BaseModel):
    faculty_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    code: str | None = Field(default=None, min_length=1, max_length=32)
    short_name: str | None = Field(default=None, max_length=64)
    parent_id: int | None = None
    is_active: bool | None = None

    @field_validator("faculty_id", "name", "code", "is_active")
    @classmethod
    def _no_null(cls, value):
        return not_null(value)


class DepartmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    faculty_id: int
    name: str
    code: str
    short_name: str | None
    parent_id: int | None
    is_active: bool


class DeleteImpactRead(BaseModel):
    """Що буде видалено або відвʼязано при видаленні факультету чи кафедри.

    departments — рядки кафедр, що зникнуть (разом із самою кафедрою для кафедри,
    а для факультету — усі його кафедри), плюс прямі підкафедри, які лишаються,
    але відвʼязуються від батька; groups/subgroups — групи й підгрупи, що зникнуть;
    teachers — звʼязки викладач–кафедра, що зникнуть; lessons — заняття розкладу,
    звʼязані з цими групами (лише для підрахунку, видалення таких занять заблоковане);
    role_assignments — призначення ролей з областю на це підрозділ, які будуть знято
    (адміністратори втратять свою область).
    """

    departments: int
    groups: int
    subgroups: int
    teachers: int
    lessons: int
    role_assignments: int
