import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings

# bcrypt (5.x) не приймає паролі довші за 72 байти, тому довжина в байтах UTF-8
# перевіряється в схемах (MIN/MAX нижче), а тут — лише захист від помилки.
MAX_PASSWORD_BYTES = 72
MIN_PASSWORD_CHARS = 8


def normalize_email(value: str) -> str:
    """Email зберігаємо й порівнюємо в нижньому регістрі без пробілів по краях."""
    return value.strip().lower()


def check_password_policy(password: str) -> str:
    """Політика нового пароля: мінімум символів і ліміт bcrypt у байтах.

    Кирилиця займає по 2 байти на символ, тому практичний максимум — 36 символів.
    Викликається зі схем; повертає пароль без змін або піднімає ValueError.
    """
    if len(password) < MIN_PASSWORD_CHARS:
        raise ValueError(f"Пароль має містити щонайменше {MIN_PASSWORD_CHARS} символів")
    try:
        size = len(password.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise ValueError("Пароль містить недопустимі символи") from exc
    if size > MAX_PASSWORD_BYTES:
        raise ValueError(
            f"Пароль задовгий: не більше {MAX_PASSWORD_BYTES} байтів у UTF-8 "
            "(для кирилиці — до 36 символів)"
        )
    return password


def hash_password(password: str) -> str:
    encoded = password.encode("utf-8")
    if len(encoded) > MAX_PASSWORD_BYTES:
        raise ValueError("Пароль задовгий для bcrypt")
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        encoded = password.encode("utf-8")
    except UnicodeEncodeError:
        return False
    # Занадто довгий пароль не може збігтися з жодним хешем; ранній вихід однаковий
    # для існуючого й неіснуючого email, тож часу відповіді це не розкриває.
    if len(encoded) > MAX_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(encoded, password_hash.encode())
    except ValueError:
        # Пошкоджений хеш у БД не має перетворюватись на 500.
        return False


# Хеш-заглушка для входу з неіснуючим email: bcrypt виконується з тією ж
# вартістю, що й для справжніх хешів, щоб час відповіді не видавав наявність акаунта.
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def verify_missing_user(password: str) -> None:
    """Виконує bcrypt-перевірку, результат якої завжди хибний (вирівнювання часу)."""
    verify_password(password, _DUMMY_PASSWORD_HASH)


def create_access_token(user_id: int, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        # "ver" порівнюється з User.token_version: після зміни пароля, ролей
        # чи деактивації старі токени перестають діяти.
        "ver": token_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_ttl_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> tuple[int, int] | None:
    """Повертає (user_id, token_version) або None. Токен без "ver" вважається версією 0."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id = int(payload["sub"])
        token_version = int(payload.get("ver", 0))
        return user_id, token_version
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        return None
