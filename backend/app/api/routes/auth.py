from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.routes.users import assignment_reads, scope_names
from app.core.database import get_db
from app.core.scope import user_level
from app.core.security import create_access_token, verify_missing_user, verify_password
from app.models import User
from app.schemas.auth import CurrentUser, LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    # Email уже нормалізовано схемою (strip + lower).
    user = db.scalar(select(User).where(User.email == payload.email))

    # Для неіснуючого email теж виконуємо bcrypt, інакше час відповіді видає,
    # які адреси зареєстровані. Відповідь 401 однакова в обох випадках.
    if user is None:
        verify_missing_user(payload.password)
        password_ok = False
    else:
        password_ok = verify_password(payload.password, user.password_hash)

    if not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Невірний email або пароль",
        )
    # Деактивацію повідомляємо лише після правильного пароля, щоб не було
    # окремої відповіді для тих, хто лише вгадує адресу.
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Користувача деактивовано",
        )

    return TokenResponse(access_token=create_access_token(user.id, user.token_version))


@router.get("/me", response_model=CurrentUser)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CurrentUser:
    return CurrentUser(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        roles=list(dict.fromkeys(user.role_codes)),
        permissions=sorted(user.permission_codes),
        assignments=assignment_reads(user, scope_names(db, [user])),
        level=user_level(user),
    )
