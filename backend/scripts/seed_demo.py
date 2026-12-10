"""Демонстраційний набір даних: факультет, кафедри, викладачі, групи, розклад.

Потрібен, щоб фронтенд і демо запускалися на осмислених даних, а не на
порожній базі. Запуск (після `python -m scripts.seed`):

    python -m scripts.seed_demo

Скрипт ідемпотентний: довідники оновлюються за натуральними ключами, а
заняття демонстраційного семестру перезаписуються. Навчальний рік рахується
від поточної дати, тому демо завжди показує «живий» семестр.
"""

import os
import sys
from datetime import date, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.config import PRODUCTION, settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    AcademicYear,
    Building,
    CalendarException,
    Department,
    ExceptionAction,
    ExceptionKind,
    Faculty,
    Group,
    LessonType,
    PairTime,
    Parity,
    Role,
    Room,
    RoomAlias,
    ScheduleEntry,
    ScheduleException,
    ScheduleGroup,
    ScheduleRoom,
    ScheduleStream,
    ScheduleSubgroup,
    ScheduleTeacher,
    Semester,
    Stream,
    StreamGroup,
    Subgroup,
    Subject,
    SubjectDepartment,
    Teacher,
    TeacherDepartment,
    User,
    UserRole,
    normalize_room_code,
)
from app.services import calendar as calendar_service

DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "demo12345")

PAIR_TIMES = [
    (1, time(8, 20), time(9, 40)),
    (2, time(9, 50), time(11, 10)),
    (3, time(11, 30), time(12, 50)),
    (4, time(13, 0), time(14, 20)),
    (5, time(14, 40), time(16, 0)),
    (6, time(16, 10), time(17, 30)),
    (7, time(17, 50), time(19, 10)),
    (8, time(19, 20), time(20, 40)),
]

LESSON_TYPES = [
    ("LEC", "Лекція", "Лк"),
    ("LAB", "Лабораторна", "Лб"),
    ("PRACT", "Практика", "Пр"),
    ("ELECT", "Факультатив", "Фк"),
]

SUBJECTS = [
    ("ASD", "Архітектура програмного забезпечення", "Архітектура ПЗ"),
    ("SEC", "Безпека програмних систем", "Безпека ПС"),
    ("DB", "Бази даних", "Бази даних"),
    ("ALG", "Алгоритми та структури даних", "Алгоритми"),
    ("WEB", "Веб-технології", "Веб-технології"),
    ("OS", "Операційні системи", "ОС"),
    ("DM", "Дискретна математика", "Дискретна мат."),
    ("ENG", "Англійська мова за професійним спрямуванням", "Англійська"),
    ("SPORT", "Військова підготовка / Спорт", "Спорт"),
    ("CRYPT", "Криптографія", "Криптографія"),
    ("NET", "Комп'ютерні мережі", "Комп'ютерні мережі"),
    ("MA", "Математичний аналіз", "Математичний аналіз"),
    ("PROG", "Програмування", "Програмування"),
    ("PROB", "Теорія ймовірностей", "Теорія ймовірностей"),
    ("PHYS", "Фізика", "Фізика"),
]

TEACHERS = [
    ("Мельник", "Василь", "Петрович", "проф. Мельник В. П.", "д-р техн. наук", "професор", "CS"),
    ("Коваленко", "Оксана", "Миколаївна", "доц. Коваленко О. М.", "канд. техн. наук", "доцент", "CS"),
    ("Ткаченко", "Андрій", "Ігорович", "доц. Ткаченко А. І.", "канд. техн. наук", "доцент", "SE"),
    ("Сидоренко", "Ірина", "Василівна", "ст. викл. Сидоренко І. В.", None, "старший викладач", "SE"),
    ("Бондар", "Петро", "Олексійович", "асист. Бондар П. О.", None, "асистент", "CS"),
    ("Гриценко", "Наталія", "Степанівна", "доц. Гриценко Н. С.", "канд. філол. наук", "доцент", "LANG"),
    ("Левчук", "Сергій", "Вікторович", "ст. викл. Левчук С. В.", None, "старший викладач", "PE"),
    # Викладачі з фото тестового розкладу.
    ("Шпатар", "Петро", "Миколайович", "доц. Шпатар П. М.", "канд. техн. наук", "доцент", "CS"),
    ("Костюк", "Володимир", "Васильович", "проф. Костюк В. В.", "д-р техн. наук", "професор", "CS"),
    ("Мартинюк", "Оксана", "Степанівна", "доц. Мартинюк О. С.", "канд. фіз.-мат. наук", "доцент", "SE"),
    # Другий факультет і підкафедра — для перевірки областей адміністраторів.
    ("Романюк", "Тарас", "Іванович", "проф. Романюк Т. І.", "д-р фіз.-мат. наук", "професор", "PHYS"),
    ("Олійник", "Галина", "Романівна", "доц. Олійник Г. Р.", "канд. техн. наук", "доцент", "AI"),
]

# (код, назва, скорочено)
FACULTIES = [
    ("FMI", "Факультет математики та інформатики", "ФМІ"),
    ("FTF", "Фізико-технічний факультет", "ФТФ"),
]

# (код, назва, скорочено, факультет, батьківська кафедра)
DEPARTMENTS = [
    ("CS", "Кафедра комп'ютерних наук", "Комп'ютерних наук", "FMI", None),
    ("SE", "Кафедра програмного забезпечення комп'ютерних систем", "Програмного забезпечення", "FMI", None),
    ("LANG", "Кафедра іноземних мов для природничих факультетів", "Іноземних мов", "FMI", None),
    ("PE", "Кафедра фізичного виховання", "Фізичного виховання", "FMI", None),
    # Підкафедра: адміністратор кафедри CS бачить і її, адміністратор AI — лише її.
    ("AI", "Лабораторія штучного інтелекту", "Лаб. ШІ", "FMI", "CS"),
    ("PHYS", "Кафедра загальної фізики", "Загальної фізики", "FTF", None),
]

# Потоки: назва → групи.
STREAMS = {
    "КН-3": ["КН-321", "КН-322", "КН-323"],
    "КН-1": ["121", "122", "125", "126"],
    "ФЗ-1": ["ФЗ-121", "ФЗ-122"],
}

BUILDINGS = [
    ("A", "Головний корпус", "вул. Коцюбинського, 2"),
    ("B", "Корпус 5", "вул. Університетська, 28"),
    ("S", "Спорткомплекс", "вул. Небесної Сотні, 7"),
    ("9", "Корпус 9", "вул. Університетська, 28"),
]

# (корпус, номер, тип, поверх, місткість, синоніми)
ROOMS = [
    ("A", "А.402", "Лекційна", 4, 120, ["А402", "А-402"]),
    ("A", "А.203А", "Семінарська", 2, 40, ["А203А", "А-203А"]),
    ("B", "Б.215", "Комп'ютерний клас", 2, 24, ["Б215", "Б-215"]),
    ("B", "Б.101", "Лекційна", 1, 90, ["Б101"]),
    ("B", "Б.304", "Комп'ютерний клас", 3, 20, ["Б304"]),
    ("S", "Зал № 2", "Спортивна зала", 1, 60, ["Зал 2", "зал№2"]),
    ("9", "9.410", "Лекційна", 4, 80, ["9-410", "а.9.410"]),
    ("9", "9.312", "Семінарська", 3, 40, ["9-312"]),
    ("9", "9.310", "Семінарська", 3, 40, ["9-310"]),
]

GROUPS = [
    ("КН-321", "CS", 3, 26),
    ("КН-322", "CS", 3, 24),
    ("КН-323", "CS", 3, 25),
    ("ПЗ-321", "SE", 3, 22),
    ("КН-421", "CS", 4, 19),
    # Групи з фото тестового розкладу (1 курс).
    ("121", "CS", 1, 25),
    ("122", "CS", 1, 24),
    ("125", "CS", 1, 26),
    ("126", "CS", 1, 23),
    ("ШІ-41", "AI", 4, 15),
    ("ФЗ-121", "PHYS", 1, 20),
    ("ФЗ-122", "PHYS", 1, 18),
]

# Розклад групи КН-321 та потоку КН-3 на тиждень.
# (день, пара, парність, дисципліна, тип, викладач, аудиторія, аудиторія-слухачі)
LESSONS = [
    # Понеділок
    (1, 1, "ODD", "ALG", "PRACT", "Ткаченко", "Б.101", {"groups": ["КН-321"]}),
    (1, 2, "BOTH", "DB", "LEC", "Сидоренко", "А.402", {"streams": ["КН-3"]}),
    (1, 3, "ODD", "DB", "LAB", "Бондар", "Б.215", {"subgroups": [("КН-321", "1")]}),
    (1, 3, "EVEN", "DB", "LAB", "Бондар", "Б.215", {"subgroups": [("КН-321", "2")]}),
    (1, 5, "BOTH", "ALG", "PRACT", "Ткаченко", "Б.101", {"groups": ["КН-321"]}),
    # Вівторок
    (2, 2, "BOTH", "OS", "LEC", "Коваленко", "А.402", {"streams": ["КН-3"]}),
    (2, 3, "BOTH", "ENG", "PRACT", "Гриценко", "А.203А", {"subgroups": [("КН-321", "1")]}),
    (2, 4, "BOTH", "ENG", "PRACT", "Гриценко", "А.203А", {"subgroups": [("КН-321", "2")]}),
    (2, 5, "BOTH", "ASD", "PRACT", "Мельник", "А.402", {"streams": ["КН-3"]}),
    # Середа — день з референсного макета
    (3, 1, "BOTH", "ASD", "LEC", "Мельник", "А.402", {"streams": ["КН-3"]}),
    (3, 2, "BOTH", "ASD", "LEC", "Мельник", "А.402", {"streams": ["КН-3"]}),
    (3, 3, "ODD", "SEC", "LAB", "Ткаченко", "Б.215", {"subgroups": [("КН-321", "1")]}),
    (3, 3, "EVEN", "SEC", "LAB", "Ткаченко", "Б.215", {"subgroups": [("КН-321", "2")]}),
    (3, 4, "BOTH", "SPORT", "ELECT", "Левчук", "Зал № 2", {"groups": ["КН-321"]}),
    # Четвер
    (4, 1, "BOTH", "WEB", "LEC", "Коваленко", "А.402", {"streams": ["КН-3"]}),
    (4, 2, "ODD", "WEB", "LAB", "Бондар", "Б.304", {"subgroups": [("КН-321", "1")]}),
    (4, 2, "EVEN", "WEB", "LAB", "Бондар", "Б.304", {"subgroups": [("КН-321", "2")]}),
    (4, 3, "BOTH", "DM", "PRACT", "Сидоренко", "А.203А", {"groups": ["КН-321"]}),
    (4, 6, "BOTH", "SEC", "PRACT", "Коваленко", "А.203А", {"groups": ["КН-321"]}),
    # П'ятниця
    (5, 2, "BOTH", "SEC", "LEC", "Мельник", "А.402", {"streams": ["КН-3"]}),
    (5, 3, "ODD", "ALG", "PRACT", "Ткаченко", "Б.101", {"groups": ["КН-321"]}),
    (5, 7, "BOTH", "WEB", "PRACT", "Бондар", "Б.304", {"groups": ["КН-321"]}),
    # Сусідні групи, щоб аудиторії й викладачі були зайняті не лише в КН-321
    (1, 1, "BOTH", "OS", "PRACT", "Коваленко", "Б.304", {"groups": ["КН-421"]}),
    (2, 1, "BOTH", "WEB", "PRACT", "Бондар", "Б.101", {"groups": ["ПЗ-321"]}),
    (4, 4, "BOTH", "DB", "PRACT", "Сидоренко", "Б.101", {"groups": ["КН-322"]}),
    # Тестовий тиждень для групи 121 за мотивами фото: предмети, викладачі
    # й аудиторії зі сканованого аркуша (точна прив'язка до днів у фото
    # відсутня — ліва частина таблиці обрізана).
    (1, 1, "BOTH", "CRYPT", "LEC", "Шпатар", "9.410", {"groups": ["121"]}),
    (1, 2, "BOTH", "MA", "PRACT", "Мартинюк", "А.203А", {"groups": ["121"]}),
    (1, 3, "BOTH", "PROG", "LAB", "Шпатар", "Б.304", {"groups": ["121"]}),
    (2, 1, "BOTH", "NET", "LEC", "Костюк", "А.402", {"groups": ["121"]}),
    (2, 3, "BOTH", "PROG", "PRACT", "Шпатар", "Б.215", {"groups": ["121"]}),
    (3, 2, "BOTH", "DB", "LEC", "Сидоренко", "А.203А", {"groups": ["121"]}),
    (3, 4, "BOTH", "ENG", "PRACT", "Гриценко", "А.203А", {"groups": ["121"]}),
    (4, 1, "BOTH", "CRYPT", "LAB", "Шпатар", "9.410", {"groups": ["121"]}),
    (4, 3, "BOTH", "SEC", "LEC", "Мельник", "А.402", {"groups": ["121"]}),
    (5, 1, "BOTH", "MA", "LEC", "Мартинюк", "А.402", {"groups": ["121"]}),
    (5, 3, "BOTH", "WEB", "PRACT", "Бондар", "Б.304", {"groups": ["121"]}),
    # Кілька пар для сусідніх груп зі сканованого аркуша, щоб у виборі груп
    # були не лише порожні картки.
    (1, 1, "BOTH", "MA", "LEC", "Мартинюк", "А.402", {"groups": ["122"]}),
    (3, 3, "BOTH", "NET", "LEC", "Костюк", "А.402", {"groups": ["122"]}),
    (5, 2, "BOTH", "CRYPT", "PRACT", "Шпатар", "9.410", {"groups": ["122"]}),
    (2, 2, "BOTH", "PROG", "LEC", "Шпатар", "А.203А", {"groups": ["125"]}),
    (4, 2, "BOTH", "NET", "LAB", "Костюк", "9.310", {"groups": ["125"]}),
    (5, 4, "BOTH", "DB", "PRACT", "Сидоренко", "А.203А", {"groups": ["125"]}),
    (1, 4, "BOTH", "PROG", "PRACT", "Шпатар", "Б.215", {"groups": ["126"]}),
    (3, 1, "BOTH", "CRYPT", "LEC", "Шпатар", "9.410", {"groups": ["126"]}),
    (4, 4, "BOTH", "MA", "PRACT", "Мартинюк", "А.203А", {"groups": ["126"]}),
    # Потокова лекція для всього 1 курсу — в Excel об'єднується по горизонталі.
    (3, 5, "BOTH", "PHYS", "LEC", "Костюк", "А.402", {"streams": ["КН-1"]}),
    # Різні пари на непарному й парному тижні (дві клітинки в Excel).
    (2, 4, "ODD", "ALG", "LAB", "Бондар", "Б.215", {"groups": ["121"]}),
    (2, 4, "EVEN", "OS", "LAB", "Коваленко", "Б.215", {"groups": ["121"]}),
    # Пара лише на непарному тижні — нижня клітинка порожня.
    (5, 4, "ODD", "PHYS", "PRACT", "Мартинюк", "9.312", {"groups": ["121"]}),
    # Лабораторна по підгрупах, що чергуються тижнями.
    (4, 5, "ODD", "PROG", "LAB", "Шпатар", "Б.304", {"subgroups": [("122", "1")]}),
    (4, 5, "EVEN", "PROG", "LAB", "Шпатар", "Б.304", {"subgroups": [("122", "2")]}),
    # Підкафедра (Лабораторія ШІ).
    (2, 6, "BOTH", "ALG", "LEC", "Олійник", "Б.101", {"groups": ["ШІ-41"]}),
    (4, 7, "ODD", "PROB", "PRACT", "Олійник", "9.310", {"groups": ["ШІ-41"]}),
    # Фізико-технічний факультет.
    (1, 2, "BOTH", "PHYS", "LEC", "Романюк", "9.410", {"streams": ["ФЗ-1"]}),
    (1, 3, "ODD", "PHYS", "LAB", "Романюк", "9.312", {"groups": ["ФЗ-121"]}),
    (1, 3, "EVEN", "PHYS", "LAB", "Романюк", "9.312", {"groups": ["ФЗ-122"]}),
    (2, 2, "BOTH", "MA", "PRACT", "Мартинюк", "9.312", {"groups": ["ФЗ-121"]}),
    (2, 2, "BOTH", "PROB", "PRACT", "Олійник", "9.310", {"groups": ["ФЗ-122"]}),
    (3, 1, "BOTH", "PROB", "LEC", "Олійник", "9.310", {"streams": ["ФЗ-1"]}),
    (4, 3, "BOTH", "ENG", "PRACT", "Гриценко", "9.310", {"streams": ["ФЗ-1"]}),
]

# Автозаповнення: щоб у будь-якої групи був повний тиждень для демонстрації.
# Навчальний план: (дисципліна, тип, викладачі, які можуть її вести).
_PLAN_SENIOR = [
    ("ASD", "LEC", ["Мельник", "Костюк"]),
    ("DB", "LAB", ["Сидоренко", "Бондар"]),
    ("SEC", "PRACT", ["Коваленко", "Ткаченко"]),
    ("WEB", "LAB", ["Бондар", "Шпатар"]),
    ("OS", "LEC", ["Коваленко", "Костюк"]),
    ("NET", "PRACT", ["Костюк", "Ткаченко"]),
    ("ENG", "PRACT", ["Гриценко"]),
    ("CRYPT", "LEC", ["Шпатар", "Мельник"]),
    ("ALG", "PRACT", ["Ткаченко", "Олійник"]),
    ("PROB", "PRACT", ["Олійник", "Мартинюк"]),
]
_PLAN_FIRST = [
    ("MA", "LEC", ["Мартинюк"]),
    ("PROG", "LAB", ["Шпатар", "Бондар"]),
    ("DM", "PRACT", ["Сидоренко", "Мартинюк"]),
    ("ENG", "PRACT", ["Гриценко"]),
    ("PHYS", "LEC", ["Костюк", "Романюк"]),
    ("ALG", "PRACT", ["Ткаченко", "Бондар"]),
    ("SPORT", "ELECT", ["Левчук"]),
]
_PLAN_PHYS = [
    ("PHYS", "LAB", ["Романюк"]),
    ("MA", "LEC", ["Мартинюк"]),
    ("PROG", "PRACT", ["Шпатар", "Олійник"]),
    ("ENG", "PRACT", ["Гриценко"]),
    ("PROB", "LEC", ["Олійник"]),
    ("SPORT", "ELECT", ["Левчук"]),
]
FILL_PLAN = {
    "КН-322": _PLAN_SENIOR, "КН-323": _PLAN_SENIOR, "ПЗ-321": _PLAN_SENIOR,
    "КН-421": _PLAN_SENIOR, "ШІ-41": _PLAN_SENIOR,
    "121": _PLAN_FIRST, "122": _PLAN_FIRST, "125": _PLAN_FIRST, "126": _PLAN_FIRST,
    "ФЗ-121": _PLAN_PHYS, "ФЗ-122": _PLAN_PHYS,
}
# Аудиторії за типом заняття (у порядку переваги).
FILL_ROOMS = {
    "LEC": ["А.402", "Б.101", "9.410"],
    "LAB": ["Б.215", "Б.304"],
    "PRACT": ["А.203А", "9.312", "9.310", "Б.101"],
    "ELECT": ["Зал № 2"],
}
# Скільки пар на день (Пн–Пт); зсувається для кожної групи, щоб тижні різнились.
FILL_DAY_LOAD = [3, 4, 3, 2, 3]
# Слоти, куди сид змін переносить або додає пари: (день, пара) → викладачі й аудиторії.
FILL_RESERVED = {
    (5, 5): {"Коваленко", "А.203А"},
    (2, 6): {"Ткаченко", "А.402"},
    (3, 3): {"Коваленко"},
}


def _expand_groups(audience: dict) -> set[str]:
    names = set(audience.get("groups", []))
    names.update(group for group, _ in audience.get("subgroups", []))
    for stream in audience.get("streams", []):
        names.update(STREAMS[stream])
    return names


def filler_lessons() -> list[tuple]:
    """Генерує пари для груп із FILL_PLAN без конфліктів груп, викладачів і аудиторій."""
    busy: set[tuple] = set()

    def parities(parity: str) -> tuple[str, ...]:
        return ("ODD", "EVEN") if parity == "BOTH" else (parity,)

    for day, pair, parity, _s, _t, teacher, room, audience in LESSONS:
        for p in parities(parity):
            busy.add(("t", teacher, day, pair, p))
            busy.add(("r", room, day, pair, p))
            for group in _expand_groups(audience):
                busy.add(("g", group, day, pair, p))
    for (day, pair), names in FILL_RESERVED.items():
        for name in names:
            for p in ("ODD", "EVEN"):
                busy.add(("t", name, day, pair, p))
                busy.add(("r", name, day, pair, p))

    def free(kind: str, name: str, day: int, pair: int) -> bool:
        return all((kind, name, day, pair, p) not in busy for p in ("ODD", "EVEN"))

    result: list[tuple] = []
    for index, (group, plan) in enumerate(FILL_PLAN.items()):
        cursor = index * 3
        for day in range(1, 6):
            target = FILL_DAY_LOAD[(day - 1 + index) % 5]
            have = sum(1 for pair in range(1, 8) if not free("g", group, day, pair))
            first_pair = 1 + (index + day) % 2
            for pair in range(first_pair, 7):
                if have >= target:
                    break
                if not free("g", group, day, pair):
                    continue
                for shift in range(len(plan)):
                    subject, kind, teachers = plan[(cursor + shift) % len(plan)]
                    teacher = next((t for t in teachers if free("t", t, day, pair)), None)
                    room = next((r for r in FILL_ROOMS[kind] if free("r", r, day, pair)), None)
                    if teacher and room:
                        break
                else:
                    continue
                cursor += shift + 1
                for p in ("ODD", "EVEN"):
                    busy.update({("t", teacher, day, pair, p), ("r", room, day, pair, p),
                                 ("g", group, day, pair, p)})
                result.append((day, pair, "BOTH", subject, kind, teacher, room, {"groups": [group]}))
                have += 1
    return result

# (email, ім'я, роль, тип області, код факультету/кафедри) — ієрархія адміністраторів.
DEMO_USERS = [
    ("chief@chnu.edu.ua", "Головний Адміністратор", perm.CHIEF_ADMIN, None, None),
    ("fmi.admin@chnu.edu.ua", "Адмін ФМІ", perm.FACULTY_ADMIN, "faculty", "FMI"),
    ("ftf.admin@chnu.edu.ua", "Адмін ФТФ", perm.FACULTY_ADMIN, "faculty", "FTF"),
    ("cs.admin@chnu.edu.ua", "Адмін кафедри КН", perm.DEPARTMENT_ADMIN, "department", "CS"),
    ("ai.admin@chnu.edu.ua", "Адмін лабораторії ШІ", perm.DEPARTMENT_ADMIN, "department", "AI"),
    ("dispatcher@chnu.edu.ua", "Марина Диспетчер", perm.DISPATCHER, None, None),
    ("ftf.dispatcher@chnu.edu.ua", "Диспетчер ФТФ", perm.DISPATCHER, "faculty", "FTF"),
    ("teacher@chnu.edu.ua", "Олег Викладач", perm.TEACHER, None, None),
]


def academic_year_bounds(today: date) -> tuple[str, date, date]:
    """Навчальний рік, у якому ми зараз: з 1 липня починається наступний."""
    start_year = today.year if today.month >= 7 else today.year - 1
    return (
        f"{start_year}/{start_year + 1}",
        date(start_year, 9, 1),
        date(start_year + 1, 6, 30),
    )


def semester_bounds(today: date, start_year: int) -> tuple[int, str, date, date]:
    """Семестр для поточної дати; поза навчанням — найближчий майбутній."""
    first = (1, "I семестр", date(start_year, 9, 1), date(start_year + 1, 1, 10))
    second = (2, "II семестр", date(start_year + 1, 2, 1), date(start_year + 1, 6, 20))
    if first[2] <= today <= first[3]:
        return first
    if second[2] <= today <= second[3]:
        return second
    return first if today < first[2] else second


def get_or_create(db: Session, model, defaults: dict | None = None, **filters):
    stmt = select(model)
    for field, value in filters.items():
        stmt = stmt.where(getattr(model, field) == value)
    obj = db.scalar(stmt)
    if obj is None:
        obj = model(**filters, **(defaults or {}))
        db.add(obj)
        db.flush()
    elif defaults:
        for field, value in defaults.items():
            setattr(obj, field, value)
    return obj


def seed_reference(db: Session) -> dict:
    faculties = {
        code: get_or_create(db, Faculty, {"name": name, "short_name": short}, code=code)
        for code, name, short in FACULTIES
    }
    faculty = faculties["FMI"]

    departments: dict[str, Department] = {}
    for code, name, short, faculty_code, parent_code in DEPARTMENTS:
        departments[code] = get_or_create(
            db,
            Department,
            {
                "name": name,
                "short_name": short,
                "faculty_id": faculties[faculty_code].id,
                "parent_id": departments[parent_code].id if parent_code else None,
            },
            code=code,
        )

    teachers: dict[str, Teacher] = {}
    for last, first, middle, short, degree, position, dept_code in TEACHERS:
        teacher = db.scalar(
            select(Teacher).where(Teacher.last_name == last, Teacher.first_name == first)
        )
        if teacher is None:
            teacher = Teacher(last_name=last, first_name=first)
            db.add(teacher)
        teacher.middle_name = middle
        teacher.short_name = short
        teacher.degree = degree
        teacher.position = position
        db.flush()
        department = departments[dept_code]
        if not any(l.department_id == department.id for l in teacher.department_links):
            db.add(
                TeacherDepartment(
                    teacher_id=teacher.id, department_id=department.id, is_primary=True
                )
            )
        teachers[last] = teacher

    lesson_types = {
        code: get_or_create(db, LessonType, {"name": name, "short_name": short}, code=code)
        for code, name, short in LESSON_TYPES
    }

    subjects: dict[str, Subject] = {}
    for code, name, short in SUBJECTS:
        subject = get_or_create(db, Subject, {"name": name, "short_name": short}, code=code)
        if not subject.department_links:
            db.add(SubjectDepartment(subject_id=subject.id, department_id=departments["CS"].id))
        subjects[code] = subject

    buildings = {
        code: get_or_create(db, Building, {"name": name, "address": address}, code=code)
        for code, name, address in BUILDINGS
    }

    rooms: dict[str, Room] = {}
    for building_code, number, room_type, floor, capacity, aliases in ROOMS:
        building = buildings[building_code]
        room = db.scalar(
            select(Room).where(
                Room.building_id == building.id, Room.normalized == normalize_room_code(number)
            )
        )
        if room is None:
            room = Room(
                building_id=building.id, number=number, normalized=normalize_room_code(number)
            )
            db.add(room)
        room.room_type = room_type
        room.floor = floor
        room.capacity = capacity
        db.flush()
        known = {a.normalized for a in room.aliases}
        for alias in aliases:
            if normalize_room_code(alias) not in known:
                db.add(
                    RoomAlias(room_id=room.id, alias=alias, normalized=normalize_room_code(alias))
                )
        rooms[number] = room

    pairs = {
        number: get_or_create(db, PairTime, {"starts_at": starts, "ends_at": ends}, number=number)
        for number, starts, ends in PAIR_TIMES
    }

    groups: dict[str, Group] = {}
    subgroups: dict[tuple[str, str], Subgroup] = {}
    for name, dept_code, course, students in GROUPS:
        group = get_or_create(
            db,
            Group,
            {"department_id": departments[dept_code].id, "course": course, "students_count": students},
            name=name,
        )
        groups[name] = group
        for sub_name in ("1", "2"):
            subgroups[(name, sub_name)] = get_or_create(
                db, Subgroup, None, group_id=group.id, name=sub_name
            )

    streams: dict[str, Stream] = {}
    for stream_name, members in STREAMS.items():
        stream = get_or_create(db, Stream, None, name=stream_name)
        for group_name in members:
            get_or_create(
                db, StreamGroup, None, stream_id=stream.id, group_id=groups[group_name].id
            )
        streams[stream_name] = stream

    db.commit()
    return {
        "faculty": faculty,
        "faculties": faculties,
        "departments": departments,
        "teachers": teachers,
        "lesson_types": lesson_types,
        "subjects": subjects,
        "rooms": rooms,
        "pairs": pairs,
        "groups": groups,
        "subgroups": subgroups,
        "streams": streams,
    }


def seed_calendar(db: Session, today: date) -> Semester:
    name, year_start, year_end = academic_year_bounds(today)
    year = get_or_create(db, AcademicYear, {"starts_on": year_start, "ends_on": year_end}, name=name)

    ordinal, sem_name, start, end = semester_bounds(today, year_start.year)
    semester = get_or_create(
        db,
        Semester,
        {
            "name": sem_name,
            "start_date": start,
            "end_date": end,
            "first_week_parity": Parity.ODD,
        },
        academic_year_id=year.id,
        ordinal=ordinal,
    )
    db.flush()

    # Тижні перегенеровуємо: межі семестру могли змінитися.
    for week in list(semester.weeks):
        db.delete(week)
    db.flush()
    db.add_all(calendar_service.generate_weeks(semester))
    db.commit()
    return semester


def seed_schedule(db: Session, ref: dict, semester: Semester) -> tuple[int, dict]:
    """Перезаписує заняття демонстраційного семестру."""
    for entry in db.scalars(
        select(ScheduleEntry).where(ScheduleEntry.semester_id == semester.id)
    ):
        db.delete(entry)
    db.flush()

    created: dict[tuple, ScheduleEntry] = {}
    for day, pair, parity, subject_code, type_code, teacher_last, room_number, audience in [
        *LESSONS,
        *filler_lessons(),
    ]:
        entry = ScheduleEntry(
            semester_id=semester.id,
            subject_id=ref["subjects"][subject_code].id,
            lesson_type_id=ref["lesson_types"][type_code].id,
            pair_time_id=ref["pairs"][pair].id,
            day_of_week=day,
            week_parity=Parity(parity),
        )
        entry.teachers = [ScheduleTeacher(teacher_id=ref["teachers"][teacher_last].id)]
        entry.rooms = [ScheduleRoom(room_id=ref["rooms"][room_number].id)]
        entry.groups = [
            ScheduleGroup(group_id=ref["groups"][name].id) for name in audience.get("groups", [])
        ]
        entry.subgroups = [
            ScheduleSubgroup(subgroup_id=ref["subgroups"][key].id)
            for key in audience.get("subgroups", [])
        ]
        entry.streams = [
            ScheduleStream(stream_id=ref["streams"][name].id) for name in audience.get("streams", [])
        ]
        db.add(entry)
        db.flush()
        created.setdefault((day, pair, parity, subject_code), entry)

    db.commit()
    return len(created), created


def _next_weekday(start: date, weekday: int) -> date:
    """Найближча дата з потрібним днем тижня (1=Пн), починаючи зі start."""
    delta = (weekday - start.isoweekday()) % 7
    return start + timedelta(days=delta)


def seed_changes(
    db: Session, ref: dict, semester: Semester, entries: dict, today: date
) -> int:
    """Заміна, скасування і перенесення — щоб у демо було видно всі статуси."""
    anchor = max(today, semester.start_date)
    if anchor > semester.end_date:
        return 0

    tuesday = _next_weekday(anchor, 2)
    wednesday = _next_weekday(anchor, 3)
    thursday = _next_weekday(anchor, 4)
    friday = _next_weekday(anchor, 5)
    saturday = thursday + timedelta(days=2)
    if max(tuesday, wednesday, friday) > semester.end_date:
        return 0

    week = calendar_service.week_for_date(semester, wednesday)
    parity = week.parity.value if week else "ODD"

    planned: list[ScheduleException] = []
    lab = entries.get((3, 3, parity, "SEC"))
    if lab is not None:
        planned.append(
            ScheduleException(
                entry_id=lab.id,
                action=ExceptionAction.REPLACE,
                on_date=wednesday,
                new_teacher_id=ref["teachers"]["Коваленко"].id,
                reason="Основний викладач у відрядженні",
            )
        )

    moved = entries.get((4, 3, "BOTH", "DM"))
    if moved is not None and saturday <= semester.end_date:
        planned.append(
            ScheduleException(
                entry_id=moved.id,
                action=ExceptionAction.MOVE,
                on_date=thursday,
                new_date=saturday,
                new_pair_time_id=ref["pairs"][2].id,
                reason="Перенесення на робочу суботу",
            )
        )
        get_or_create(
            db,
            CalendarException,
            {"description": "Робоча субота (відпрацювання)"},
            semester_id=semester.id,
            kind=ExceptionKind.WORKING_DAY,
            date_from=saturday,
            date_to=saturday,
        )

    cancelled = entries.get((5, 2, "BOTH", "SEC"))
    if cancelled is not None:
        planned.append(
            ScheduleException(
                entry_id=cancelled.id,
                action=ExceptionAction.CANCEL,
                on_date=friday,
                reason="Науковий семінар кафедри",
            )
        )

    # Додаткова пара (ADD): консультація перед модулем на вільну пару.
    extra = entries.get((4, 6, "BOTH", "SEC"))
    if extra is not None:
        planned.append(
            ScheduleException(
                entry_id=extra.id,
                action=ExceptionAction.ADD,
                on_date=friday,
                new_pair_time_id=ref["pairs"][5].id,
                reason="Консультація перед модульною контрольною",
            )
        )

    # Перенесення з передачею іншому викладачеві (MOVE + new_teacher_id).
    handed = entries.get((2, 5, "BOTH", "ASD"))
    if handed is not None:
        planned.append(
            ScheduleException(
                entry_id=handed.id,
                action=ExceptionAction.MOVE,
                on_date=tuesday,
                new_pair_time_id=ref["pairs"][6].id,
                new_teacher_id=ref["teachers"]["Ткаченко"].id,
                reason="Основний викладач на конференції",
            )
        )

    for exception in planned:
        exists = db.scalar(
            select(ScheduleException).where(
                ScheduleException.entry_id == exception.entry_id,
                ScheduleException.on_date == exception.on_date,
                ScheduleException.action == exception.action,
            )
        )
        if exists is None:
            db.add(exception)

    # Державне свято в межах семестру — день без занять.
    holiday = date(semester.start_date.year, 10, 14)
    if semester.start_date <= holiday <= semester.end_date:
        get_or_create(
            db,
            CalendarException,
            {"description": "День захисників і захисниць України"},
            semester_id=semester.id,
            kind=ExceptionKind.HOLIDAY,
            date_from=holiday,
            date_to=holiday,
        )

    db.commit()
    return len(planned)


def seed_users(db: Session, ref: dict) -> list[str]:
    roles = {r.code: r for r in db.scalars(select(Role))}
    created: list[str] = []
    for email, full_name, role_code, scope_type, scope_code in DEMO_USERS:
        scope_id = None
        if scope_type == "faculty":
            scope_id = ref["faculties"][scope_code].id
        elif scope_type == "department":
            scope_id = ref["departments"][scope_code].id
        role = roles.get(role_code)
        if role is None:
            continue
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(DEMO_PASSWORD),
                is_active=True,
            )
            db.add(user)
            db.flush()
            db.add(
                UserRole(user_id=user.id, role_id=role.id, scope_type=scope_type, scope_id=scope_id)
            )
            created.append(email)
    db.commit()
    return created


def main() -> None:
    # Консоль Windows стартує в cp1252 і падає на кириличному виводі.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # Демо-користувачі з відомим паролем не потрапляють у production ні автоматично, ні вручну.
    if settings.environment.strip().lower() == PRODUCTION:
        sys.exit("seed_demo заборонено при ENVIRONMENT=production")
    today = date.today()

    with SessionLocal() as db:
        ref = seed_reference(db)
        semester = seed_calendar(db, today)
        lessons, entries = seed_schedule(db, ref, semester)
        changes = seed_changes(db, ref, semester, entries, today)
        users = seed_users(db, ref)

    print(f"Семестр: {semester.name} ({semester.start_date} — {semester.end_date})")
    print(f"Груп: {len(GROUPS)}, викладачів: {len(TEACHERS)}, занять: {lessons}")
    print(f"Точкових змін (заміна/перенесення/скасування): {changes}")
    if users:
        print("Демо-користувачі (пароль DEMO_PASSWORD, типово demo12345):")
        for email in users:
            print(f"  {email}")
    else:
        print("Демо-користувачі вже існують.")


if __name__ == "__main__":
    main()
