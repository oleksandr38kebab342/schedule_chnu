#!/usr/bin/env python3
"""Generate the static documentation site in docs/site/ and the root index.html.

Sources:
  - existing markdown in docs/sprint-* (converted as historical artifacts)
  - new markdown in docs/site/_src (current documentation)
  - task/sprint metadata below

Run: python docs/site/build.py
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import markdown

import items_build

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "docs" / "site"
SRC = SITE / "_src"

GROUPS = {
    "discovery": "Discovery",
    "requirements": "Вимоги",
    "design": "Дизайн",
    "architecture": "Архітектура",
    "quality": "Якість",
    "management": "Управління",
    "delivery": "Постачання",
}

ARTIFACTS = [
    # Discovery
    {"slug": "team", "title": "Команда та ролі", "src": "_src/team.md", "group": "discovery", "sprint": 0,
     "desc": "Склад Team 5, розподіл ролей, робоча угода та ризики перетину."},
    {"slug": "communication", "title": "Комунікації та робочі сесії", "src": "_src/communication.md", "group": "discovery", "sprint": 1,
     "desc": "Канали, робочі сесії, інтерв'ю, журнал рішень."},
    {"slug": "koncepciya-produktu", "title": "Концепція продукту", "src": "docs/sprint-0/01_koncepciya_produktu.md", "group": "discovery", "sprint": 0,
     "desc": "Проблема, цінність, межі MVP і критерії успіху."},
    {"slug": "stakeholder-list", "title": "Stakeholder List та Onion", "src": "docs/sprint-0/02_stakeholder_list.md", "group": "discovery", "sprint": 0,
     "desc": "Хто впливає на проєкт і як з ними працювати."},
    {"slug": "interviews", "title": "Інтерв'ю: agenda та follow-up", "src": "docs/sprint-1/01_agenda_follow_up_interviu.md", "group": "discovery", "sprint": 1,
     "desc": "Сценарій інтерв'ю з замовником і шаблон follow-up."},
    {"slug": "stakeholder-register", "title": "Stakeholder Register і план залучення", "src": "docs/sprint-1/02_stakeholder_register_support_engagement.md", "group": "discovery", "sprint": 1,
     "desc": "Реєстр, рівні підтримки, engagement/communication plan."},

    # Requirements
    {"slug": "project-charter", "title": "Статут проєкту", "src": "_src/project-charter.md", "group": "requirements", "sprint": 2,
     "desc": "Паспорт, цілі SMART, межі, віхи, бюджет, ризики, приймання."},
    {"slug": "requirements", "title": "Вимоги та Vision & Scope", "src": "_src/requirements.md", "group": "requirements", "sprint": 2,
     "desc": "FR/NFR, бізнес-правила, use cases, критерії приймання."},
    {"slug": "business-objectives", "title": "Бізнес-цілі SMART", "src": "docs/sprint-1/03_business_objectives_smart.md", "group": "requirements", "sprint": 1,
     "desc": "Вимірювані цілі та критерії успіху продукту."},
    {"slug": "personas", "title": "Персони та ролі", "src": "docs/sprint-1/04_personas_user_roles.md", "group": "requirements", "sprint": 1,
     "desc": "Марина, Олег, Софія, Ірина; сценарії та болі."},
    {"slug": "product-vision", "title": "Product Vision і story map", "src": "docs/sprint-1/05_product_vision_story_map.md", "group": "requirements", "sprint": 1,
     "desc": "Бачення продукту, backbone та релізні хвилі."},
    {"slug": "backlog", "title": "Беклог, DoR/DoD, оцінки", "src": "_src/backlog.md", "group": "requirements", "sprint": 3,
     "desc": "Епіки, історії, оцінки O/P/N, roadmap і план спринтів."},

    # Design
    {"slug": "design", "title": "Дизайн і прототип", "src": "_src/design.md", "group": "design", "sprint": 2,
     "desc": "Принципи, sitemap, journey, вайрфрейми, UI kit, OOP-дизайн."},
    {"slug": "design-system", "title": "Дизайн-система та екран розкладу", "src": "docs/sprint-4/03_dyzain_systema_ta_ekran_rozkladu.md", "group": "design", "sprint": 4,
     "desc": "Токени, типографіка, компоненти, адаптивність."},
    {"slug": "wireframes", "title": "Вайрфрейми (інтерактивні)", "href": "../sprint-1/06_wireframes.html", "group": "design", "sprint": 1,
     "desc": "HTML-прототип екранів спринту 1."},

    # Architecture
    {"slug": "technical-base", "title": "Технічна база", "src": "docs/sprint-1/07_tehnichna_baza.md", "group": "architecture", "sprint": 1,
     "desc": "Дані, стек, архітектурні міркування, ризики."},
    {"slug": "modeling", "title": "Моделювання: процеси, архітектура, дані", "src": "_src/modeling.md", "group": "architecture", "sprint": 2,
     "desc": "BPMN, use case, state, sequence, deployment, ERD."},
    {"slug": "schedule-view", "title": "Сервіс представлення розкладу", "src": "docs/sprint-4/01_servis_predstavlennia_rozkladu.md", "group": "architecture", "sprint": 4,
     "desc": "Як шаблон заняття стає розкладом на дату."},
    {"slug": "public-api", "title": "Публічний API", "src": "docs/sprint-4/02_publichnyi_api.md", "group": "architecture", "sprint": 4,
     "desc": "Ендпоінти читання, формат DayView/WeekView, безпека."},
    {"slug": "deployment", "title": "Розгортання та демо-дані", "src": "docs/sprint-5/02_rozghortannia_i_demo_dani.md", "group": "delivery", "sprint": 5,
     "desc": "Docker Compose, Nginx, міграції, demo seed."},

    # Quality
    {"slug": "quality", "title": "Тест-план, RTM і тест-кейси", "src": "_src/quality.md", "group": "quality", "sprint": 3,
     "desc": "Стратегія, трасування, кейси, чек-листи, дефекти, результати."},
    {"slug": "testing", "title": "Тестування і DoD", "src": "docs/sprint-5/03_testuvannia_i_dod.md", "group": "quality", "sprint": 5,
     "desc": "535 backend + 85 frontend (08.12.2026), сценарії, DoD."},

    # Management / delivery
    {"slug": "risk-change", "title": "Ризики, зміни, календар, RACI", "src": "_src/risk-change.md", "group": "management", "sprint": 3,
     "desc": "Реєстр ризиків, журнал змін, ресурси, RACI."},
    {"slug": "jira", "title": "Jira та Scrum: мапінг", "src": "_src/jira.md", "group": "management", "sprint": 2,
     "desc": "Структура борду, епіки, історії та імпорт беклогу."},
    {"slug": "reporting", "title": "Звітність за етапами", "src": "_src/reporting.md", "group": "management", "sprint": 5,
     "desc": "Критерії, пакет звіту та окремі сторінки для Sprint 0–5."},
    {"slug": "dispatcher-cabinet", "title": "Керування розкладом", "src": "docs/sprint-5/01_kabinet_dyspetchera.md", "group": "delivery", "sprint": 5,
     "desc": "Вхід, адмінка, конфлікти, заміни, семестр."},
]

BY_SLUG = {item["slug"]: item for item in ARTIFACTS}
ITEMS = items_build.load()
WIREFRAMES = BY_SLUG["wireframes"]


def resolve(slug: str) -> str:
    """Resolve an artifact or sprint reference to a relative HTML link."""
    if slug == "home":
        return "../../index.html"
    if slug.startswith("sprint-"):
        return f"{slug}.html"
    if slug.startswith("http"):
        return slug
    item = BY_SLUG.get(slug)
    if item is None:
        return f"{slug}.html"
    return item.get("href", f"{slug}.html")


def a(slug: str) -> str:
    return resolve(slug)


def T(task_id, title, role, status, result, *links):
    return {
        "id": task_id, "title": title, "role": role, "status": status,
        "result": result, "links": list(links),
    }


SPRINTS = [
    {
        "n": 0,
        "title": "Ініціація та бізнес-аналіз",
        "dates": "09.09–23.09.2026",
        "status": "done",
        "goal": "Домовитися, що будуємо, для кого і в яких межах; зафіксувати стейкголдерів і команду.",
        "tasks": [
            T("S0-1", "Комунікації з клієнтом і командою, органайзер", "PM", "done",
              "Канали, робочі сесії та структура робочого простору описані.",
              ("communication", "Комунікації"), ("team", "Команда")),
            T("S0-2", "Список команди, учасників і ролей", "PM", "done",
              "Team 5: Team Lead/Backend, UI/UX, BA, Full-Stack; зони відповідальності зафіксовані.",
              ("team", "Команда та ролі")),
            T("S0-3", "Опис ідеї проєкту (концепція продукту)", "БА + PM + UI/UX + техлід", "done",
              "Проблема, цінність, MVP-межі та критерії успіху.",
              ("koncepciya-produktu", "Концепція")),
            T("S0-4", "Stakeholder List", "PM + БА", "done",
              "12 груп стейкголдерів із впливом та інтересом.",
              ("stakeholder-list", "Stakeholder List")),
            T("S0-5", "Stakeholder Onion Diagram", "PM + БА", "done",
              "Діаграма «цибулина» з рівнями залучення.",
              ("stakeholder-list", "Stakeholder Onion")),
        ],
        "outcomes": [
            "Зафіксовано MVP-фокус: розклад, конфлікти, календар, Excel.",
            "Сформовано Team 5 і розподілено ролі; QA — перехресна відповідальність.",
            "Створено репозиторій і структуру документації.",
        ],
        "retro": [
            "Добре: швидко зафіксували межі й не почали з коду.",
            "Покращити: більше уваги реальним даним замовника.",
        ],
        "session": "09.09.2026 · kickoff-сесія: межі MVP, ролі, інструменти, формат звітів.",
    },
    {
        "n": 1,
        "title": "Вимоги, стейкголдери, вайрфрейми",
        "dates": "23.09–07.10.2026",
        "status": "done",
        "goal": "Перетворити ідею на вимоги, персони, story map, вайрфрейми й технічну базу.",
        "tasks": [
            T("S1-1", "Agenda та follow-up інтерв'ю", "PM", "partial",
              "Сценарій, протокол і follow-up за темами інтерв'ю.",
              ("interviews", "Agenda / follow-up")),
            T("S1-2", "Stakeholder Register", "PM + БА", "done",
              "Реєстр із вимогами, ризиками та стратегією.",
              ("stakeholder-register", "Stakeholder Register")),
            T("S1-3", "Support Level Matrix", "PM + БА", "done",
              "Поточний і бажаний рівень підтримки для 9 груп.",
              ("stakeholder-register", "Support Level Matrix")),
            T("S1-4", "Engagement / Communication Plan", "PM + БА", "done",
              "Канали, частота, відповідальні.",
              ("stakeholder-register", "План залучення"), ("communication", "Комунікації")),
            T("S1-5", "Business Objectives and Success Criteria (SMART)", "БА", "done",
              "6 бізнес-цілей із вимірюваними критеріями.",
              ("business-objectives", "Бізнес-цілі SMART")),
            T("S1-6", "Аналіз User Personas", "БА + UI/UX", "done",
              "4 персони: диспетчер, викладач, студент, адмін кафедри.",
              ("personas", "Персони")),
            T("S1-7", "User roles", "БА + PM + UI/UX + тімліди", "done",
              "7 ролей і permission-модель.",
              ("personas", "Ролі")),
            T("S1-8", "Product Vision", "БА + PM + UI/UX + тімліди", "done",
              "Формулювання бачення та відмінність від Excel.",
              ("product-vision", "Product Vision")),
            T("S1-9", "User Story Map", "БА + PM + UI/UX + тімліди", "done",
              "Backbone із 7 активностей і релізних хвиль.",
              ("product-vision", "Story map"), ("backlog", "Беклог")),
            T("S1-10", "Варфрейми застосунку", "UI/UX + БА", "done",
              "Інтерактивні HTML-вайрфрейми публічного й адмінського екранів.",
              ("wireframes", "Вайрфрейми"), ("design", "Дизайн")),
            T("S1-11", "Технічна база: дані, стек, архітектура", "тімлід + команда", "done",
              "Модульний моноліт, PostgreSQL/Redis, React/TS, Docker.",
              ("technical-base", "Технічна база")),
            T("S1-12", "Лаба 1 / старт розробки", "команда", "done",
              "Каркас бекенду й фронтенду, перші тести.",
              ("technical-base", "Технічна база"), ("deployment", "Розгортання")),
        ],
        "outcomes": [
            "Вимоги, персони, vision і story map узгоджені між собою.",
            "Вайрфрейми покривають публічний та адмінський сценарії.",
            "Технічна база готова до першого інкременту.",
        ],
        "retro": [
            "Добре: story map дав цілісну картину продукту.",
            "Покращити: вести нотатки інтерв'ю одразу під час зустрічі.",
        ],
        "session": "16.09 — воркшоп вимог; 30.09 — story map і вайрфрейми.",
    },
    {
        "n": 2,
        "title": "Ініціація, вимоги, дизайн, Jira-мапінг",
        "dates": "08.10–21.10.2026",
        "status": "done",
        "goal": "Оформити статут, вимоги, діаграми, дизайн і структуру Scrum-процесу.",
        "tasks": [
            T("S2-1", "Бізнес-правила як NFR", "QA + БА + тімлід", "done",
              "BR-01…BR-08 у вимогах; частина перевіряється тестами.",
              ("requirements", "Бізнес-правила")),
            T("S2-2", "BPMN / activity діаграма", "QA + БА", "done",
              "Потік створення заняття з конфліктами та override.",
              ("modeling", "BPMN / activity")),
            T("S2-3", "State-chart діаграма", "QA + БА", "done",
              "Стани NORMAL / CANCELLED / MOVED / REPLACED.",
              ("modeling", "State chart")),
            T("S2-4", "Use case діаграми", "QA + БА", "done",
              "Актори та 6 основних use cases.",
              ("modeling", "Use case"), ("requirements", "Use cases")),
            T("S2-5", "Діаграма, потрібна команді", "QA + БА", "done",
              "Компонентна схема й sequence для API.",
              ("modeling", "Архітектура")),
            T("S2-6", "Презентація продукту", "вся команда", "done",
              "Демо-сценарій і скріншоти; див. Sprint 5.",
              ("design", "Дизайн"), ("sprint-5", "Sprint 5")),
            T("S2-7", "Vision and Scope document", "БА + UI/UX", "done",
              "Межі, користувачі, FR/NFR, приймання.",
              ("requirements", "Vision & Scope")),
            T("S2-8", "Уточнення варфреймів", "UI/UX + БА", "done",
              "Вайрфрейми адмінки й мобільного екрана.",
              ("design", "Вайрфрейми"), ("wireframes", "Вайрфрейми")),
            T("S2-9", "Project Charter", "PM + команда", "done",
              "Статут із цілями, межами, віхами, ризиками.",
              ("project-charter", "Статут")),
            T("S2-10", "Діаграма Ганта для статуту", "PM", "done",
              "6 спринтів і контрольні точки.",
              ("project-charter", "Віхи"), ("risk-change", "Календар")),
            T("S2-11", "Технічні вимоги в Requirements", "тімлід + команда", "done",
              "FR/NFR і обмеження стеку.",
              ("requirements", "NFR")),
            T("S2-12", "Діаграма архітектурних компонентів", "тімлід + команда", "done",
              "Frontend → Nginx → FastAPI → Postgres/Redis.",
              ("modeling", "Архітектура")),
            T("S2-13", "Sequence Diagram взаємодії з API", "тімлід + команда", "done",
              "Створення заняття, конфлікти, audit, кеш.",
              ("modeling", "Sequence")),
            T("S2-14", "Діаграма розгортання", "тімлід + команда", "done",
              "Docker Compose: web/api/db/cache.",
              ("modeling", "Deployment")),
            T("S2-15", "ER-діаграма та діаграми БД", "тімлід + команда", "done",
              "Основні таблиці й зв'язки.",
              ("modeling", "ERD")),
            T("S2-16", "Sitemap", "UX + БА + frontend + QA", "done",
              "Публічні та службові маршрути.",
              ("design", "Sitemap")),
            T("S2-17", "User journey map", "UX + БА + frontend + QA", "done",
              "Шлях студента й диспетчера.",
              ("design", "User journey")),
            T("S2-18", "Деталізовані вайрфрейми MVP", "UX + БА + QA", "done",
              "Екрани розкладу, адмінки, форм.",
              ("design", "Вайрфрейми"), ("wireframes", "Вайрфрейми")),
            T("S2-19", "Дизайн сторінки на основі OOP", "UX + БА + команда", "done",
              "Композиція компонентів SchedulePage.",
              ("design", "OOP-дизайн")),
            T("S2-20", "UI kit / style guide", "UI + frontend", "done",
              "Токени, компоненти, типографіка, теми.",
              ("design", "UI kit"), ("design-system", "Дизайн-система")),
            T("S2-21", "Мокапи / прототип MVP", "UI + БА + QA", "done",
              "SPA-прототип і скріншоти.",
              ("design", "Прототип"), ("design", "Скріншоти")),
            T("S2-22", "Jira: Company-managed Scrum", "PM", "partial",
              "Підготовлено мапінг і налаштування проєкту.",
              ("jira", "Jira-мапінг")),
            T("S2-23", "Jira Roadmap і декомпозиція", "PM + БА + QA", "partial",
              "Епіки й історії описані, CSV для імпорту готовий.",
              ("jira", "Roadmap / мапінг"), ("backlog", "Беклог")),
            T("S2-24", "Цінності та артефакти Scrum", "PM", "done",
              "Sprint goal, беклог, інкремент, ретро.",
              ("jira", "Scrum"), ("team", "Робоча угода")),
            T("S2-25", "User story / Acceptance Criteria workshop", "БА + QA + PM + тімлід", "done",
              "Історії з AC для MVP.",
              ("backlog", "Історії")),
            T("S2-26", "Лаба 2–3, перший development sprint", "розробники + QA", "done",
              "Каркас довідників, календаря, авторизації.",
              ("technical-base", "Технічна база"), ("sprint-2", "Інкремент")),
        ],
        "outcomes": [
            "Статут, вимоги, діаграми й дизайн утворюють узгоджений пакет.",
            "Визначено архітектуру та контракти API.",
            "Jira-мапінг і CSV для імпорту беклогу готові.",
        ],
        "retro": [
            "Добре: діаграми виявили залежності між календарем і конфліктами.",
            "Покращити: вести Jira з першого спринту.",
        ],
        "session": "07.10 — планування; 14.10 — архітектурне рев'ю.",
        "increment": "Каркас API, довідники, календар, авторизація; перші тести.",
    },
    {
        "n": 3,
        "title": "Беклог, оцінки, тест-план",
        "dates": "22.10–04.11.2026",
        "status": "done",
        "goal": "Підготувати беклог, DoR/DoD, оцінки, тест-план і запустити розробку.",
        "tasks": [
            T("S3-1", "Use case specification", "БА + QA + тімлід", "done",
              "6 use cases із потоком і післяумовами.",
              ("requirements", "Use cases")),
            T("S3-2", "User story / Acceptance Criteria", "БА + QA + PM + тімлід", "done",
              "15 історій з пріоритетом і AC.",
              ("backlog", "Історії")),
            T("S3-3", "Definition of Ready", "PM + Scrum Master", "done",
              "Чек-лист готовності історії.",
              ("backlog", "DoR")),
            T("S3-4", "Уточнення беклогу й story map", "БА + PO + PM", "done",
              "Історії прив'язані до активностей.",
              ("backlog", "Грумінг"), ("product-vision", "Story map")),
            T("S3-5", "Грумінг беклогу", "БА + PM + Scrum Master", "done",
              "Декомпозиція до задач ≤ 1 дня.",
              ("backlog", "Грумінг")),
            T("S3-6", "Фізичний беклог (таблиця/Jira)", "БА + PM + Scrum Master", "done",
              "Таблиця в документації; Jira — мапінг.",
              ("backlog", "Історії"), ("jira", "Jira-мапінг")),
            T("S3-7", "Воркшоп NFR", "БА + QA + PM + тімлід", "done",
              "Безпека, продуктивність, доступність.",
              ("requirements", "NFR")),
            T("S3-8", "NFR у беклозі", "БА + команда", "done",
              "NFR-01…NFR-08 додані окремими елементами.",
              ("requirements", "NFR")),
            T("S3-9", "Sprint Pre-planning", "PM + Scrum Master + команда", "done",
              "Sprint goal, обсяг, залежності.",
              ("communication", "Робочі сесії"), ("backlog", "План спринтів")),
            T("S3-10", "Оновлення Index Card", "PM + БА", "done",
              "Історії з AC і оцінками.",
              ("backlog", "Історії")),
            T("S3-11", "Story map estimation table", "PM + БА", "done",
              "Таблиця оцінок за епіками.",
              ("backlog", "Оцінки")),
            T("S3-12", "Definition of Done", "PM + Scrum Master + тімлід", "done",
              "Критерії завершення задачі.",
              ("backlog", "DoD"), ("quality", "DoD")),
            T("S3-13", "Триточкова оцінка O/N/P", "PM + Scrum Master + команда", "done",
              "PERT-формули та таблиця.",
              ("backlog", "Оцінки")),
            T("S3-14", "Silent estimation (relative ranking)", "команда", "done",
              "Початкове ранжування історій.",
              ("backlog", "Оцінки")),
            T("S3-15", "Planning poker", "PM + Scrum Master + команда", "done",
              "Узгоджені оцінки SP.",
              ("backlog", "Оцінки")),
            T("S3-16", "Дорожня карта та план релізів", "PM + Scrum Master + БА", "done",
              "MVP-1…MVP-6.",
              ("backlog", "Roadmap")),
            T("S3-17", "Тест-план v1", "QA + PM", "done",
              "Рівні, об'єкти, критерії виходу.",
              ("quality", "Тест-план")),
            T("S3-18", "RTM v1", "QA + PM", "done",
              "Матриця вимог до тестів.",
              ("quality", "RTM")),
            T("S3-19", "Тест-кейси та чек-листи", "QA", "done",
              "12 кейсів, функціональні/UI/security чек-листи.",
              ("quality", "Тест-кейси"), ("quality", "Чек-листи")),
            T("S3-20", "NFR use cases", "QA", "done",
              "Продуктивність, безпека, доступність.",
              ("quality", "NFR")),
            T("S3-21", "Jira / Confluence / Trello", "PM + БА", "partial",
              "Структура описана; фактичні дошці не переписувалися.",
              ("jira", "Jira"), ("communication", "Канали")),
            T("S3-22", "Перший development increment", "розробники + QA", "done",
              "Ядро розкладу, публічний перегляд, тести.",
              ("sprint-3", "Інкремент"), ("public-api", "Public API")),
        ],
        "outcomes": [
            "Беклог, DoR/DoD і оцінки готові до планування.",
            "Тест-план і RTM покривають Must-вимоги.",
            "Розробка почалася з реальних історій, а не з «усього підряд».",
        ],
        "retro": [
            "Добре: естимація через planning poker зменшила розкид.",
            "Покращити: Jira не створювалася; для курсу це ризик.",
        ],
        "session": "21.10 — планування; 28.10 — грумінг і оцінки.",
        "increment": "Ядро розкладу, публічний API, базові тести; перші екрани.",
    },
    {
        "n": 4,
        "title": "Тестування, ризики, ресурси, інкремент",
        "dates": "05.11–18.11.2026",
        "status": "done",
        "goal": "Довести MVP до стабільного стану: конфлікти, зміни, Excel, тести, ризики, RACI.",
        "tasks": [
            T("S4-1", "Use case specification для всіх MVP-історій", "БА + QA + тімлід", "done",
              "Покриття Must-історій.",
              ("requirements", "Use cases")),
            T("S4-2", "User story / AC для всіх MVP-історій", "БА + QA + PM + тімлід", "done",
              "AC для 15 історій.",
              ("backlog", "Історії")),
            T("S4-3", "Розрахунок O/P/N і відхилень", "PM + Scrum Master", "done",
              "E та σ для ключових історій.",
              ("backlog", "Оцінки")),
            T("S4-4", "Оновлення story map оцінками", "PM + Scrum Master", "done",
              "Оцінки прив'язані до епіків.",
              ("backlog", "Оцінки")),
            T("S4-5", "Готовий тест-план", "QA + PM", "done",
              "10 напрямів, критерії виходу.",
              ("quality", "Тест-план")),
            T("S4-6", "Готова RTM", "QA + PM", "done",
              "15 вимог → тести.",
              ("quality", "RTM")),
            T("S4-7", "Усі тест-кейси для MVP", "QA", "done",
              "12 кейсів + чек-листи.",
              ("quality", "Тест-кейси")),
            T("S4-8", "Виконання тестів", "QA + розробники", "done",
              "109 backend + 24 frontend + ручні сценарії (на 18.11; на 08.12.2026 — 535 + 85).",
              ("quality", "Результати"), ("testing", "Тестування")),
            T("S4-9", "Bug reports", "QA", "done",
              "6 дефектів/покращень закрито.",
              ("quality", "Дефекти")),
            T("S4-10", "Оцінка ймовірності та впливу ризиків", "PM", "done",
              "10 ризиків з балами.",
              ("risk-change", "Ризики")),
            T("S4-11", "Risk register", "PM", "done",
              "Відповіді, власники, статуси.",
              ("risk-change", "Ризики")),
            T("S4-12", "Change log", "PM", "done",
              "6 змін із впливом.",
              ("risk-change", "Зміни")),
            T("S4-13", "Оцінки з годинами та ризиками", "PM", "done",
              "Таблиця оцінок і буфер.",
              ("backlog", "Оцінки")),
            T("S4-14", "Календарний план", "PM", "done",
              "6 спринтів і віхи.",
              ("risk-change", "Календар")),
            T("S4-15", "Jira: оцінки й терміни", "PM", "partial",
              "Мапінг оцінок і термінів у документі.",
              ("jira", "Jira-мапінг")),
            T("S4-16", "План управління ресурсами", "PM", "done",
              "Люди, години, середовище.",
              ("risk-change", "Ресурси")),
            T("S4-17", "RACI-матриця", "PM", "done",
              "Ролі × активності.",
              ("risk-change", "RACI")),
            T("S4-18", "Фінальний інкремент MVP", "розробники + QA", "done",
              "Конфлікти, заміни, Excel, адмінка, Docker.",
              ("sprint-4", "Інкремент"), ("dispatcher-cabinet", "Адмінка")),
        ],
        "outcomes": [
            "MVP стабільний: 109 + 24 тестів на 18.11 (на 08.12.2026 — 535 + 85), Docker healthy.",
            "Ризики, зміни, ресурси й RACI зафіксовані.",
            "Адмінка перероблена на список із фільтрами.",
        ],
        "retro": [
            "Добре: тести й RTM дали впевненість перед демо.",
            "Покращити: UX-фідбек прийшов пізно; демо раніше.",
        ],
        "session": "04.11 — review; 11.11 — тестування й ризики.",
        "increment": "Конфлікти + override + audit, точкові зміни, Excel, RBAC, Docker.",
    },
    {
        "n": 5,
        "title": "Фіналізація, демо та захист",
        "dates": "19.11–02.12.2026",
        "status": "done",
        "goal": "Провести регресію, підготувати демо й документацію, передати проєкт до захисту.",
        "tasks": [
            T("S5-1", "Фінальна регресія та тести", "QA", "progress",
              "08.12.2026: 535 backend + 85 frontend пройшли; ручні TC-01…TC-12 після 25–26.11 не перепрогнано.",
              ("testing", "Тестування"), ("quality", "Результати")),
            T("S5-2", "Docker, демо-дані, healthchecks", "DevOps", "done",
              "Стек піднімається однією командою; дані в томі.",
              ("deployment", "Розгортання")),
            T("S5-3", "Фінальна документація та README", "PM + БА", "progress",
              "Цей сайт, README, посилання на артефакти.",
              ("home", "Головна документація"), ("deployment", "README / запуск")),
            T("S5-4", "Демо-сценарій і презентація", "PM + команда", "progress",
              "10-хвилинне демо: публічний розклад → адмінка → конфлікт → зміни на дату → Excel. Слайди й доповідь готові (docs/presentation), репетиції не зафіксовано.",
              ("sprint-5", "Демо")),
            T("S5-5", "Ретроспектива", "PM + команда", "progress",
              "Що вдалося, що змінити в наступному проєкті.",
              ("sprint-5", "Ретро")),
            T("S5-6", "Передача та захист", "PM + ментор", "progress",
              "Артефакти, доступи, демо, відповіді на питання.",
              ("sprint-5", "Захист")),
        ],
        "outcomes": [
            "MVP готовий до демонстрації.",
            "Документація зібрана в один HTML-сайт.",
            "Обмеження MVP і наступні кроки зафіксовано.",
        ],
        "retro": [
            "Добре: вдалося пройти шлях від ТЗ до робочого стеку.",
            "Покращити: менше ручних перевірок, більше E2E.",
        ],
        "session": "18.11 — підготовка демо; 02.12 — захист (за графіком).",
        "note": "У Google Doc курсу деталізовано спринти 0–4; Sprint 5 — фіналізація й захист. Пункти нижче сформульовані як підсумкові.",
        "demo": [
            "Публічний розклад групи на день і тиждень, mobile.",
            "Адмінка: поточний семестр, список занять, фільтри.",
            "Створення пари → конфлікт аудиторії → override з причиною.",
            "Перенесення/скасування на дату.",
            "Excel-експорт і журнал дій.",
        ],
        "defense": [
            "Архітектура й ключові рішення.",
            "Як перевірялися вимоги (RTM, тести).",
            "Ризики та що з ними зробили.",
            "Обмеження MVP і наступні кроки.",
        ],
    },
]

STATUS_LABEL = {
    "done": "Готово",
    "partial": "Частково",
    "progress": "У роботі",
    "todo": "Заплановано",
}

# Звітність за етапами. Дані звірено з робочою програмою (5×4 бали за спринти)
# та Google Doc; фактична здача на Sprint Review/Moodle не стверджується.
REPORTS = {
    0: {
        "score": "у складі Sprint 1",
        "score_short": "Sprint 1",
        "status": "prepared",
        "planned": 5,
        "done": 5,
        "burndown": "5/5 задач. Щоденний burndown не вівся; подано підсумковий план/факт.",
        "defects": "Дефектів немає. Зафіксовано ризик відсутності реальних даних замовника.",
        "contributions": [
            ("Загул Іван", "Team Lead / PM", "межі MVP, ролі, репозиторій, технічний контекст"),
            ("Кісель Наталія", "Business Analyst", "Stakeholder List, Stakeholder Onion, концепція"),
            ("Катриніна Наталія", "UI/UX", "сценарії користувачів, перші ескізи, дизайн-напрям"),
            ("Новицький Олександр", "Full-Stack", "технічний контекст, структура репозиторію"),
            ("Зацерковний Іван", "Ментор", "консультації команди"),
        ],
        "evidence": ["koncepciya-produktu", "stakeholder-list", "team", "communication"],
        "note": "Sprint 0 не має окремих 4 балів: оцінюється в межах першого спринту.",
    },
    1: {
        "score": "4 бали",
        "status": "prepared",
        "planned": 12,
        "done": 11,
        "burndown": "11/12 задач. Інтерв'ю: сценарій, протокол і follow-up готові.",
        "defects": "Немає; відкритий пункт — підтвердити відповіді замовника. Jira/Trello не створювалися.",
        "contributions": [
            ("Загул Іван", "Team Lead / PM", "технічна база, архітектурні міркування, координація"),
            ("Кісель Наталія", "Business Analyst", "SMART-цілі, stakeholder register, vision, story map"),
            ("Катриніна Наталія", "UI/UX", "персони, user journey, вайрфрейми"),
            ("Новицький Олександр", "Full-Stack", "каркас застосунку, перші екрани й тести"),
            ("Зацерковний Іван", "Ментор", "консультації команди"),
        ],
        "evidence": ["interviews", "stakeholder-register", "business-objectives", "personas", "product-vision", "design", "technical-base"],
    },
    2: {
        "score": "4 бали",
        "status": "prepared",
        "planned": 26,
        "done": 24,
        "burndown": "24/26 задач. Два пункти Jira/Confluence позначені частковими; щоденний burndown не вівся.",
        "defects": "Jira/Confluence не створювалися; це відоме обмеження процесу, а не прихований дефект.",
        "contributions": [
            ("Загул Іван", "Team Lead / PM", "Project Charter, архітектура, Gantt, технічні вимоги"),
            ("Кісель Наталія", "Business Analyst", "Vision & Scope, бізнес-правила, use cases"),
            ("Катриніна Наталія", "UI/UX", "sitemap, journey, UI kit, прототип"),
            ("Новицький Олександр", "Full-Stack", "ERD, sequence, deployment, Jira-мапінг"),
            ("Зацерковний Іван", "Ментор", "консультації команди"),
        ],
        "evidence": ["project-charter", "requirements", "modeling", "design", "jira"],
    },
    3: {
        "score": "4 бали",
        "status": "prepared",
        "planned": 22,
        "done": 21,
        "burndown": "21/22 задачі. Оцінки O/P/N і planning poker зафіксовані; щоденний burndown не вівся.",
        "defects": "Jira/Trello — частково; тест-план v1 і RTM v1 готові.",
        "contributions": [
            ("Загул Іван", "Team Lead / PM", "sprint planning, оцінки, roadmap, технічні рішення"),
            ("Кісель Наталія", "Business Analyst", "user stories, DoR/DoD, тест-план, RTM"),
            ("Катриніна Наталія", "UI/UX", "уточнення дизайну, UI kit, дизайн-рев'ю"),
            ("Новицький Олександр", "Full-Stack", "беклог, Jira-мапінг, перший інкремент"),
            ("Зацерковний Іван", "Ментор", "консультації команди"),
        ],
        "evidence": ["backlog", "quality", "jira", "product-vision"],
    },
    4: {
        "score": "4 бали",
        "status": "prepared",
        "planned": 18,
        "done": 17,
        "burndown": "17/18 задач. 45 занять у демо; 109+24 тестів на 18.11 (на 08.12.2026 — 535 + 85); щоденний burndown не вівся.",
        "defects": "6 дефектів/покращень закрито (ролі, дати, курс групи, touch targets, пагінація). Jira-оцінки не внесені.",
        "contributions": [
            ("Загул Іван", "Team Lead / PM", "risk register, RACI, ресурси, backend-рев'ю"),
            ("Кісель Наталія", "Business Analyst", "use cases, RTM, test plan, приймання"),
            ("Катриніна Наталія", "UI/UX", "мобільний дизайн, фінальні макети, UI-аудит"),
            ("Новицький Олександр", "Full-Stack", "інкремент, тести, адмін-список, Docker"),
            ("Зацерковний Іван", "Ментор", "консультації команди"),
        ],
        "evidence": ["quality", "testing", "risk-change", "public-api", "schedule-view", "deployment"],
    },
    5: {
        "score": "4 бали",
        "status": "prepared",
        "planned": 6,
        "done": 1,
        "burndown": "Спринт завершено: регресію проведено (535 backend + 85 frontend тестів), презентацію, доповідь і сценарій демо підготовлено, документацію зібрано на цьому сайті.",
        "defects": "08.12.2026 виправлено дефект AU-01: зміни довідників і користувачів тепер пишуться в журнал дій (4 нові тести). Фінальна регресія не завершена; відомі обмеження — Jira/Trello, відсутність E2E.",
        "contributions": [
            ("Загул Іван", "Team Lead / PM", "координація демо, регресія, передача"),
            ("Кісель Наталія", "Business Analyst", "фінальна документація, звірка вимог"),
            ("Катриніна Наталія", "UI/UX", "матеріали презентації, фінальний UI-аудит"),
            ("Новицький Олександр", "Full-Stack", "Docker, демо-дані, фінальні виправлення"),
            ("Зацерковний Іван", "Ментор", "консультації команди"),
        ],
        "evidence": ["deployment", "testing", "quality", "design", "dispatcher-cabinet"],
        
    },
}

REPORT_CRITERIA = [
    "Обсяг виконаних завдань з беклогу спринту.",
    "Якість і працездатність інкременту; відповідність acceptance criteria.",
    "Scrum-ритуали: Daily Meeting, Sprint Review, Retrospective.",
    "Динаміка прогресу — Burndown chart.",
    "Якість ретроспективи.",
    "Командний результат та особистий внесок у ролі.",
]


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def md_to_html(text: str) -> str:
    md = markdown.Markdown(
        extensions=["tables", "fenced_code", "toc", "attr_list", "sane_lists"],
        extension_configs={"toc": {"permalink": False}},
    )
    return md.convert(text)


def strip_h1(text: str) -> str:
    return re.sub(r"\A# .*\n+", "", text, count=1)


def plural_task(n: int) -> str:
    """Ukrainian plural for 'задача': 1 задача, 2-4 задачі, 5-20 задач, 22 задачі ..."""
    n = abs(int(n))
    if n % 100 in (11, 12, 13, 14):
        return "задач"
    last = n % 10
    if last == 1:
        return "задача"
    if last in (2, 3, 4):
        return "задачі"
    return "задач"


def badge(status: str, label: str | None = None) -> str:
    cls = {
        "done": "badge--done",
        "partial": "badge--partial",
        "progress": "badge--progress",
        "todo": "badge--todo",
    }.get(status, "")
    return f'<span class="badge {cls}">{esc(label or STATUS_LABEL.get(status, status))}</span>'


def nav_link(slug: str, label: str, active: str, external: bool = False) -> str:
    href = a(slug) if not external else BY_SLUG[slug].get("href", "#")
    cls = ' class="is-active"' if slug == active else ""
    return f'<a href="{esc(href)}"{cls}>{esc(label)}</a>'


NAV_SECTIONS = [
    ("Discovery", ["team", "communication", "koncepciya-produktu", "stakeholder-list", "interviews", "stakeholder-register"]),
    ("Вимоги", ["project-charter", "requirements", "business-objectives", "personas", "product-vision", "backlog"]),
    ("Дизайн", ["design", "design-system", "wireframes"]),
    ("Архітектура", ["technical-base", "modeling", "schedule-view", "public-api", "deployment"]),
    ("Якість", ["quality", "testing"]),
    ("Управління", ["risk-change", "jira", "dispatcher-cabinet"]),
]


def sidebar(active: str) -> str:
    """Світла компактна панель: спринти й звіти — чипами, розділи — згорнутими групами."""
    def chip(href: str, label: str, is_active: bool) -> str:
        cls = "nav-chip is-active" if is_active else "nav-chip"
        return f'<a class="{cls}" href="{esc(href)}">{esc(label)}</a>'

    sprint_chips = "".join(chip(f"sprint-{sp['n']}.html", str(sp["n"]), active == f"sprint-{sp['n']}") for sp in SPRINTS)
    report_chips = "".join(chip(f"report-{sp['n']}.html", str(sp["n"]), active == f"report-{sp['n']}") for sp in SPRINTS)
    blocks = [
        '<a class="sidebar__brand" href="../../index.html"><span class="sidebar__mark">Р</span>'
        '<span><span class="sidebar__title">Розклад ЧНУ</span>'
        '<span class="sidebar__sub">Документація проєкту</span></span></a>',
        '<nav class="sidebar__nav" aria-label="Документація">',
        '<a class="nav-link" href="../../index.html">Огляд проєкту</a>',
        nav_link("ocinyuvannia", "Оцінювання · усі пункти", active).replace("<a ", '<a class="nav-link" ', 1).replace('class="nav-link" class="is-active"', 'class="nav-link is-active"'),
        f'<div class="nav-row"><span class="nav-row__label">Спринти</span><div class="nav-chips">{sprint_chips}</div></div>',
        f'<div class="nav-row"><span class="nav-row__label">Звіти</span><div class="nav-chips">{report_chips}</div></div>',
        nav_link("reporting", "Як звітувати", active).replace("<a ", '<a class="nav-link" ', 1).replace('class="nav-link" class="is-active"', 'class="nav-link is-active"'),
    ]
    for title, slugs in NAV_SECTIONS:
        is_here = active in slugs
        links = "".join(
            nav_link(slug, BY_SLUG[slug]["title"], active, external=(slug == "wireframes"))
            .replace("<a ", '<a class="nav-sub" ', 1)
            .replace('class="nav-sub" class="is-active"', 'class="nav-sub is-active"')
            for slug in slugs
        )
        blocks.append(
            f'<details class="nav-group"{" open" if is_here else ""}><summary>{esc(title)}</summary>'
            f'<div class="nav-group__links">{links}</div></details>'
        )
    blocks.append("</nav>")
    return "\n".join(blocks)


def page(title: str, active: str, body: str, *, eyebrow: str = "Документація", lead: str = "",
         crumbs: str = "", wide: bool = False, show_head: bool = True) -> str:
    content_class = "content content--wide" if wide else "content"
    head = ""
    if show_head:
        head = f"""<div class="page-head">
<p class="eyebrow">{esc(eyebrow)}</p>
<h1>{esc(title)}</h1>
{('<p class="page-head__lead">' + lead + '</p>') if lead else ''}
</div>"""
    return f"""<!doctype html>
<html lang="uk" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Документація проєкту</title>
<meta name="description" content="{esc(title)} — сторінка підсумкової документації проєкту «Розклад ЧНУ»: системи управління та відображення навчального розкладу.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Playfair+Display:wght@600;700;800;900&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="site.css?v={items_build.ASSET_V}">
</head>
<body>
<a class="skip-link" href="#main">Перейти до змісту</a>
<div class="site">
<aside class="sidebar">
{sidebar(active)}
</aside>
<div class="main">
<header class="topbar">
<div class="topbar__crumbs"><a href="../../index.html">Документація</a> / {esc(crumbs or title)}</div>
<div class="topbar__actions">
<button class="btn btn--ghost btn--sm" type="button" data-print>Друк</button>
<button class="btn btn--ghost btn--sm btn--menu" type="button" data-menu-toggle aria-expanded="false">Меню</button>
</div>
</header>
<main class="{content_class}" id="main">
{head}
<div class="prose">
{body}
</div>
<footer class="site-footer">
<span>Документація проєкту «Розклад ЧНУ» · 18.11.2026</span>
<span><a href="../../index.html">Огляд</a> · <a href="jira.html">Jira</a> · <a href="quality.html">Якість</a></span>
</footer>
</main>
</div>
</div>
<script src="site.js?v={items_build.ASSET_V}"></script>
{items_build.MERMAID if 'class="mermaid"' in body else ''}
</body>
</html>
"""


def render_artifact(meta: dict) -> None:
    slug = meta["slug"]
    if "href" in meta:
        return
    src = SITE / meta["src"] if meta["src"].startswith("_src/") else ROOT / meta["src"]
    raw = src.read_text(encoding="utf-8")
    raw = strip_h1(raw)
    raw = raw.replace("03_stakeholder_onion.svg", "assets/stakeholder-onion.svg")
    body = items_build.md_to_html(raw)
    is_new = meta["src"].startswith("_src/")
    source = meta["src"].replace("_src/", "docs/site/_src/")
    note = (
        '<p class="source-note">Робочий документ підсумкової документації · 18.11.2026.</p>'
        if is_new
        else (
            f'<p class="source-note">Артефакт: <code>{esc(source)}</code>. '
            'Конвертовано у HTML 18.11.2026; зміст спринту збережено, актуальні '
            'уточнення — у пізніших сторінках.</p>'
        )
    )
    lead = meta["desc"]
    body = note + body
    html_doc = page(
        meta["title"], slug, body,
        eyebrow=f"Спринт {meta['sprint']} · {GROUPS[meta['group']]}",
        lead=lead,
        crumbs=meta["title"],
    )
    (SITE / f"{slug}.html").write_text(html_doc, encoding="utf-8")


def task_links(links) -> str:
    if not links:
        return "—"
    return '<div class="links">' + "".join(
        f'<a href="{esc(resolve(slug))}">{esc(label)}</a>'
        for slug, label in links
    ) + "</div>"


def render_sprint(sprint: dict) -> None:
    n = sprint["n"]
    doc_sprint = ITEMS[n]
    done, _partial, total = items_build.counts(doc_sprint)
    if total and done == total:
        count_status = "done"
    elif done:
        count_status = "partial"
    else:
        count_status = "todo"
    hero = f"""
<div class="sprint-hero">
  <div>
    <p class="eyebrow">Спринт {n} · {esc(sprint['dates'])}</p>
    <h1>{esc(sprint['title'])}</h1>
    <p>{esc(sprint['goal'])}</p>
    <div class="meta-row">{badge(sprint['status'])}{badge(count_status, f'{done} / {total} {plural_task(total)}')}</div>
  </div>
  <div class="sprint-hero__side">
    <div><b>{n}</b><span>спринт</span></div>
    <div><b>{done}/{total}</b><span>виконано</span></div>
    <div><b>{esc(sprint['dates'].split('–')[1] if '–' in sprint['dates'] else '')}</b><span>фініш</span></div>
  </div>
</div>
"""
    report_link = (
        f'<div class="callout callout--info"><strong>Звіт за етапом:</strong> '
        f'<a href="report-{n}.html">окрема сторінка звіту за Sprint {n} →</a>. '
        'Там критерії оцінювання, burndown, ретроспектива, внесок ролей і докази.</div>'
    )
    intro = "".join(f"<p>{esc(line)}</p>" for line in doc_sprint["intro"])
    body = hero + report_link
    body += f'<h2>Пункти оцінювання</h2><p class="ev-heading">{esc(doc_sprint["heading"])}</p>{intro}'
    body += '<p class="ev-hint">Список дослівно з документа курсу. Кожен пункт відкривається окремою сторінкою з результатом.</p>'
    body += items_build.sprint_list_html(doc_sprint, "p/", ITEMS)
    if sprint.get("outcomes"):
        body += '<h2>Що зроблено</h2><ul>' + "".join(f"<li>{esc(item)}</li>" for item in sprint["outcomes"]) + "</ul>"
    if sprint.get("increment"):
        body += f'<h2 id="increment">Інкремент</h2><div class="callout callout--ok">{esc(sprint["increment"])}</div>'
    if sprint.get("demo"):
        body += '<h2 id="demo">Демо-сценарій</h2><ol>' + "".join(f"<li>{esc(item)}</li>" for item in sprint["demo"]) + "</ol>"
    if sprint.get("defense"):
        body += '<h2 id="defense">Питання до захисту</h2><ul>' + "".join(f"<li>{esc(item)}</li>" for item in sprint["defense"]) + "</ul>"
    if sprint.get("retro"):
        body += '<h2 id="retro">Ретроспектива</h2><ul>' + "".join(f"<li>{esc(item)}</li>" for item in sprint["retro"]) + "</ul>"
    if sprint.get("session"):
        body += '<h2>Робоча сесія</h2><p>' + esc(sprint["session"]) + "</p>"
    # artifact links
    arts = [item for item in ARTIFACTS if item["sprint"] == n]
    if arts:
        body += '<h2>Артефакти спринту</h2><div class="grid grid--2">'
        for item in arts:
            href = item.get("href", item["slug"] + ".html")
            body += f'<a class="card card--link" href="{esc(href)}"><span class="card__kicker">Спринт {n}</span><h3>{esc(item["title"])}</h3><p>{esc(item["desc"])}</p><span class="arrow">Відкрити →</span></a>'
        body += "</div>"
    prev_link = f'<a href="sprint-{n-1}.html">← Спринт {n-1}</a>' if n > 0 else '<a href="../../index.html">← Огляд</a>'
    next_link = f'<a href="sprint-{n+1}.html">Спринт {n+1} →</a>' if n < 5 else '<a href="../../index.html">Огляд →</a>'
    body += f'<div class="pager">{prev_link}{next_link}</div>'
    html_doc = page(
        f"Спринт {n}. {sprint['title']}", f"sprint-{n}", body,
        eyebrow=f"Спринт {n} · {sprint['dates']}",
        lead="Завдання курсу, фактичний результат і посилання на артефакти.",
        crumbs=f"Спринт {n}",
        wide=True,
        show_head=False,
    )
    (SITE / f"sprint-{n}.html").write_text(html_doc, encoding="utf-8")


def render_report(n: int) -> None:
    sprint = SPRINTS[n]
    report = REPORTS[n]
    done, _partial, planned = items_build.counts(ITEMS[n])
    percent = round(done / planned * 100) if planned else 0
    status_label = "Підготовлено" if report["status"] == "prepared" else "У роботі"
    status_cls = "badge--done" if report["status"] == "prepared" else "badge--progress"
    hero = f"""
<div class="sprint-hero">
  <div>
    <p class="eyebrow">Звіт за Sprint {n} · {esc(sprint['dates'])}</p>
    <h1>Звіт за Sprint {n}</h1>
    <p>{esc(sprint['goal'])}</p>
    <div class="meta-row">
      <span class="badge {status_cls}">{esc(status_label)}</span>
      <span class="badge badge--gold">{esc(report['score'])}</span>
      <span class="badge">{done}/{planned} {plural_task(planned)}</span>
    </div>
  </div>
  <div class="sprint-hero__side">
    <div><b>{n}</b><span>етап</span></div>
    <div><b>{percent}%</b><span>беклогу</span></div>
    <div><b>{esc(report.get('score_short', report['score']))}</b><span>оцінка курсу</span></div>
  </div>
</div>
"""
    body = hero
    if report.get("note"):
        body += f'<div class="callout callout--info">{esc(report["note"])}</div>'
    body += '<h2>Що оцінює курс</h2><ol>'
    body += "".join(f"<li>{esc(item)}</li>" for item in REPORT_CRITERIA)
    body += "</ol>"
    body += '<h2>Пакет звіту</h2><table><thead><tr><th>Елемент</th><th>Де взяти</th></tr></thead><tbody>'
    package = [
        ("Sprint goal і межі", f'<a href="sprint-{n}.html">Сторінка Sprint {n}</a>'),
        ("Інкремент / демо", f'<a href="#result">Результат нижче</a>'),
        ("Беклог та оцінки", '<a href="backlog.html">Беклог</a>'),
        ("Якість і дефекти", '<a href="quality.html">Тест-план / дефекти</a>'),
        ("Burndown / прогрес", '<a href="#burndown">Розділ нижче</a>'),
        ("Ретроспектива", '<a href="#retro">Розділ нижче</a>'),
        ("Внесок ролей", '<a href="#contrib">Таблиця нижче</a>'),
        ("Докази", '<a href="#evidence">Картки нижче</a>'),
    ]
    for label, link in package:
        body += f"<tr><td>{label}</td><td>{link}</td></tr>"
    body += "</tbody></table>"

    body += f"""<h2 id="burndown">Burndown / прогрес</h2>
<div class="report-progress"><span style="width:{percent}%"></span></div>
<p><strong>{done} з {planned} {plural_task(planned)}</strong> ({percent}%). {esc(report['burndown'])}</p>
"""

    body += '<h2 id="result">Результат етапу</h2><ul>'
    body += "".join(f"<li>{esc(item)}</li>" for item in sprint["outcomes"])
    body += "</ul>"
    if sprint.get("increment"):
        body += f'<div class="callout callout--ok"><strong>Інкремент:</strong> {esc(sprint["increment"])}</div>'
    if sprint.get("demo"):
        body += '<h3>Демо</h3><ol>' + "".join(f"<li>{esc(item)}</li>" for item in sprint["demo"]) + "</ol>"

    body += '<h2 id="retro">Ретроспектива</h2><ul>'
    body += "".join(f"<li>{esc(item)}</li>" for item in sprint.get("retro", []))
    body += "</ul>"

    body += f'<h2>Якість і дефекти</h2><p>{esc(report["defects"])}</p>'
    body += '<p>Деталі: <a href="quality.html#bugs">дефекти</a>, <a href="quality.html#rtm">RTM</a>, <a href="testing.html">результати тестів</a>.</p>'

    body += '<h2 id="contrib">Внесок команди</h2><table><thead><tr><th>Учасник</th><th>Роль</th><th>Внесок</th></tr></thead><tbody>'
    for name, role, contribution in report["contributions"]:
        body += f"<tr><td><strong>{esc(name)}</strong></td><td>{esc(role)}</td><td>{esc(contribution)}</td></tr>"
    body += "</tbody></table>"

    body += '<h2 id="evidence">Докази</h2><div class="grid grid--2">'
    for slug in report["evidence"]:
        item = BY_SLUG[slug]
        body += f'<a class="card card--link" href="{esc(resolve(slug))}"><span class="card__kicker">Доказ</span><h4>{esc(item["title"])}</h4><p>{esc(item["desc"])}</p><span class="arrow">Відкрити →</span></a>'
    body += "</div>"


    prev_link = f'<a href="sprint-{n}.html">← Завдання Sprint {n}</a>'
    next_link = f'<a href="report-{n+1}.html">Звіт {n+1} →</a>' if n < 5 else '<a href="reporting.html">Усі звіти →</a>'
    body += f'<div class="pager">{prev_link}{next_link}</div>'

    html_doc = page(
        f"Звіт за Sprint {n}", f"report-{n}", body,
        eyebrow=f"Звітність · Sprint {n}",
        lead="Критерії, пакет звіту, прогрес, ретроспектива та докази.",
        crumbs=f"Звіт Sprint {n}",
        wide=True,
        show_head=False,
    )
    (SITE / f"report-{n}.html").write_text(html_doc, encoding="utf-8")


def render_hub() -> None:
    done_sprints = sum(1 for sprint in SPRINTS if sprint["status"] == "done")
    total_tasks = sum(items_build.counts(sprint)[2] for sprint in ITEMS)
    done_tasks = sum(items_build.counts(sprint)[0] for sprint in ITEMS)
    sprint_html = []
    for sprint in SPRINTS:
        n = sprint["n"]
        done = sum(1 for task in sprint["tasks"] if task["status"] == "done")
        dot_cls = "sprint-line__dot--done" if sprint["status"] == "done" else "sprint-line__dot--progress"
        tasks_html = "".join(
            f'<a href="docs/site/sprint-{n}.html#{esc(task["id"].lower())}">{esc(task["title"])}</a>'
            for task in sprint["tasks"][:3]
        )
        sprint_html.append(f"""
<div class="sprint-line">
  <div class="sprint-line__rail"><span class="sprint-line__dot {dot_cls}">{n}</span><span class="sprint-line__line"></span></div>
  <div class="sprint-line__card">
    <div class="card">
      <div class="sprint-line__top">
        <h3>Спринт {n}. {esc(sprint['title'])}</h3>
        {badge(sprint['status'])}
        <span class="sprint-line__dates">{esc(sprint['dates'])}</span>
      </div>
      <p class="sprint-line__goal">{esc(sprint['goal'])}</p>
      <div class="sprint-line__tasks">{tasks_html}<a href="docs/site/sprint-{n}.html">усі {len(sprint['tasks'])} {plural_task(len(sprint['tasks']))} →</a><a href="docs/site/report-{n}.html">звіт →</a></div>
      <div class="card__meta"><span class="badge">{done}/{len(sprint['tasks'])} виконано</span></div>
    </div>
  </div>
</div>""")
    artifact_html = []
    for item in ARTIFACTS:
        if item["slug"] == "wireframes":
            href = "docs/sprint-1/06_wireframes.html"
        else:
            href = f"docs/site/{item['slug']}.html"
        artifact_html.append(
            f'<a class="hub-artifact" href="{esc(href)}"><b>{esc(item["title"])}</b>'
            f'<span>Спринт {item["sprint"]} · {esc(GROUPS[item["group"]])}</span></a>'
        )
    report_html = []
    for sprint in SPRINTS:
        n = sprint["n"]
        rep = REPORTS[n]
        status = "Підготовлено" if rep["status"] == "prepared" else "У роботі"
        report_html.append(
            f'<a class="hub-artifact" href="docs/site/report-{n}.html"><b>Звіт Sprint {n}</b>'
            f'<span>{esc(rep["score"])} · {esc(status)}</span></a>'
        )
    source_links = """
<ul>
  <li><a href="https://docs.google.com/document/d/1DORZeJbJ1tQR6mxPuei0-59f8dHXNM6nmegT0kUlVgw/edit" target="_blank" rel="noopener">Оцінювання проєктної частини (спринт 0–5), ЗУД_26</a> — зовнішній Google Doc курсу.</li>
  <li><a href="https://moodle.chnu.edu.ua/course/view.php?id=6004" target="_blank" rel="noopener">Moodle: Управління IT-проєктами</a> — лекції, шаблони, дедлайни (лише перегляд).</li>
  <li><a href="tehnichne_zavdannya_online_rozklad.md">Технічне завдання v1.0</a> — локальний файл у корені репозиторію.</li>
  <li><a href="README.md">README проєкту</a> — запуск, тести, демо-доступи.</li>
</ul>
"""
    html_doc = f"""<!doctype html>
<html lang="uk" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Документація проєкту · Розклад ЧНУ</title>
<meta name="description" content="Підсумкова документація проєкту «Розклад ЧНУ»: спринти 0–5 системи управління та відображення навчального розкладу — вимоги, дизайн, архітектура, беклог, тестування та ризики.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Playfair+Display:wght@600;700;800;900&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="docs/site/site.css?v={items_build.ASSET_V}">
</head>
<body>
<a class="skip-link" href="#main">Перейти до змісту</a>
<header class="hub-header">
  <div class="hub-header__inner">
    <a class="hub-brand" href="index.html">
      <span class="hub-brand__mark">Р</span>
      <span><span class="hub-brand__title">Розклад ЧНУ</span><span class="hub-brand__sub">Документація · Спринти 0–5</span></span>
    </a>
    <nav class="hub-nav" aria-label="Розділи документації">
      <a href="#sprints">Спринти</a>
      <a href="#reports">Звіти</a>
      <a href="#artifacts">Артефакти</a>
      <a href="#process">Процес</a>
      <a href="#quality">Якість</a>
      <a href="#sources">Джерела</a>
      <a href="docs/site/deployment.html">Запуск застосунку →</a>
    </nav>
  </div>
</header>
<main class="hub-main" id="main">
  <section class="hub-hero">
    <div>
      <p class="eyebrow">Підсумкова документація · 08.12.2026</p>
      <h1>Проєкт, який можна <em>перевірити</em>, а не лише показати</h1>
      <p>Спринти 0–5, вимоги, дизайн, архітектура, беклог, тестування й ризики —
      в одному місці. Кожен пункт оцінювання курсу відкривається окремою
      сторінкою з результатом.</p>
      <div class="hub-actions">
        <a class="btn btn--primary" href="#sprints">Дивитися спринти</a>
        <a class="btn" href="docs/site/sprint-5.html">Sprint 5 · демо</a>
        <a class="btn btn--ghost" href="docs/site/deployment.html">Як запустити застосунок</a>
      </div>
      <p class="hub-hero__hint">Після <code>docker compose up</code> застосунок доступний
      локально за адресою <code>http://localhost:5180</code>.</p>
    </div>
    <div class="hub-stats" role="group" aria-label="Статистика">
      <div class="hub-stat"><b>{done_sprints}/6</b><span>спринтів завершено</span></div>
      <div class="hub-stat"><b>{done_tasks}/{total_tasks}</b><span>пунктів оцінювання виконано</span></div>
      <div class="hub-stat"><b>535</b><span>backend тестів</span></div>
      <div class="hub-stat"><b>85</b><span>frontend тестів</span></div>
      <div class="hub-stat"><b>6</b><span>звітів за етапами</span></div>
      <div class="hub-stat"><b>{len(ARTIFACTS)}</b><span>артефактів</span></div>
    </div>
  </section>

  <section class="hub-section" id="sprints">
    <div class="hub-section__head">
      <div><p class="eyebrow">Оцінювання проєктної частини</p><h2>Спринти 0–5</h2></div>
      <p>Пункти дослівно з документа курсу. Натисніть на будь-який, щоб відкрити
      окрему сторінку з тим, що зроблено, прийнято і які були проблеми.</p>
    </div>
    <div class="ev-all">
      {items_build.evaluation_section(ITEMS, "docs/site/p/", "docs/site/", collapsed=True)}
    </div>
  </section>

  <section class="hub-section" id="reports">
    <div class="hub-section__head">
      <div><p class="eyebrow">Звітність</p><h2>Кожен етап — окремий звіт</h2></div>
      <p>Звіт за Sprint Review: беклог, інкремент, якість, burndown, ретроспектива
      й внесок ролей. Sprint 0 оцінюється в межах Sprint 1; Sprint 1–5 — по 4 бали.</p>
    </div>
    <div class="hub-artifacts">{''.join(report_html)}</div>
    <p style="margin-top:14px"><a class="btn btn--ghost btn--sm" href="docs/site/reporting.html">Як звітувати за курсом →</a></p>
  </section>

  <section class="hub-section" id="artifacts">
    <div class="hub-section__head">
      <div><p class="eyebrow">Артефакти</p><h2>Усе, що можна перевірити</h2></div>
      <p>Концепція, вимоги, дизайн, архітектура, беклог, тести, ризики, Jira-мапінг.
      Відкривайте з будь-якого пункту спринту або звідси.</p>
    </div>
    <div class="hub-artifacts">
      {''.join(artifact_html)}
    </div>
  </section>

  <section class="hub-section" id="process">
    <div class="hub-section__head">
      <div><p class="eyebrow">Процес</p><h2>Scrum, комунікації, Jira</h2></div>
      <p>Team 5: Team Lead/Backend, UI/UX, BA, Full-Stack. Комунікація — async-first.
      Робочі сесії, письмові рішення й журнал змін.</p>
    </div>
    <div class="grid grid--3">
      <a class="card card--link" href="docs/site/team.html"><span class="card__kicker">Люди</span><h3>Команда та ролі</h3><p>Склад Team 5: хто відповідає за PM, БА, дизайн, код, QA і DevOps.</p><span class="arrow">Відкрити →</span></a>
      <a class="card card--link" href="docs/site/communication.html"><span class="card__kicker">Комунікації</span><h3>Робочі сесії та рішення</h3><p>Канали, сесії, інтерв'ю, журнал рішень.</p><span class="arrow">Відкрити →</span></a>
      <a class="card card--link" href="docs/site/jira.html"><span class="card__kicker">Jira</span><h3>Jira та Scrum</h3><p>Company-managed Scrum, епіки, історії, Confluence.</p><span class="arrow">Відкрити →</span></a>
    </div>
  </section>

  <section class="hub-section" id="quality">
    <div class="hub-section__head">
      <div><p class="eyebrow">Якість</p><h2>Докази, а не обіцянки</h2></div>
      <p>Тести, RTM, DoD, Docker, ручні сценарії.</p>
    </div>
    <div class="grid grid--3">
      <a class="card card--link" href="docs/site/quality.html"><span class="card__kicker">QA</span><h3>Тест-план і RTM</h3><p>15 вимог, 12 кейсів, чек-листи, 6 закритих дефектів.</p><span class="arrow">Відкрити →</span></a>
      <a class="card card--link" href="docs/site/testing.html"><span class="card__kicker">Результати</span><h3>535 + 85 тестів</h3><p>Backend/frontend, ручний прогін, DoD і відомі обмеження.</p><span class="arrow">Відкрити →</span></a>
      <a class="card card--link" href="docs/site/deployment.html"><span class="card__kicker">DevOps</span><h3>Docker і демо</h3><p>Web, API, Postgres, Redis; міграції, healthchecks, том даних.</p><span class="arrow">Відкрити →</span></a>
    </div>
  </section>

  <section class="hub-section" id="sources">
    <div class="hub-section__head">
      <div><p class="eyebrow">Джерела</p><h2>На чому це побудовано</h2></div>
      <p>Курс, ТЗ і репозиторій. Зовнішні матеріали не копіювалися в репозиторій.</p>
    </div>
    <div class="card">
      {source_links}
    </div>
  </section>

  <footer class="hub-footer">
    <span>Інформаційна система управління та відображення навчального розкладу · ЧНУ</span>
    <span>Документація · 18.11.2026 · <a href="README.md">README</a></span>
  </footer>
</main>
<script src="docs/site/site.js?v={items_build.ASSET_V}"></script>
</body>
</html>
"""
    (ROOT / "index.html").write_text(html_doc, encoding="utf-8")


def render_evaluation() -> None:
    body = (
        '<p class="ev-hint">Структура повторює документ курсу «Оцінювання проєктної частини». '
        'Натисніть на пункт, щоб відкрити його сторінку з результатом.</p>'
        + items_build.evaluation_section(ITEMS, "p/", "")
    )
    html_doc = page(
        "Оцінювання проєктної частини", "ocinyuvannia", body,
        eyebrow="Спринти 0–5",
        lead="Усі пункти спринтів дослівно з документа курсу, кожен — окрема сторінка.",
        crumbs="Оцінювання",
        wide=True,
    )
    (SITE / "ocinyuvannia.html").write_text(html_doc, encoding="utf-8")


def main() -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    items_build.build(ITEMS)
    render_evaluation()
    for meta in ARTIFACTS:
        render_artifact(meta)
    for sprint in SPRINTS:
        render_sprint(sprint)
        render_report(sprint["n"])
    render_hub()
    print(f"Built {len(ARTIFACTS)} artifacts, {len(SPRINTS)} sprints, {len(REPORTS)} reports, hub")


if __name__ == "__main__":
    main()
