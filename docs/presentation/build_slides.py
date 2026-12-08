"""Збірка презентації для Лаби 8 (захист курсового проєкту «Розклад ЧНУ»).

Запуск (потрібні python-pptx і Pillow):

    python -m venv .venv-pptx
    .venv-pptx/Scripts/pip install python-pptx
    .venv-pptx/Scripts/python docs/presentation/build_slides.py

Результат: docs/presentation/slides.pptx. Скріншоти беруться з
docs/site/assets/screens. Усі факти — з репозиторію; схеми (конфлікт, Excel,
архітектура) намальовані фігурами, а не скріншотами.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
SCREENS = ROOT / "docs" / "site" / "assets" / "screens"
OUT = Path(__file__).resolve().parent / "slides.pptx"

NAVY = RGBColor(0x16, 0x32, 0x4F)
GOLD = RGBColor(0xB9, 0x83, 0x36)
BG = RGBColor(0xFB, 0xF9, 0xF4)
INK = RGBColor(0x1F, 0x29, 0x37)
GREY = RGBColor(0x5B, 0x66, 0x74)
TINT = RGBColor(0xE8, 0xED, 0xF3)
GOLD_TINT = RGBColor(0xF3, 0xE7, 0xD3)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RED = RGBColor(0xA6, 0x3A, 0x32)
GREEN = RGBColor(0x2F, 0x6F, 0x56)
LINE = RGBColor(0xC9, 0xCF, 0xD8)

HEAD_FONT = "Georgia"
BODY_FONT = "Calibri"

SW, SH = 13.333, 7.5
WARNINGS: list[str] = []

prs = Presentation()
prs.slide_width = Inches(SW)
prs.slide_height = Inches(SH)
BLANK = prs.slide_layouts[6]


# ---------------------------------------------------------------- helpers


def estimate_lines(text: str, width_in: float, size: float) -> int:
    chars = max(1, int(width_in * 72 / (size * 0.50)))
    lines = 0
    for part in text.split("\n"):
        lines += max(1, -(-len(part) // chars))
    return lines


def check_fit(label: str, paras, w: float, h: float) -> None:
    total = 0.0
    for text, size in paras:
        total += estimate_lines(text, w - 0.2, size) * size * 1.22 / 72 + 0.05
    if total > h + 0.05:
        WARNINGS.append(f"{label}: ~{total:.2f}in > {h:.2f}in")


def set_bg(slide, color) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def rect(slide, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.RECTANGLE, lw=1.0):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(lw)
    s.shadow.inherit = False
    return s


def text(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, align=PP_ALIGN.LEFT,
         label="", shape=None, margin=0.08):
    """paras: список (текст, розмір, жирний, колір[, шрифт])."""
    box = shape if shape is not None else slide.shapes.add_textbox(
        Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    first = True
    sizes = []
    for item in paras:
        t, size, bold, color = item[:4]
        font = item[4] if len(item) > 4 else BODY_FONT
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = align
        p.space_after = Pt(4)
        r = p.add_run()
        r.text = t
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        r.font.name = font
        sizes.append((t, size))
    check_fit(label or paras[0][0][:30], sizes, w, h)
    return box


def bullets(slide, x, y, w, h, items, size=22, color=INK, gap=8, label=""):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.08)
    sizes = []
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        m = p.add_run()
        m.text = "▪  "
        m.font.size = Pt(size)
        m.font.color.rgb = GOLD
        m.font.name = BODY_FONT
        r = p.add_run()
        r.text = item
        r.font.size = Pt(size)
        r.font.color.rgb = color
        r.font.name = BODY_FONT
        sizes.append(("▪  " + item, size))
    check_fit(label or items[0][:30], [(t, s) for t, s in sizes], w, h - 0.0)
    return box


def new_slide(title: str, notes: str, kicker: str = "", dark=False):
    s = prs.slides.add_slide(BLANK)
    set_bg(s, NAVY if dark else BG)
    if not dark:
        rect(s, 0, 0, SW, 0.12, fill=NAVY)
        if kicker:
            text(s, 0.6, 0.3, 8, 0.35, [(kicker.upper(), 13, True, GOLD)], label="kicker")
        text(s, 0.6, 0.62, 12.1, 0.9, [(title, 34, True, NAVY, HEAD_FONT)], label="title " + title)
        rect(s, 0.68, 1.5, 1.1, 0.05, fill=GOLD)
        # футер
        text(s, 0.6, 7.05, 8, 0.3, [("Розклад ЧНУ · Team 5", 11, False, GREY)], label="footer")
        text(s, 11.9, 7.05, 0.85, 0.3, [(str(len(prs.slides)), 11, False, GREY)],
             align=PP_ALIGN.RIGHT, label="num")
    s.notes_slide.notes_text_frame.text = notes
    return s


def picture(slide, source, x, y, w, h, crop=None, border=True):
    """Вписує зображення у рамку (x,y,w,h) зі збереженням пропорцій, по центру."""
    img = Image.open(source if not isinstance(source, str) else source).convert("RGB")
    if crop:
        l, t, r, b = crop
        img = img.crop((l, t, r, b))
    iw, ih = img.size
    scale = min(w / iw, h / ih)
    dw, dh = iw * scale, ih * scale
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    px, py = x + (w - dw) / 2, y + (h - dh) / 2
    pic = slide.shapes.add_picture(buf, Inches(px), Inches(py), Inches(dw), Inches(dh))
    if border:
        pic.line.color.rgb = LINE
        pic.line.width = Pt(1)
    return pic, (px, py, dw, dh)


def caption(slide, x, y, w, t):
    text(slide, x, y, w, 0.4, [(t, 13, False, GREY)], align=PP_ALIGN.CENTER, label="cap " + t)


def card(slide, x, y, w, h, head, body, head_color=NAVY, fill=WHITE, body_size=17, head_size=20):
    rect(slide, x, y, w, h, fill=fill, line=LINE)
    rect(slide, x, y, 0.08, h, fill=GOLD)
    text(slide, x + 0.2, y + 0.12, w - 0.3, 0.5, [(head, head_size, True, head_color)],
         label="card head " + head)
    text(slide, x + 0.2, y + 0.65, w - 0.3, h - 0.75, [(body, body_size, False, INK)],
         label="card body " + head)


def arrow(slide, x, y, w=0.4, h=0.3, color=GOLD):
    return rect(slide, x, y, w, h, fill=color, shape=MSO_SHAPE.RIGHT_ARROW)


def S(name: str) -> Path:
    return SCREENS / name


# ------------------------------------------------------------------ 1 титул
s = new_slide("", dark=True, notes=(
    "Говорить: Загул Іван (Team Lead). ~20 с.\n"
    "Вітаємо комісію, називаємо проєкт і команду. Одне речення: це вебзастосунок, де диспетчери "
    "складають і перевіряють розклад, а студенти й викладачі бачать його актуальним на комп'ютері "
    "й телефоні та вивантажують в Excel для друку. Підкресліть: це MVP, навчальний проєкт, "
    "у реальному університеті не впроваджений."))
rect(s, 0, 0, 0.35, SH, fill=GOLD)
text(s, 1.0, 1.0, 11, 0.4, [("ЛАБА 8 · ЗАХИСТ КУРСОВОГО КОМАНДНОГО ПРОЄКТУ", 15, True, GOLD)])
text(s, 1.0, 1.6, 11.3, 2.0, [("Інформаційна система управління та відображення навчального розкладу",
                              40, True, WHITE, HEAD_FONT)], label="title slide")
text(s, 1.0, 3.75, 11, 0.5, [("«Розклад ЧНУ» · Online Schedule Platform", 22, False, GOLD_TINT)])
rect(s, 1.08, 4.45, 1.4, 0.05, fill=GOLD)
text(s, 1.0, 4.7, 11.5, 1.8, [
    ("Team 5", 20, True, WHITE),
    ("Загул Іван · Кісель Наталія · Катриніна Наталія · Новицький Олександр", 18, False, WHITE),
    ("Ментор: Зацерковний Іван", 16, False, GOLD_TINT),
], label="team")
text(s, 1.0, 6.7, 8, 0.4, [("Грудень 2026", 14, False, GOLD_TINT)])

# ---------------------------------------------------------------- 2 проблема
s = new_slide("Розклад у файлах: проблеми", kicker="Проблема", notes=(
    "Говорить: Кісель Наталія (Business Analyst). ~40 с.\n"
    "Опираємося на концепцію продукту зі спринту 0. Розклад живе в розрізнених Excel/Word-файлах. "
    "Три болі: (1) конфлікти групи, викладача й аудиторії знаходять постфактум; (2) заміни й "
    "перенесення губляться між версіями; (3) аудиторії записані по-різному (А.203А, А203А, А-203А), "
    "а журналу «хто що змінив» немає. Зауваження: це проблема за аналізом стейкголдерів і ТЗ; "
    "реальних даних замовника в нас немає, це позначено як припущення й ризик R-02."))
card(s, 0.6, 1.9, 3.9, 3.6, "Конфлікти постфактум",
     "Той самий викладач або аудиторія в двох місцях. Це видно, коли розклад уже роздали.", body_size=22, head_size=22)
card(s, 4.72, 1.9, 3.9, 3.6, "Зміни губляться",
     "Заміни, перенесення й скасування на конкретну дату розходяться між версіями файлів.", body_size=22, head_size=22)
card(s, 8.84, 1.9, 3.9, 3.6, "Немає історії",
     "Аудиторії пишуть по-різному (А.203А, А203А), а хто і що змінив — невідомо.", body_size=22, head_size=22)
rect(s, 0.6, 5.85, 12.14, 0.85, fill=NAVY)
text(s, 0.8, 5.9, 11.8, 0.75, [("Розклад — це не таблиця, а модель з правилами: парність тижнів, потоки, підгрупи, винятки.",
                               20, False, WHITE)], anchor=MSO_ANCHOR.MIDDLE, label="problem strip")

# ---------------------------------------------------------------- 3 рішення
s = new_slide("Рішення: один джерело правди", kicker="Рішення і цінність", notes=(
    "Говорить: Кісель Наталія. ~40 с.\n"
    "Запропонували вебзастосунок з п'ятьма опорами. 1) Заняття як модель: дисципліна + тип + групи/"
    "підгрупи/потоки + викладачі + аудиторії + день + пара + парність. 2) Конфлікти виявляються "
    "й пояснюються до збереження; свідомо зберегти попри конфлікт можна лише з правом і письмовою "
    "причиною, яка потрапляє в журнал. 3) Правильний календар: тижні й парність від початку семестру. "
    "4) Excel «як для друку». 5) Швидкий перегляд без входу, зокрема на телефоні. "
    "Не обіцяємо цифр впровадження: це MVP."))
items = [
    ("Модель, а не таблиця", "Група, підгрупа, потік, викладачі, аудиторії, парність тижнів."),
    ("Конфлікти з поясненням", "Блокує збереження; override лише з правом і причиною."),
    ("Календар і зміни на дату", "Парність від початку семестру; заміна, перенесення, скасування."),
    ("Excel як на папері", "Непарний і парний тиждень в одній клітинці, об'єднання потоків."),
    ("Перегляд без входу", "Студент відкриває розклад групи за кілька секунд, і з телефона."),
]
y = 1.85
for i, (h_, b_) in enumerate(items):
    rect(s, 0.6, y, 0.7, 0.78, fill=NAVY)
    text(s, 0.6, y, 0.7, 0.78, [(str(i + 1), 26, True, GOLD, HEAD_FONT)],
         anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)
    rect(s, 1.3, y, 11.44, 0.78, fill=WHITE, line=LINE)
    text(s, 1.45, y, 4.4, 0.78, [(h_, 20, True, NAVY)], anchor=MSO_ANCHOR.MIDDLE, label="sol " + h_)
    text(s, 5.9, y, 6.8, 0.78, [(b_, 17, False, INK)], anchor=MSO_ANCHOR.MIDDLE, label="sol b " + h_)
    y += 0.97

# ---------------------------------------------------------------- 4 користувачі
s = new_slide("Хто користується і що може", kicker="Користувачі та ролі", notes=(
    "Говорить: Катриніна Наталія (UI/UX). ~35 с.\n"
    "Студент і викладач відкривають розклад без входу, лише читання. Роль «викладач» в системі "
    "має право перегляду. Диспетчер складає розклад: створення, перенесення, скасування, override, "
    "експорт. Адміністратор кафедри керує кафедрою, викладачами й групами та своїми викладачами; "
    "адміністратор факультету додатково має повний доступ до розкладу у своєму факультеті. "
    "Головний адміністратор бачить усе й керує користувачами; суперадміністратор має всі права, "
    "зокрема ролі й налаштування. Права перевіряються на сервері, інтерфейс лише ховає зайве."))
rows = [
    ("Студент", "без входу", "дивиться розклад групи, підгрупи, потоку", TINT),
    ("Викладач", "роль teacher", "перегляд розкладу (без редагування)", TINT),
    ("Диспетчер", "рівень 40", "складає розклад, зміни на дату, override, Excel", GOLD_TINT),
    ("Адмін кафедри", "рівень 40", "кафедра, викладачі, групи, дисципліни", GOLD_TINT),
    ("Адмін факультету", "рівень 60", "розклад і довідники свого факультету, користувачі нижче", GOLD_TINT),
    ("Головний адмін", "рівень 80", "уся система, користувачі й журнал дій", GOLD_TINT),
    ("Суперадмін", "рівень 100", "усі права: ролі, налаштування", NAVY),
]
y = 1.8
for name, lvl, desc, col in rows:
    fg = WHITE if col == NAVY else INK
    rect(s, 0.6, y, 12.14, 0.64, fill=col)
    text(s, 0.75, y, 3.0, 0.64, [(name, 20, True, fg if col == NAVY else NAVY)],
         anchor=MSO_ANCHOR.MIDDLE, label="role " + name)
    text(s, 3.75, y, 1.9, 0.64, [(lvl, 15, False, GOLD if col == NAVY else GREY)],
         anchor=MSO_ANCHOR.MIDDLE, label="lvl " + name)
    text(s, 5.7, y, 7.0, 0.64, [(desc, 17, False, fg)], anchor=MSO_ANCHOR.MIDDLE, label="rd " + name)
    y += 0.74

# ---------------------------------------------------------------- 5 публічний розклад
s = new_slide("Публічний розклад: комп'ютер і телефон", kicker="Ключові функції · 1", notes=(
    "Говорить: Катриніна Наталія. ~25 с.\n"
    "Скріншот реального застосунку. Ліворуч десктоп: група КН-321, вибір дня, перемикач "
    "«день/тиждень», фільтр підгрупи, позначка «Непарний» і номер навчального тижня. Картка пари: "
    "час, тип (колір), дисципліна, викладач, аудиторія з корпусом і поверхом, потік або підгрупа. "
    "Пара, що триває зараз, підсвічується. Праворуч той самий екран на телефоні. Вхід не потрібен."))
picture(s, S("public-week.png"), 0.6, 1.75, 8.3, 4.95)
caption(s, 0.6, 6.68, 8.3, "Комп'ютер: розклад групи на день")
picture(s, S("public-mobile.png"), 9.3, 1.75, 3.0, 4.95, crop=(0, 0, 780, 1900))
caption(s, 9.0, 6.68, 3.6, "Телефон: без входу, день і тиждень")

# ---------------------------------------------------------------- 6 адмінка
s = new_slide("Адмінка: усі заняття одним списком", kicker="Ключові функції · 2", notes=(
    "Говорить: Катриніна Наталія (UI/UX; список і фільтри — її дизайн-рішення). ~30 с.\n"
    "Рішення CH-03: редактор — це список, а не календар, бо так швидше шукати й фільтрувати. "
    "Усі заняття семестру завантажуються один раз, фільтри працюють локально, тому сервер не "
    "навантажується на кожне натискання. Фільтри: факультет, день, група, викладач, тип, тиждень, "
    "аудиторія; рядок пошуку. У випадних списках теж є пошук (на скріншоті праворуч шукаємо "
    "викладача за «ко»). Пагінація, кнопка «Дії» на кожному занятті. Показуємо: 60 занять, "
    "демо-дані."))
picture(s, S("admin-schedule.png"), 0.6, 1.75, 7.4, 4.9, crop=(40, 290, 1240, 1000))
caption(s, 0.6, 6.68, 7.4, "Список занять і фільтри")
picture(s, S("admin-filter-open.png"), 8.2, 1.75, 4.55, 3.2, crop=(560, 430, 1250, 860))
caption(s, 8.2, 4.95, 4.55, "Пошук усередині фільтра «Викладач»")
bullets(s, 8.2, 5.45, 4.55, 1.5, ["7 фільтрів і пошук", "Фільтри працюють локально"], size=18, label="adm b")

# ---------------------------------------------------------------- 7 конфлікти
s = new_slide("Конфлікти й override з причиною", kicker="Ключові функції · 3", notes=(
    "Говорить: Загул Іван (Backend). ~40 с.\n"
    "Схема, не скріншот. Конфлікт: збігаються семестр, день, пара, перетинається парність і є "
    "спільний ресурс. Парність: непарний+парний не конфліктують, «щотижня» конфліктує з будь-яким. "
    "Викладач і аудиторія дають ERROR: збереження заблоковано. Група й підгрупа дають WARNING. "
    "Побачити ERROR і все ж зберегти можна лише з правом schedule.override_conflict і письмовою "
    "причиною; причина й автор потрапляють у журнал дій. Це відповідає ціли BO-5: 100% override "
    "мають причину й автора. Тести: test_conflicts_service.py."))
steps = [
    ("1. Збереження заняття", "Диспетчер натискає «Зберегти»", NAVY),
    ("2. Перевірка конфліктів", "семестр · день · пара · парність · ресурс", NAVY),
    ("3. Результат", "ERROR блокує, WARNING попереджає", GOLD),
]
x = 0.6
for i, (h_, b_, col) in enumerate(steps):
    sh = rect(s, x, 1.9, 3.7, 1.5, fill=col)
    text(s, x, 1.95, 3.7, 1.4, [(h_, 20, True, WHITE), (b_, 15, False, WHITE)],
         anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, label="step " + h_)
    if i < 2:
        arrow(s, x + 3.78, 2.5, 0.4, 0.32)
    x += 4.2
card(s, 0.6, 3.75, 5.9, 1.45, "ERROR: викладач або аудиторія",
     "Збереження заблоковано. Лише з правом override і причиною.", head_color=RED, body_size=17)
card(s, 6.84, 3.75, 5.9, 1.45, "WARNING: група або підгрупа",
     "Система попереджає й пояснює, що саме збіглося.", head_color=GOLD, body_size=17)
rect(s, 0.6, 5.5, 12.14, 1.2, fill=GOLD_TINT, line=GOLD)
text(s, 0.8, 5.55, 11.8, 1.1, [
    ("Override = право schedule.override_conflict + письмова причина", 20, True, NAVY),
    ("Причина й автор записуються в журнал дій. Парність: непарний + парний не конфліктують.",
     16, False, INK)], anchor=MSO_ANCHOR.MIDDLE, label="override strip")

# ---------------------------------------------------------------- 8 зміни на дату
s = new_slide("Зміни на дату без правки базового розкладу", kicker="Ключові функції · 4", notes=(
    "Говорить: Новицький Олександр. ~30 с.\n"
    "Базовий розклад не чіпаємо; виняток діє лише на вказану дату. У моделі чотири дії: CANCEL, "
    "MOVE, REPLACE, ADD. В інтерфейсі: Керування, вкладка «Зміни на дату» (/changes): тижнева "
    "сітка групи, у картці заняття «Дії», потім «Заміна / перенесення». Скріншот діалогу: "
    "Скасувати / Заміна / Перенести плюс причина; причина йде в журнал аудиту й показується "
    "студентам. Студент бачить зміну на картці: скасована закреслена з причиною, перенесена "
    "показується як «було»/«стало». ЧЕСНО: додаткова пара (ADD) в інтерфейсі поки відсутня, "
    "лише через API. Для інших дій діє унікальність на дату (міграція 0006). "
    "Тести: test_schedule_changes_api.py."))
four = [
    ("Скасування", "CANCEL", "Картка закреслена, видно причину.", RED),
    ("Перенесення", "MOVE", "Нова дата, пара чи аудиторія.", NAVY),
    ("Заміна", "REPLACE", "Інший викладач або аудиторія на цю дату.", GREEN),
    ("Додаткова пара", "ADD", "Лише через API; у формі ще немає.", GOLD),
]
for i, (h_, code, b_, col) in enumerate(four):
    x = 0.6 + (i % 2) * 3.05
    y = 1.85 + (i // 2) * 2.15
    rect(s, x, y, 2.9, 2.0, fill=WHITE, line=LINE)
    rect(s, x, y, 2.9, 0.1, fill=col)
    text(s, x + 0.1, y + 0.2, 2.7, 0.5, [(h_, 20, True, NAVY)], label="chg " + h_)
    text(s, x + 0.1, y + 0.7, 2.7, 0.35, [(code, 14, True, col)], label="code " + code)
    text(s, x + 0.1, y + 1.05, 2.7, 0.9, [(b_, 16, False, INK)], label="chb " + h_)
picture(s, S("admin-change-form.png"), 6.85, 1.85, 5.9, 3.95)
caption(s, 6.85, 5.75, 5.9, "Керування, Зміни на дату: діалог «Заміна / перенесення»")
rect(s, 0.6, 6.2, 12.14, 0.7, fill=NAVY)
text(s, 0.8, 6.22, 11.8, 0.66, [("Базовий розклад не змінюється: виняток діє лише на дату, причина видна студентам.",
                               18, False, WHITE)], anchor=MSO_ANCHOR.MIDDLE, label="chg strip")

# ---------------------------------------------------------------- 9 Excel
s = new_slide("Excel як паперовий розклад", kicker="Ключові функції · 5", notes=(
    "Говорить: Загул Іван. ~30 с.\n"
    "Ліворуч схема сітки (ілюстрація, не скріншот Excel). Кожна пара займає два рядки: верхній — "
    "непарний тиждень, нижній — парний. Якщо пара щотижня, клітинки двох рядків об'єднуються. "
    "Потокова лекція об'єднується по горизонталі на всі групи потоку. Орієнтація Landscape, шапка "
    "повторюється на сторінках. Захист: значення, що починаються з «=», «+», «-», «@», "
    "екрануються, щоб у файл не потрапили формули. Приклад файлу: docs/site/assets/files/rozklad-fmi-priklad.xlsx. "
    "Праворуч сторінка «Експорт» у застосунку."))
# схема сітки: таблиця
rows_n, cols_n = 5, 5
tbl_shape = s.shapes.add_table(rows_n, cols_n, Inches(0.6), Inches(1.85), Inches(7.2), Inches(3.25))
tbl = tbl_shape.table
tbl_shape._element.graphic.graphicData.tbl[0][-1].text = "{5940675A-B579-460E-94D1-54222C63F5DA}"
widths = [1.1, 1.0, 1.7, 1.7, 1.7]
for i, wv in enumerate(widths):
    tbl.columns[i].width = Inches(wv)
for r in range(rows_n):
    tbl.rows[r].height = Inches(0.65)
data = {
    (0, 0): "День", (0, 1): "Пара", (0, 2): "Група 121", (0, 3): "Група 122", (0, 4): "Група 125",
    (1, 0): "Вівторок", (1, 1): "4 пара",
    (1, 2): "Алгоритми\n(непарний)", (2, 2): "ОС\n(парний)",
    (1, 3): "Мережі\n(щотижня)",
    (1, 4): "Бази даних\n(лише непарний)", (2, 4): "",
    (3, 0): "Середа", (3, 1): "5 пара",
    (3, 2): "Фізика, лекція: потік КН-1 (усі групи)",
}
for r in range(rows_n):
    for c in range(cols_n):
        cell = tbl.cell(r, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if r == 0 else (TINT if c < 2 else WHITE)
        cell.margin_left = cell.margin_right = Inches(0.05)
        cell.margin_top = cell.margin_bottom = Inches(0.02)
# об'єднання
tbl.cell(1, 0).merge(tbl.cell(2, 0))
tbl.cell(1, 1).merge(tbl.cell(2, 1))
tbl.cell(1, 3).merge(tbl.cell(2, 3))
tbl.cell(3, 0).merge(tbl.cell(4, 0))
tbl.cell(3, 1).merge(tbl.cell(4, 1))
tbl.cell(3, 2).merge(tbl.cell(4, 4))
for (r, c), t in data.items():
    cell = tbl.cell(r, c)
    cell.text = t
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    for p in cell.text_frame.paragraphs:
        p.alignment = PP_ALIGN.CENTER
        for run in p.runs:
            run.font.size = Pt(13)
            run.font.name = BODY_FONT
            run.font.bold = r == 0 or c < 2
            run.font.color.rgb = WHITE if r == 0 else INK
tbl.cell(3, 2).fill.solid()
tbl.cell(3, 2).fill.fore_color.rgb = GOLD_TINT
tbl.cell(1, 3).fill.solid()
tbl.cell(1, 3).fill.fore_color.rgb = GOLD_TINT
text(s, 0.6, 5.35, 7.2, 1.4, [
    ("Верхній рядок: непарний тиждень, нижній: парний. «Щотижня» й потік: клітинки об'єднано.",
     17, False, GREY),
    ("Схема-ілюстрація; реальний файл: docs/site/assets/files/rozklad-fmi-priklad.xlsx", 12, False, GREY)],
    label="excel note")
picture(s, S("admin-export.png"), 8.1, 1.85, 4.65, 3.9)
caption(s, 8.1, 5.78, 4.65, "Сторінка «Експорт» у застосунку")
bullets(s, 8.1, 6.1, 4.7, 0.9, ["Landscape · захист від формул"], size=15, label="excel b")

# ---------------------------------------------------------------- 10 ієрархія
s = new_slide("Ієрархія адміністраторів і безпечне видалення", kicker="Ключові функції · 6", notes=(
    "Говорить: Загул Іван. ~40 с.\n"
    "Рівні: суперадмін 100, головний 80, адмін факультету 60, адмін кафедри та диспетчер 40, "
    "викладач 10. Керувати можна лише тими, хто нижче, і лише в межах своєї області дії: адмін "
    "факультету бачить свій факультет, адмін кафедри — свою кафедру. На скріншоті «Користувачі»: "
    "біля ролі вказана область (факультет чи кафедра). Студентські акаунти в цьому розділі "
    "приховані (CH-06). Праворуч попередження перед каскадним видаленням: діалог показує, скільки "
    "кафедр, груп і підгруп зникне й скільки викладачів відʼєднається, а якщо є заняття, "
    "видалення заблоковане, доки їх не видалять чи не перенесуть. Скріншота діалогу в нас немає, "
    "тому схема. Тести: test_scope*.py."))
picture(s, S("admin-users.png"), 0.6, 1.75, 6.0, 4.85, crop=(40, 330, 1240, 1400))
caption(s, 0.6, 6.72, 6.0, "Користувачі: роль і область дії")
rect(s, 6.95, 1.85, 5.8, 2.1, fill=WHITE, line=LINE)
text(s, 7.1, 1.9, 5.5, 2.0, [
    ("Рівні доступу", 18, True, NAVY),
    ("Суперадмін 100 › Головний 80 › Адмін факультету 60 › Адмін кафедри / Диспетчер 40 › Викладач 10",
     16, False, INK),
    ("Керуєш лише нижчими й лише у своїй області.", 16, True, GOLD)], label="levels")
# діалог-схема
rect(s, 6.95, 4.15, 5.8, 2.75, fill=WHITE, line=RED, lw=1.5)
rect(s, 6.95, 4.15, 5.8, 0.5, fill=RED)
text(s, 7.1, 4.17, 5.5, 0.46, [("Видалити факультет?", 17, True, WHITE)], anchor=MSO_ANCHOR.MIDDLE)
text(s, 7.1, 4.75, 5.5, 1.3, [
    ("Буде видалено: N кафедр, N груп, N підгруп; відʼєднано викладачів: N.", 16, False, INK),
    ("Є заняття: видалити неможливо, спершу видаліть або перенесіть їх.", 16, True, RED)],
    label="dialog")
text(s, 7.1, 6.25, 5.5, 0.55, [("Схема діалогу підтвердження (ілюстрація)", 12, False, GREY)], label="dlg cap")

# ---------------------------------------------------------------- 11 архітектура
s = new_slide("Архітектура: модульний моноліт", kicker="Архітектура", notes=(
    "Говорить: Загул Іван. ~50 с.\n"
    "Браузер: React 19 + TypeScript, збірка Vite. Запити йдуть у Nginx: він віддає статику SPA і "
    "проксує /api на FastAPI; там же ліміти запитів і заголовки безпеки. FastAPI: авторизація й "
    "RBAC, довідники, календар, розклад, публічний API, сервіс конфліктів, сервіс представлення "
    "розкладу, Excel, журнал дій. Дані в PostgreSQL 17 через SQLAlchemy 2 і Alembic; кеш у Redis 7. "
    "Усе це чотири контейнери Docker Compose: web, api, db, cache; піднімається однією командою "
    "docker compose up -d --build. Чому моноліт (рішення CH-02 від 14.10): швидше для MVP, "
    "конфлікти, календар і сервіс представлення живуть в одному процесі й одній БД, один деплой."))
rect(s, 0.45, 1.8, 12.45, 4.1, fill=None, line=NAVY, lw=1.5)
text(s, 0.6, 1.83, 6, 0.35, [("Docker Compose: web · api · db · cache", 13, True, NAVY)], label="dc")
boxes = [
    (0.8, 2.45, 2.3, 2.6, "Браузер", "React 19\nTypeScript\nVite", TINT, NAVY),
    (3.55, 2.45, 2.3, 2.6, "web: Nginx", "SPA-статика\nпроксі /api\nліміти запитів\nCSP", TINT, NAVY),
    (6.3, 2.45, 3.0, 2.6, "api: FastAPI", "Auth · RBAC\nДовідники · Календар\nРозклад · Публічний API\nКонфлікти · Excel · Аудит", NAVY, WHITE),
]
for x, y, w, h, head, body, fill, fg in boxes:
    sh = rect(s, x, y, w, h, fill=fill, line=NAVY)
    text(s, x, y + 0.1, w, 0.5, [(head, 19, True, GOLD if fill == NAVY else NAVY)],
         align=PP_ALIGN.CENTER, label="arch " + head)
    text(s, x, y + 0.7, w, h - 0.8, [(body, 15, False, fg)], align=PP_ALIGN.CENTER,
         label="archb " + head)
arrow(s, 3.15, 3.55, 0.35, 0.3)
arrow(s, 5.9, 3.55, 0.35, 0.3)
rect(s, 10.05, 2.45, 2.55, 1.2, fill=GOLD_TINT, line=GOLD)
text(s, 10.05, 2.5, 2.55, 1.1, [("db: PostgreSQL 17", 16, True, NAVY), ("том rozklad_pgdata", 13, False, GREY)],
     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, label="db")
rect(s, 10.05, 3.85, 2.55, 1.2, fill=GOLD_TINT, line=GOLD)
text(s, 10.05, 3.9, 2.55, 1.1, [("cache: Redis 7", 16, True, NAVY), ("версійований кеш", 13, False, GREY)],
     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, label="cache")
arrow(s, 9.4, 2.85, 0.5, 0.3)
arrow(s, 9.4, 4.25, 0.5, 0.3)
text(s, 0.6, 5.2, 12, 0.5, [("SQLAlchemy 2 · Alembic (6 міграцій) · openpyxl для Excel", 15, False, GREY)],
     label="stack line")
bullets(s, 0.6, 6.05, 12.1, 0.9, [
    "Чому моноліт: швидше для MVP, конфлікти й календар в одному процесі, одна БД, один деплой."],
    size=18, label="why monolith")

# ---------------------------------------------------------------- 12 продуктивність і безпека
s = new_slide("Продуктивність і безпека", kicker="Нефункціональні вимоги", notes=(
    "Говорить: Загул Іван (продуктивність, ~30 с), Новицький Олександр (безпека, ~25 с). Разом ~55 с.\n"
    "Продуктивність. Міграція 0004: композитні індекси під реальні запити: розгортання розкладу "
    "на дату, пошук конфліктів, семестр за датою, журнал. Кеш Redis для публічного API: ключ "
    "містить версію (public:v{version}:…); після будь-якої зміни даних версія збільшується, і всі "
    "старі ключі стають недосяжними та зникають за TTL; не треба знати, які розклади зачепила правка. "
    "На перервах між парами тисячі студентів відкривають розклад одночасно: після зміни версії всі "
    "промахуються по одному ключу; лише один запит рахує значення (блокування SET NX), решта "
    "коротко чекають. Redis не обов'язковий: якщо він недоступний, відповіді беруться з БД. "
    "Чесно: ціль ≤300 мс p95 з SMART-цілей на реальному навантаженні не вимірювали.\n"
    "Безпека. Паролі в bcrypt; токен JWT має версію token_version: зміна пароля чи ролі "
    "анулює старі токени; вхід з неіснуючим email виконує фіктивну перевірку, щоб не було різниці "
    "в часі. У production API не стартує з типовими секретами. Nginx: вхід 5 запитів на хвилину з IP, "
    "решта 20 на секунду; заголовки CSP, X-Frame-Options DENY, nosniff. Права перевіряються "
    "на сервері; публічний роутер лише GET."))
rect(s, 0.6, 1.8, 5.95, 4.95, fill=WHITE, line=LINE)
rect(s, 0.6, 1.8, 5.95, 0.55, fill=NAVY)
text(s, 0.75, 1.82, 5.6, 0.5, [("Продуктивність", 20, True, WHITE)], anchor=MSO_ANCHOR.MIDDLE)
bullets(s, 0.7, 2.5, 5.75, 4.2, [
    "Композитні індекси (міграція 0004)",
    "Кеш Redis із версією в ключі: одна правка скидає все публічне",
    "Наплив на перервах: лише один запит рахує значення, решта чекають",
    "Без Redis працює з БД",
], size=21, gap=14, label="perf")
rect(s, 6.8, 1.8, 5.95, 4.95, fill=WHITE, line=LINE)
rect(s, 6.8, 1.8, 5.95, 0.55, fill=GOLD)
text(s, 6.95, 1.82, 5.6, 0.5, [("Безпека", 20, True, WHITE)], anchor=MSO_ANCHOR.MIDDLE)
bullets(s, 6.9, 2.5, 5.75, 4.2, [
    "bcrypt; JWT з token_version: зміна пароля анулює старі токени",
    "Права на сервері; публічний API лише GET",
    "Nginx: 5 входів на хвилину з IP, CSP, X-Frame-Options",
    "Production не стартує зі слабкими типовими секретами",
    "Експорт Excel захищений від формул",
], size=20, gap=12, label="sec")

# ---------------------------------------------------------------- 13 якість
s = new_slide("Якість: тести, RTM, DoD", kicker="Якість", notes=(
    "Говорить: Новицький Олександр. ~35 с.\n"
    "Станом на 08.12.2026: бекенд 535 тестів passed (pytest), фронтенд 85 passed (vitest), "
    "перевірка типів tsc і oxlint без помилок. На початку спринту 4 було 109 і 24; зростання "
    "пов'язане з роботою над безпекою, кешем, ієрархією й Excel. Тест-план: 10 напрямів, "
    "RTM зв'язує 15 функціональних вимог із конкретними файлами тестів, 12 кейсів і чек-листи "
    "функціональні, UI/доступність і безпека. Definition of Done: код, тести, документація, "
    "немає відомих блокерів. QA не окрема людина: тест-план веде БА, автоматизацію — Full-Stack, "
    "фінальне DoD — Team Lead; перехресне тестування обов'язкове. Чесно про обмеження: немає "
    "автоматизованого E2E і навантажувального тестування на обсязі університету; "
    "повного аудиту WCAG не було."))
for i, (num, lab) in enumerate([("535", "тестів backend\n(pytest)"), ("85", "тестів frontend\n(vitest)"),
                                ("15", "вимог у RTM\nз тестами"), ("12", "ручних\nтест-кейсів")]):
    x = 0.6 + i * 3.08
    rect(s, x, 1.85, 2.9, 2.3, fill=NAVY)
    text(s, x, 1.9, 2.9, 1.2, [(num, 54, True, GOLD, HEAD_FONT)], align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE, label="num " + num)
    text(s, x, 3.05, 2.9, 1.0, [(lab, 16, False, WHITE)], align=PP_ALIGN.CENTER, label="lab " + num)
bullets(s, 0.6, 4.45, 7.2, 2.4, [
    "Тест-план на 10 напрямів; матриця RTM: вимога → файл тесту",
    "Definition of Done: код, тести, документація, без блокерів",
    "Перехресне тестування: кожен перевіряє чужий інкремент",
], size=19, gap=8, label="quality b")
rect(s, 8.1, 4.45, 4.65, 2.3, fill=GOLD_TINT, line=GOLD)
text(s, 8.25, 4.5, 4.4, 2.2, [
    ("Чесно про межі", 18, True, NAVY),
    ("Немає автоматизованого E2E і навантажувальних тестів; аудит WCAG не проводився.",
     16, False, INK)], label="honest")

# ---------------------------------------------------------------- 14 процес
s = new_slide("Процес: 6 спринтів, Scrum, ролі", kicker="Процес", notes=(
    "Говорить: Кісель Наталія. ~40 с.\n"
    "Шість спринтів по два тижні, з 09.09 до захисту: 0 — ініціація й стейкголдери; 1 — вимоги, "
    "персони, vision, вайрфрейми; 2 — статут, діаграми, UI kit, архітектура; 3 — беклог, DoR/DoD, "
    "оцінки (три точки, planning poker), тест-план; 4 — конфлікти, зміни, Excel, тести, ризики; "
    "5 — фіналізація, регресія, демо, захист. Артефакти Scrum: sprint goal, беклог, інкремент, "
    "ретро, демо наприкінці спринту. Ролі: Загул — Team Lead/PM/Backend/DevOps; Кісель — BA і "
    "тест-план; Катриніна — UI/UX; Новицький — Full-Stack і автоматизація тестів; ментор Зацерковний — "
    "рев'ю. Чесно про Jira: Jira і Confluence фактично не велися; ми не створювали задач заднім "
    "числом, підготували мапінг і CSV для заповнення вперед. Щоденного burndown теж не було, є "
    "підсумковий план/факт."))
sp = [("0", "Ініціація,\nстейкголдери"), ("1", "Вимоги,\nвайрфрейми"), ("2", "Статут,\nдіаграми, UI kit"),
      ("3", "Беклог,\nоцінки, тест-план"), ("4", "Конфлікти, зміни,\nExcel, тести"), ("5", "Регресія,\nдемо, захист")]
x = 0.6
for n, lab in sp:
    rect(s, x, 1.9, 1.88, 1.9, fill=NAVY if n != "5" else GOLD)
    text(s, x, 1.95, 1.88, 0.7, [("Спринт " + n, 17, True, WHITE)], align=PP_ALIGN.CENTER, label="sp" + n)
    text(s, x, 2.6, 1.88, 1.1, [(lab, 14, False, WHITE)], align=PP_ALIGN.CENTER, label="spl" + n)
    x += 2.05
team = [("Загул Іван", "Team Lead · PM · Backend"), ("Кісель Наталія", "Business Analyst · тест-план"),
        ("Катриніна Наталія", "UI/UX"), ("Новицький Олександр", "Full-Stack · автотести")]
x = 0.6
for n, r in team:
    rect(s, x, 4.15, 2.9, 1.15, fill=WHITE, line=LINE)
    text(s, x, 4.2, 2.9, 1.05, [(n, 17, True, NAVY), (r, 14, False, GREY)], align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE, label="member " + n)
    x += 3.08
rect(s, 0.6, 5.6, 12.14, 1.2, fill=GOLD_TINT, line=GOLD)
text(s, 0.8, 5.65, 11.8, 1.1, [
    ("Ментор: Зацерковний Іван · рев'ю артефактів і архітектури", 16, False, INK),
    ("Чесно: Jira і Confluence не велися; задачі заднім числом не створювали, підготували мапінг для заповнення вперед.",
     16, True, NAVY)], anchor=MSO_ANCHOR.MIDDLE, label="jira honest")

# ---------------------------------------------------------------- 15 ризики й уроки
s = new_slide("Ризики й уроки", kicker="Ризики та уроки", notes=(
    "Говорить: Кісель Наталія (ризики) і Загул Іван (уроки). ~40 с.\n"
    "Реєстр: 10 ризиків з оцінкою ймовірність × вплив. Найвищі: R-03 — складність парності й "
    "конфліктів (20 балів): окремий сервіс і тести на всі комбінації, ризик знижено; R-02 — "
    "нечіткі відповіді замовника (16): припущення в документах і ітеративні демо, активний; "
    "R-01 — немає окремого PM/QA (12): RACI й перехресне тестування. Прийнятий R-09 — відсутність "
    "Jira-історії: не фальсифікували. Уроки зі ретроспектив: Jira треба було створити раніше; "
    "UX-фідбек прийшов пізно — демо потрібне раніше; менше ручних перевірок, більше E2E; "
    "інтерв'ю варто підтверджувати стенограмою."))
risks = [("R-03", "Парність і конфлікти", "20", "окремий сервіс, тести комбінацій", "знижено"),
         ("R-02", "Нечіткі відповіді замовника", "16", "припущення, ітеративні демо", "активний"),
         ("R-01", "Немає окремого PM/QA", "12", "RACI, перехресне тестування", "контроль"),
         ("R-09", "Немає Jira-історії", "8", "не фальсифікувати, мапінг", "прийнято")]
rect(s, 0.6, 1.8, 7.6, 0.5, fill=NAVY)
for xx, ww, hh in [(0.7, 0.8, "ID"), (1.5, 2.8, "Ризик"), (4.3, 0.7, "Бал"), (5.0, 2.0, "Відповідь"), (7.0, 1.2, "Статус")]:
    text(s, xx, 1.8, ww, 0.5, [(hh, 14, True, WHITE)], anchor=MSO_ANCHOR.MIDDLE)
y = 2.35
for rid, name, score, resp, st in risks:
    rect(s, 0.6, y, 7.6, 0.85, fill=WHITE, line=LINE)
    text(s, 0.7, y, 0.8, 0.85, [(rid, 15, True, GOLD)], anchor=MSO_ANCHOR.MIDDLE)
    text(s, 1.5, y, 2.8, 0.85, [(name, 15, True, NAVY)], anchor=MSO_ANCHOR.MIDDLE, label="rk " + rid)
    text(s, 4.3, y, 0.7, 0.85, [(score, 18, True, RED if int(score) >= 15 else INK)], anchor=MSO_ANCHOR.MIDDLE)
    text(s, 5.0, y, 2.0, 0.85, [(resp, 12, False, INK)], anchor=MSO_ANCHOR.MIDDLE, label="rr " + rid)
    text(s, 7.0, y, 1.2, 0.85, [(st, 13, False, GREY)], anchor=MSO_ANCHOR.MIDDLE)
    y += 0.95
text(s, 0.6, 6.25, 7.6, 0.5, [("Бал = ймовірність × вплив (1–5); 15+ — високий ризик", 13, False, GREY)], label="risk legend")
rect(s, 8.5, 1.8, 4.25, 4.95, fill=GOLD_TINT, line=GOLD)
text(s, 8.65, 1.85, 4.0, 0.5, [("Уроки", 20, True, NAVY)])
bullets(s, 8.6, 2.45, 4.05, 4.2, [
    "Jira створювати з першого дня",
    "Демо й UX-фідбек раніше",
    "Менше ручних перевірок, більше E2E",
    "Відповіді замовника підтверджувати письмово",
], size=20, gap=14, label="lessons")

# ---------------------------------------------------------------- 16 що далі
s = new_slide("Обмеження MVP і що далі", kicker="Що далі", notes=(
    "Говорить: Кісель Наталія. ~30 с.\n"
    "Чесно: це MVP навчального проєкту. Система не впроваджена в університеті, працювали на "
    "демо-даних, реальних даних замовника не мали. Поза MVP за концепцією: Telegram-бот і push, "
    "автогенерація розкладу, SSO/LDAP, мобільний застосунок, інтеграція з LMS, імпорт з Excel. "
    "Наступні кроки для нас: перевірити на реальних даних, навантажувальне й E2E-тестування, "
    "аудит доступності, імпорт існуючих Excel-розкладів."))
card(s, 0.6, 1.85, 5.95, 3.85, "Обмеження MVP", "", head_color=NAVY)
bullets(s, 0.75, 2.5, 5.7, 3.2, [
    "Лише демо-дані, без даних замовника",
    "Не впроваджено в університеті",
    "Немає імпорту з Excel",
    "Немає E2E та навантажувальних тестів",
    "Аудит доступності не проводився",
], size=19, gap=8, label="limits")
rect(s, 0.6, 5.95, 12.14, 0.8, fill=NAVY)
text(s, 0.8, 5.97, 11.8, 0.76, [("Це MVP навчального проєкту: працює на демо-даних, не впроваджений в університеті.", 19, False, WHITE)], anchor=MSO_ANCHOR.MIDDLE, label="mvp strip")
card(s, 6.8, 1.85, 5.95, 3.85, "Далі", "", head_color=GOLD)
bullets(s, 6.95, 2.5, 5.7, 3.2, [
    "Імпорт існуючих Excel-розкладів",
    "Telegram-бот і push-сповіщення",
    "Автоматична генерація розкладу",
    "SSO/LDAP, інтеграція з LMS",
    "Перевірка на реальних даних і навантаженні",
], size=19, gap=8, label="next")

# ---------------------------------------------------------------- 17 демо-план
s = new_slide("План демо (5–7 хвилин)", kicker="Демо", notes=(
    "Говорить: Новицький Олександр (показує), Загул Іван коментує. ~20 с на цьому слайді; далі "
    "живе демо за сценарієм demo.md. Адреса http://localhost:5180. Якщо щось не працює: план Б — "
    "скріншоти зі слайдів 5, 6, 9, 10."))
demo = [("1", "Публічний розклад", "група, день і тиждень, підгрупа, телефон"),
        ("2", "Вхід у адмінку", "список занять, фільтри, пошук"),
        ("3", "Конфлікт і override", "ERROR, потім збереження з причиною"),
        ("4", "Зміна на дату", "вкладка «Зміни на дату»: скасування з причиною, результат на публічному розкладі"),
        ("5", "Excel і журнал дій", "експорт групи, запис override"),
        ("6", "Області дії", "вхід адміном факультету: бачить лише своє")]
y = 1.85
for n, h_, b_ in demo:
    rect(s, 0.6, y, 0.65, 0.68, fill=GOLD)
    text(s, 0.6, y, 0.65, 0.68, [(n, 22, True, WHITE, HEAD_FONT)], align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    rect(s, 1.25, y, 11.49, 0.68, fill=WHITE, line=LINE)
    text(s, 1.4, y, 4.2, 0.68, [(h_, 20, True, NAVY)], anchor=MSO_ANCHOR.MIDDLE, label="demo " + h_)
    text(s, 5.7, y, 7.0, 0.68, [(b_, 17, False, INK)], anchor=MSO_ANCHOR.MIDDLE, label="demob " + h_)
    y += 0.8
text(s, 0.6, 6.7, 12, 0.35, [("Адреса: http://localhost:5180 · план Б: скріншоти з презентації", 14, False, GREY)], label="demo foot")

# ---------------------------------------------------------------- 18 дякуємо
s = new_slide("", dark=True, notes=(
    "Говорить: Загул Іван. ~15 с.\n"
    "Дякуємо за увагу. Запрошуємо до запитань. Хто відповідає: архітектура, безпека, кеш, "
    "конфлікти — Загул; вимоги, процес, ризики — Кісель; дизайн і UX — Катриніна; frontend, "
    "тести — Новицький. Документація проєкту: index.html у репозиторії; код: backend/ і frontend/."))
rect(s, 0, 0, 0.35, SH, fill=GOLD)
text(s, 1.0, 2.2, 11, 1.4, [("Дякуємо за увагу", 54, True, WHITE, HEAD_FONT)], label="thanks")
rect(s, 1.08, 3.7, 1.4, 0.05, fill=GOLD)
text(s, 1.0, 3.95, 11, 0.8, [("Запитання?", 30, False, GOLD_TINT)])
text(s, 1.0, 5.4, 11.5, 1.2, [
    ("Team 5 · Загул Іван · Кісель Наталія · Катриніна Наталія · Новицький Олександр", 16, False, WHITE),
    ("Документація: index.html · код: backend/, frontend/ · запуск: docker compose up -d --build", 14, False, GOLD_TINT)],
    label="closing")

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
for w in WARNINGS:
    print("WARN", w)
