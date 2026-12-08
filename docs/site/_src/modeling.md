# Моделювання: процеси, архітектура, дані

**Спринт 2 · БА + техлід · версія 1.0 · 14.10.2026**

Це **оглядові** діаграми для документації. Вони не замінюють код і ERD
міграцій, але показують логіку, яку перевіряють тести. Детальні контракти —
у [публічному API](public-api.html) і [сервісі розкладу](schedule-view.html).

<a id="bpmn"></a>
## 1. BPMN / activity: створення заняття

```text
[Диспетчер]
    │
    ▼
[Відкрити форму заняття]
    │
    ▼
[Обрати дисципліну, тип, пару, день, парність]
    │
    ▼
[Додати групи / підгрупи / потоки]
    │
    ▼
[Додати викладачів і аудиторії]
    │
    ▼
<Перевірити конфлікти>
    │
    ├── немає ──────────────► [Зберегти] ──► [Audit] ──► [Інвалідувати кеш]
    │
    ├── WARNING ────────────► [Показати попередження] ──► [Зберегти]
    │
    └── ERROR ──────────────► [Показати причину]
                                   │
                                   ├── без права ──► [Скасувати]
                                   └── з правом + причина ──► [Override] ──► [Audit]
```

<a id="usecase"></a>
## 2. Use case diagram (актори)

```text
            ┌─────────────────────────────────────────────┐
            │  Система управління розкладом              │
            │                                             │
 Диспетчер ─┼─► (Створити / редагувати заняття)          │
            │   (Дозволити конфлікт)                      │
            │   (Перенести / скасувати / замінити)        │
            │   (Експортувати Excel)                      │
            │                                             │
 Студент ───┼─► (Переглянути розклад групи)              │
 Викладач ──┼─► (Переглянути особистий розклад)          │
            │                                             │
 Адмін ─────┼─► (Керувати довідниками / користувачами)   │
            └─────────────────────────────────────────────┘
```

| Актор | Use cases |
|---|---|
| Диспетчер | UC-01 створити, UC-02 override, UC-03 перенести, UC-05 експорт |
| Студент | UC-04 перегляд групи / підгрупи / потоку |
| Викладач | перегляд особистого розкладу, замін |
| Адміністратор | довідники, семестр, користувачі, аудит |

<a id="state"></a>
## 3. State chart: заняття на дату

```text
                 ┌─────────────┐
                 │   NORMAL    │
                 └──────┬──────┘
        ┌───────────────┼──────────────┬──────────────┐
        ▼               ▼              ▼              ▼
 ┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
 │  CANCELLED  │ │  MOVED_OUT  │ │   SHIFTED   │ │  REPLACED   │
 └─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
   CANCEL          MOVE на іншу    MOVE на ту саму  REPLACE
                   дату            дату (інша пара
                                   або аудиторія)

 Дата, на яку заняття перенесли або додали:
 ┌─────────────┐ ┌─────────────┐
 │  MOVED_IN   │ │    ADDED    │
 └─────────────┘ └─────────────┘
   MOVE з іншої    ADD: додаткове
   дати            заняття на дату
```

| Стан | Причина (`ExceptionAction`) | Що бачить користувач |
|---|---|---|
| `NORMAL` | немає винятку на дату | звичайна картка |
| `CANCELLED` | `CANCEL` | закреслено + причина |
| `MOVED_OUT` | `MOVE` на іншу дату | «перенесено на …» |
| `MOVED_IN` | `MOVE` з іншої дати | «перенесено з …» |
| `SHIFTED` | `MOVE` на ту саму дату | зміна пари або аудиторії в межах дня |
| `REPLACED` | `REPLACE` | новий викладач/аудиторія, позначка заміни |
| `ADDED` | `ADD` | додаткове заняття саме на цю дату |

<a id="architecture"></a>
## 4. Архітектурні компоненти

```text
┌────────────────────────────────────────────────────────────┐
│ Browser: React 19 + TypeScript (Vite)                      │
│  Публічний розклад · Адмінка · Експорт                     │
└───────────────────────────┬────────────────────────────────┘
                            │ HTTPS / JSON
┌───────────────────────────▼────────────────────────────────┐
│ Nginx (SPA + /api proxy)                                   │
└───────────────────────────┬────────────────────────────────┘
                            │
┌───────────────────────────▼────────────────────────────────┐
│ FastAPI                                                     │
│  Auth/RBAC · Reference · Calendar · Schedule · Public      │
│  Conflict Service · Schedule View · Excel Export · Audit   │
└───────────────┬──────────────────────────────┬─────────────┘
                │ SQLAlchemy                   │ cache
        ┌───────▼────────┐             ┌───────▼────────┐
        │ PostgreSQL 17  │             │ Redis 7        │
        └────────────────┘             └────────────────┘
```

**Рішення:** модульний моноліт. Він швидший для MVP, ніж мікросервіси, і
дозволяє тримати конфлікти, календар і view-сервіс в одному процесі.

<a id="sequence"></a>
## 5. Sequence: створення заняття

```text
Диспетчер   Frontend        API           Conflict      DB        Redis
    │           │             │              │           │          │
    │ submit    │             │              │           │          │
    ├──────────►│ POST /schedule              │           │          │
    │           ├────────────►│ validate     │           │          │
    │           │             ├─────────────►│ detect    │          │
    │           │             │              ├──────────►│          │
    │           │             │◄─────────────┤ conflicts │          │
    │           │             │              │           │          │
    │           │             ├── no ERROR ──┼──────────►│ insert   │
    │           │             ├── audit ─────┼──────────►│          │
    │           │             ├── invalidate ┼───────────┼─────────►│
    │           │◄────────────┤ result       │           │          │
    │◄──────────┤ show        │              │           │          │
```

<a id="deployment"></a>
## 6. Deployment (Docker Compose)

```text
┌──────────────────────── docker network ────────────────────────┐
│                                                                │
│  ┌────────────┐    /api     ┌────────────┐                    │
│  │ web: Nginx │────────────►│ api: FastAPI│                    │
│  │  :5180→80  │             │  :8000      │                    │
│  └────────────┘             └─────┬──────┘                    │
│                                   │                            │
│                     ┌─────────────┴─────────────┐              │
│                     ▼                           ▼              │
│             ┌──────────────┐            ┌──────────────┐       │
│             │ db: Postgres │            │ cache: Redis │       │
│             │ том pgdata   │            │              │       │
│             └──────────────┘            └──────────────┘       │
└────────────────────────────────────────────────────────────────┘
```

`api` при старті чекає БД, застосовує `alembic upgrade head`, синхронізує
права/ролі. `web` — статика + проксі `/api`.

<a id="erd"></a>
## 7. ERD: основні таблиці

```text
faculties 1──* departments 1──* groups 1──* subgroups
                   │  ▲
                   │  └── parent_id (дерево кафедр)
                   │
                   ├──* teacher_departments *── teachers
                   └──* subject_departments *── subjects

groups *──* streams                       (stream_groups)
academic_years 1──* semesters 1──* academic_weeks
semesters 1──* calendar_exceptions
buildings 1──* rooms 1──* room_aliases

semesters 1──* schedule_entries
subjects 1──* schedule_entries
lesson_types 1──* schedule_entries
times 1──* schedule_entries                (пара)
schedule_entries *──* groups               (schedule_groups)
schedule_entries *──* subgroups            (schedule_subgroups)
schedule_entries *──* streams              (schedule_streams)
schedule_entries *──* teachers             (schedule_teachers)
schedule_entries *──* rooms                (schedule_rooms)
schedule_entries 1──* schedule_exceptions
schedule_entries *──* schedule_entries     (schedule_conflicts: entry_id, other_entry_id)
schedule_conflicts 1──0..1 schedule_conflict_overrides

users 1──* audit_logs                      (user_id, ON DELETE SET NULL)
audit_logs ···· будь-яка сутність через entity_type + entity_id (без FK)
```

| Таблиця | Призначення | Ключові поля |
|---|---|---|
| `schedule_entries` | шаблон заняття | semester, subject, lesson type, pair (`times`), day, parity, created/updated_by |
| `schedule_groups/subgroups/streams` | аудиторія слухачів | entry_id + group/subgroup/stream |
| `schedule_teachers/rooms` | ресурси | entry_id + teacher/room |
| `schedule_exceptions` | точкова зміна | action (ADD / MOVE / CANCEL / REPLACE), on_date, new_* |
| `schedule_conflicts` | зафіксований конфлікт | entry_id, other_entry_id, kind, severity, details |
| `schedule_conflict_overrides` | override конфлікту | conflict_id, reason, created_by |
| `audit_logs` | журнал | user_id, action, entity_type/entity_id, old/new value, reason |

Повна схема — у `backend/alembic/versions` і моделях `backend/app/models`.

## 8. Sitemap

```text
/                         Публічний розклад (день/тиждень)
  ?kind=group|teacher|room
  ?date=YYYY-MM-DD
  ?scope=day|week
/login                    Службовий вхід
/dispatcher               Керування → Заняття (список + фільтри)
/data                     Викладачі та дзвінки
/groups                   Групи
/departments              Кафедри
/users                    Користувачі (персонал)
/semester                 Семестри
/export                   Excel-експорт
/audit                    Журнал дій
```

## 9. User journey (скорочено)

| Крок | Диспетчер | Студент |
|---|---|---|
| 1 | Вхід | Відкриває публічну сторінку |
| 2 | Обирає семестр (поточний перший) | Обирає групу / підгрупу |
| 3 | Фільтрує список занять | Бачить «Сьогодні» або тиждень |
| 4 | Створює/редагує пару | Бачить зміну/скасування |
| 5 | Бачить конфлікт, виправляє | Оновлює сторінку |
| 6 | Експортує Excel | — |

## 10. Обмеження моделей

- Діаграми **оглядові**: деталі полів і обмежень — у коді та міграціях.
- Jira/Confluence не є джерелом даних для цих діаграм; вони не змінювалися.
- Реальні назви корпусів/аудиторій у демо замінені.
