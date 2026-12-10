"""Одноразове наповнення БД під час старту контейнера.

Права, ролі й суперадмін синхронізуються завжди (ідемпотентно). Суперадмін
створюється лише якщо його ще немає: повторний старт не змінює його пароль.
Демо-дані створюються лише тоді, коли ввімкнено SEED_DEMO і в базі ще немає
жодної групи, тож рестарт контейнера не перезаписує зміни з інтерфейсу.
SEED_DEMO_REFRESH=1 разово перезаписує демо-розклад (для хостингу без консолі).
"""

from sqlalchemy import func, select

from app.core.config import settings, validate_production_settings
from app.core.database import SessionLocal
from app.models import Group
from scripts import seed, seed_demo


def main() -> None:
    validate_production_settings(settings)
    seed.main()

    if not settings.seed_demo:
        print("Demo data: SEED_DEMO вимкнено — демо-дані не створюються")
        return

    with SessionLocal() as db:
        groups = db.scalar(select(func.count()).select_from(Group)) or 0

    if groups == 0:
        print("Demo data: database is empty — seeding demo schedule…")
        seed_demo.main()
    elif settings.seed_demo_refresh:
        print(f"Demo data: SEED_DEMO_REFRESH=1 — refreshing demo schedule ({groups} groups)…")
        seed_demo.main()
    else:
        print(f"Demo data: {groups} groups already exist — skip seed_demo")


if __name__ == "__main__":
    main()
