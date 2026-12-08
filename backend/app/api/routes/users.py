from collections.abc import Iterable
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core import permissions
from app.core.database import get_db
from app.core.scope import (
    ROLE_ALLOWED_SCOPES,
    SCOPE_DEPARTMENT,
    SCOPE_FACULTY,
    can_grant,
    can_manage_user,
    grantable_somewhere,
    role_level,
    user_level,
)
from app.core.security import hash_password, normalize_email
from app.models import Department, Faculty, Role, User, UserRole
from app.schemas.auth import RoleAssignmentRead
from app.schemas.users import RoleRead, UserCreate, UserRead, UserUpdate

router = APIRouter(tags=["users"])
manage = require_permission(permissions.USERS_MANAGE)

_SCOPE_LABELS = {SCOPE_FACULTY: "факультет", SCOPE_DEPARTMENT: "кафедра"}

# Запитана роль: (код ролі, scope_type, scope_id).
_Item = tuple[str, str | None, int | None]
_LinkKey = tuple[str, str | None, int | None]


@dataclass(frozen=True)
class _Grant:
    """Перевірена роль з областю, готова до запису в user_roles."""

    role: Role
    scope_type: str | None
    scope_id: int | None

    @property
    def key(self) -> _LinkKey:
        return (self.role.code, self.scope_type, self.scope_id)


def _link_key(link: UserRole) -> _LinkKey:
    return (link.role.code, link.scope_type, link.scope_id)


def scope_names(db: Session, users: Iterable[User]) -> dict[tuple[str, int], str]:
    """Назви факультетів і кафедр, на які посилаються призначення користувачів."""
    faculty_ids: set[int] = set()
    department_ids: set[int] = set()
    for user in users:
        for link in user.role_links:
            if link.scope_id is None:
                continue
            if link.scope_type == SCOPE_FACULTY:
                faculty_ids.add(link.scope_id)
            elif link.scope_type == SCOPE_DEPARTMENT:
                department_ids.add(link.scope_id)

    names: dict[tuple[str, int], str] = {}
    if faculty_ids:
        for f_id, name in db.execute(select(Faculty.id, Faculty.name).where(Faculty.id.in_(faculty_ids))):
            names[(SCOPE_FACULTY, f_id)] = name
    if department_ids:
        for d_id, name in db.execute(
            select(Department.id, Department.name).where(Department.id.in_(department_ids))
        ):
            names[(SCOPE_DEPARTMENT, d_id)] = name
    return names


def assignment_reads(user: User, names: dict[tuple[str, int], str]) -> list[RoleAssignmentRead]:
    reads = [
        RoleAssignmentRead(
            role=link.role.code,
            role_name=link.role.name,
            scope_type=link.scope_type,
            scope_id=link.scope_id,
            scope_name=names.get((link.scope_type, link.scope_id)) if link.scope_type else None,
        )
        for link in user.role_links
    ]
    return sorted(reads, key=lambda r: (r.role, r.scope_type or "", r.scope_id or 0))


def _to_read(user: User, names: dict[tuple[str, int], str], can_manage: bool) -> UserRead:
    codes = list(dict.fromkeys(user.role_codes))
    name_by_code = {link.role.code: link.role.name for link in user.role_links}
    return UserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        roles=codes,
        role_names=[name_by_code[code] for code in codes],
        assignments=assignment_reads(user, names),
        can_manage=can_manage,
    )


def _can_manage(db: Session, actor: User, target: User) -> bool:
    """Чи може actor редагувати target. Сам себе не редагує (ролі й деактивація — заборонені)."""
    return target.id != actor.id and can_manage_user(db, actor, target)


def _get_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Користувача не знайдено")
    return user


def _requested_items(payload: UserCreate | UserUpdate) -> list[_Item] | None:
    """Запитані призначення; застарілий roles → глобальні ролі. None — поля не передано."""
    if payload.assignments is not None:
        return [(a.role, a.scope_type, a.scope_id) for a in payload.assignments]
    if payload.roles is not None:
        return [(code, None, None) for code in payload.roles]
    return None


def _resolve_grants(db: Session, items: list[_Item]) -> list[_Grant]:
    """Перевіряє ролі та області (422) і прибирає дублікати з збереженням порядку."""
    codes = list(dict.fromkeys(code for code, _, _ in items))
    roles = {role.code: role for role in db.scalars(select(Role).where(Role.code.in_(codes)))}
    missing = sorted(set(codes) - set(roles))
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Ролі не існують: {missing}",
        )

    faculty_ids = {sid for _, st, sid in items if st == SCOPE_FACULTY}
    department_ids = {sid for _, st, sid in items if st == SCOPE_DEPARTMENT}
    existing_faculties = (
        set(db.scalars(select(Faculty.id).where(Faculty.id.in_(faculty_ids)))) if faculty_ids else set()
    )
    existing_departments = (
        set(db.scalars(select(Department.id).where(Department.id.in_(department_ids))))
        if department_ids
        else set()
    )

    grants: dict[_LinkKey, _Grant] = {}
    for code, scope_type, scope_id in items:
        role = roles[code]
        if scope_type not in ROLE_ALLOWED_SCOPES.get(code, set()):
            if scope_type is None:
                detail = f"Роль «{role.name}» не може бути глобальною: потрібна область"
            else:
                detail = f"Роль «{role.name}» не може мати область «{_SCOPE_LABELS[scope_type]}»"
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail)
        if scope_type == SCOPE_FACULTY and scope_id not in existing_faculties:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Факультет з id {scope_id} не знайдено",
            )
        if scope_type == SCOPE_DEPARTMENT and scope_id not in existing_departments:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Кафедру з id {scope_id} не знайдено",
            )
        grant = _Grant(role, scope_type, scope_id)
        grants.setdefault(grant.key, grant)
    return list(grants.values())


def _grant_denied(actor: User, grant: _Grant) -> HTTPException:
    name = grant.role.name
    if role_level(grant.role.code) >= user_level(actor):
        detail = f"Роль «{name}» вашого або вищого рівня: видати або зняти її може лише вищий рівень"
    elif grant.scope_type is None:
        detail = f"Роль «{name}» без області може видати лише адміністратор рівня університету"
    else:
        detail = f"Роль «{name}» з областю «{_SCOPE_LABELS[grant.scope_type]}» поза вашим керуванням"
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _ensure_grantable(db: Session, actor: User, grants: Iterable[_Grant]) -> None:
    for grant in grants:
        if not can_grant(db, actor, grant.role.code, grant.scope_type, grant.scope_id):
            raise _grant_denied(actor, grant)


def _ensure_can_manage(db: Session, actor: User, target: User) -> None:
    if not can_manage_user(db, actor, target):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Користувач поза вашою областю керування",
        )


def _active_super_admin_count(db: Session) -> int:
    """Кількість АКТИВНИХ користувачів із роллю суперадміністратора."""
    return db.scalar(
        select(func.count(func.distinct(User.id)))
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.code == permissions.SUPER_ADMIN, User.is_active.is_(True))
    ) or 0


def _is_active_super_admin(user: User) -> bool:
    return user.is_active and permissions.SUPER_ADMIN in user.role_codes


def _allowed_scopes(code: str) -> list[str | None]:
    allowed = ROLE_ALLOWED_SCOPES.get(code, set())
    return [scope for scope in (SCOPE_FACULTY, SCOPE_DEPARTMENT, None) if scope in allowed]


@router.get("/roles", response_model=list[RoleRead])
def list_roles(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
    _=Depends(manage),
) -> list[RoleRead]:
    return [
        RoleRead(
            code=role.code,
            name=role.name,
            level=role_level(role.code),
            allowed_scopes=_allowed_scopes(role.code),
            grantable=grantable_somewhere(current, role.code, ROLE_ALLOWED_SCOPES.get(role.code, set())),
        )
        for role in db.scalars(select(Role).order_by(Role.name))
    ]


@router.get("/users", response_model=list[UserRead])
def list_users(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
    _=Depends(manage),
) -> list[UserRead]:
    """Користувачі, яких поточний адміністратор може керувати, плюс він сам.

    Право керування рахуємо один раз на користувача: кожна перевірка спирається
    на дерево кафедр, що кешується на сесію, тож запитів до БД лишається стільки ж,
    незалежно від кількості користувачів.
    """
    visible: list[tuple[User, bool]] = []
    for user in db.scalars(select(User).order_by(User.full_name, User.email)).all():
        if user.id == current.id:
            visible.append((user, False))
        elif can_manage_user(db, current, user):
            visible.append((user, True))
    names = scope_names(db, [user for user, _ in visible])
    return [_to_read(user, names, can_manage) for user, can_manage in visible]


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
    _=Depends(manage),
) -> UserRead:
    email = normalize_email(payload.email)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Користувач з email {email} вже існує",
        )
    grants = _resolve_grants(db, _requested_items(payload) or [])
    _ensure_grantable(db, current, grants)

    user = User(
        email=email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        is_active=payload.is_active,
    )
    user.role_links = [
        UserRole(role_id=g.role.id, scope_type=g.scope_type, scope_id=g.scope_id) for g in grants
    ]
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Гонка з паралельним створенням того самого email: БД відхиляє дубль.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Користувач з email {email} вже існує",
        ) from None
    db.refresh(user)
    return _to_read(user, scope_names(db, [user]), _can_manage(db, current, user))


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
    _=Depends(manage),
) -> UserRead:
    user = _get_or_404(db, user_id)
    data = payload.model_dump(exclude_unset=True, exclude={"assignments", "roles"})
    password = data.pop("password", None)
    is_self = user.id == current.id

    current_keys = {_link_key(link) for link in user.role_links}
    items = _requested_items(payload)
    grants = _resolve_grants(db, items) if items is not None else None
    desired_keys = {g.key for g in grants} if grants is not None else current_keys
    roles_changed = desired_keys != current_keys

    if is_self:
        if data.get("is_active") is False:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Не можна деактивувати власний обліковий запис",
            )
        if roles_changed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Не можна змінювати власні ролі",
            )

    # Будь-яка зміна чужого облікового запису вимагає права керувати ним цілком
    # (навіть зміна імені чи email: інакше адмін факультету переназве чужого адміна).
    modifies_user = bool(data) or password is not None or roles_changed
    if modifies_user and not is_self:
        _ensure_can_manage(db, current, user)

    if grants is not None and roles_changed:
        added = [g for g in grants if g.key not in current_keys]
        removed = [
            _Grant(link.role, link.scope_type, link.scope_id)
            for link in user.role_links
            if _link_key(link) not in desired_keys
        ]
        _ensure_grantable(db, current, [*added, *removed])

    # Не можна позбавити останнього активного суперадміністратора.
    new_codes = {key[0] for key in desired_keys}
    new_is_active = data.get("is_active", user.is_active)
    losing_super = _is_active_super_admin(user) and (
        not new_is_active or permissions.SUPER_ADMIN not in new_codes
    )
    if losing_super and _active_super_admin_count(db) <= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Не можна позбавити останнього активного суперадміністратора",
        )

    if "email" in data:
        email = normalize_email(data["email"])
        if email != user.email and db.scalar(
            select(User.id).where(User.email == email, User.id != user.id)
        ) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Користувач з email {email} вже існує",
            )
        data["email"] = email

    try:
        if grants is not None and roles_changed:
            # Видаляємо старі лінки до вставки нових — унікальний індекс
            # (user_id, role_id, scope_type, scope_id) інакше спрацює.
            user.role_links = []
            db.flush()
            user.role_links = [
                UserRole(role_id=g.role.id, scope_type=g.scope_type, scope_id=g.scope_id)
                for g in grants
            ]

        for field, value in data.items():
            if field == "full_name":
                value = value.strip()
            setattr(user, field, value)

        if password is not None:
            user.password_hash = hash_password(password)

        # Зміна пароля, ролей або деактивація відкликає всі вже видані токени.
        if password is not None or roles_changed or data.get("is_active") is False:
            user.token_version += 1

        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Користувач з таким email вже існує",
        ) from None
    db.refresh(user)
    return _to_read(user, scope_names(db, [user]), _can_manage(db, current, user))


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
    _=Depends(manage),
) -> None:
    user = _get_or_404(db, user_id)
    if user.id == current.id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Не можна видалити власний обліковий запис",
        )
    _ensure_can_manage(db, current, user)
    if _is_active_super_admin(user) and _active_super_admin_count(db) <= 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Не можна видалити останнього суперадміністратора",
        )
    db.delete(user)
    db.commit()
