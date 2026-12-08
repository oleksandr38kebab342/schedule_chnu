"""ExcelExportService — генерація розкладу у .xlsx (ТЗ, розділи 50-63).

Сервіс не залежить від HTTP чи ORM: на вхід — прості структури даних,
на вихід — байти .xlsx.

Два макети:
- "group" (generate_workbook): окремий аркуш на кожну групу, дворядкова
  структура пари (непарний тиждень зверху, парний знизу);
- "faculty" (generate_faculty_workbook): паперовий макет — один аркуш, групи
  стоять поруч, шапка з курсом і кафедрою, злиття клітинок для спільних
  занять (потоків) і для однакових для обох тижнів пар.

Ключові вимоги ТЗ:
- накладки (кілька занять в один слот) виводяться списком, а не перезаписом;
- нестандартний час пари ніколи не губиться (get_pair_times);
- друк Landscape, шапка закріплена (freeze_panes) і повторюється на сторінках.
"""

import math
import re
from dataclasses import dataclass, field
from datetime import time
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.models import Parity, natural_key

DAY_NAMES = {
    1: "Понеділок",
    2: "Вівторок",
    3: "Середа",
    4: "Четвер",
    5: "Пʼятниця",
    6: "Субота",
    7: "Неділя",
}
WEEKDAYS = (1, 2, 3, 4, 5)  # Пн-Пт завжди присутні


@dataclass(frozen=True)
class PairSlot:
    number: int
    starts_at: time | None = None
    ends_at: time | None = None

    def time_label(self) -> str:
        if self.starts_at and self.ends_at:
            return f"{self.starts_at:%H:%M}–{self.ends_at:%H:%M}"
        return ""  # нестандартний/незаданий час — лишаємо порожнім, але слот не зникає


@dataclass(frozen=True)
class Lesson:
    day_of_week: int
    pair_number: int
    parity: Parity
    text: str


@dataclass
class Grid:
    pairs: list[PairSlot]
    days: list[int]
    # cells[(pair_number, day, parity)] -> список рядків (накладки)
    cells: dict[tuple[int, int, Parity], list[str]] = field(default_factory=dict)

    def cell(self, pair_number: int, day: int, parity: Parity) -> list[str]:
        return self.cells.get((pair_number, day, parity), [])


def build_grid(lessons: list[Lesson], pairs: list[PairSlot]) -> Grid:
    """Розкладає заняття по сітці; Сб/Нд додаються лише за наявності занять."""
    used_days = {lesson.day_of_week for lesson in lessons}
    days = list(WEEKDAYS) + [d for d in (6, 7) if d in used_days]

    grid = Grid(pairs=sorted(pairs, key=lambda p: p.number), days=days)
    for lesson in lessons:
        targets = (
            [Parity.ODD, Parity.EVEN] if lesson.parity is Parity.BOTH else [lesson.parity]
        )
        for parity in targets:
            key = (lesson.pair_number, lesson.day_of_week, parity)
            grid.cells.setdefault(key, []).append(lesson.text)
    return grid


_THIN = Side(style="thin", color="B0B0B0")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_HEADER_FILL = PatternFill("solid", fgColor="234573")
_ODD_FILL = PatternFill("solid", fgColor="EEF3F9")
_WRAP = Alignment(horizontal="center", vertical="center", wrap_text=True)

_SHEET_TITLE_MAX = 31  # Excel: не довше 31 символа
_SHEET_TITLE_FALLBACK = "Розклад"
_SHEET_TITLE_BAD_CHARS = re.compile(r"[\[\]:*?/\\]")  # заборонені Excel у назві аркуша


def _put_text(cell: Cell, value: object) -> Cell:
    """Записує значення в клітинку; рядок завжди зберігається як текст, а не як формула.

    Текст від користувача (назви груп, предметів, викладачів, аудиторій) може починатися
    з = + - @ або \\t \\r; без явного типу openpyxl зробив би з нього формулу (formula injection).
    Прапорець data_type="s" лишає видимий текст без змін.
    """
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"
    return cell


def _sheet_titles(names: list[str]) -> list[str]:
    """Безпечні назви аркушів: без заборонених символів, ≤31 символ, унікальні без урахування регістру."""
    used: set[str] = set()
    titles: list[str] = []
    for raw in names:
        base = _SHEET_TITLE_BAD_CHARS.sub("_", raw).strip(" '")[:_SHEET_TITLE_MAX].strip(" '")
        base = base or _SHEET_TITLE_FALLBACK
        title, n = base, 2
        while title.casefold() in used:
            suffix = f" ({n})"
            title = base[: _SHEET_TITLE_MAX - len(suffix)].rstrip(" '") + suffix
            n += 1
        used.add(title.casefold())
        titles.append(title)
    return titles


def _write_sheet(ws: Worksheet, title: str, grid: Grid) -> None:
    _put_text(ws.cell(row=1, column=1), title)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=2 + len(grid.days))

    header_row = 2
    _put_text(ws.cell(row=header_row, column=1), "Пара")
    _put_text(ws.cell(row=header_row, column=2), "Час")
    for col, day in enumerate(grid.days, start=3):
        _put_text(ws.cell(row=header_row, column=col), DAY_NAMES[day])
    for col in range(1, 3 + len(grid.days)):
        c = ws.cell(row=header_row, column=col)
        c.fill = _HEADER_FILL
        c.font = Font(bold=True, color="FFFFFF")
        c.alignment = _WRAP
        c.border = _BORDER

    row = header_row + 1
    for pair in grid.pairs:
        odd_row, even_row = row, row + 1
        # Пара й час обʼєднані на два підрядки (odd/even).
        for col, value in ((1, pair.number), (2, pair.time_label())):
            ws.merge_cells(start_row=odd_row, start_column=col, end_row=even_row, end_column=col)
            c = _put_text(ws.cell(row=odd_row, column=col), value)
            c.alignment = _WRAP
            c.border = _BORDER
            ws.cell(row=even_row, column=col).border = _BORDER

        for col, day in enumerate(grid.days, start=3):
            odd = grid.cell(pair.number, day, Parity.ODD)
            even = grid.cell(pair.number, day, Parity.EVEN)
            odd_text = "\n— — —\n".join(odd)  # накладки через розділювач, не перезапис
            even_text = "\n— — —\n".join(even)

            if odd_text and odd_text == even_text:
                # Однаково для обох тижнів — обʼєднуємо вертикально.
                ws.merge_cells(
                    start_row=odd_row, start_column=col, end_row=even_row, end_column=col
                )
                c = _put_text(ws.cell(row=odd_row, column=col), odd_text)
                c.alignment = _WRAP
                c.border = _BORDER
                ws.cell(row=even_row, column=col).border = _BORDER
            else:
                oc = _put_text(ws.cell(row=odd_row, column=col), odd_text)
                oc.alignment = _WRAP
                oc.border = _BORDER
                oc.fill = _ODD_FILL
                ec = _put_text(ws.cell(row=even_row, column=col), even_text)
                ec.alignment = _WRAP
                ec.border = _BORDER
        row += 2

    ws.column_dimensions[get_column_letter(1)].width = 6
    ws.column_dimensions[get_column_letter(2)].width = 13
    for col in range(3, 3 + len(grid.days)):
        ws.column_dimensions[get_column_letter(col)].width = 22

    ws.freeze_panes = "C3"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:2"  # шапка повторюється на кожній друкованій сторінці


def generate_workbook(sheets: list[tuple[str, Grid]]) -> bytes:
    """Збирає книгу з одного або кількох аркушів (title, grid) і повертає байти."""
    if not sheets:
        raise ValueError("Немає даних для експорту")

    wb = Workbook()
    wb.remove(wb.active)
    sheet_titles = _sheet_titles([title for title, _ in sheets])
    for (title, grid), sheet_title in zip(sheets, sheet_titles):
        # Назву задаємо одразу при створенні: openpyxl при зміні назви сам перейменовує дублі.
        _write_sheet(wb.create_sheet(sheet_title), title, grid)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Факультетський (паперовий) макет: один аркуш, групи поруч.
# ---------------------------------------------------------------------------

TITLE_ROW = 1
COURSE_ROW = 2
DEPT_ROW = 3
GROUP_ROW = 4
BODY_FIRST_ROW = 5
DAY_COL = 1
PAIR_COL = 2
TIME_COL = 3
GROUP_FIRST_COL = 4  # перша колонка групи (D); freeze panes = D5

_NO_COURSE = "Без курсу"
_CHARS_PER_LINE = 28  # орієнтовна кількість символів у колонці ширини 22 при шрифті 8
_BODY_FONT = Font(size=8)
_LABEL_FONT = Font(size=9, bold=True)
_HEADER_FONT = Font(size=9, bold=True, color="FFFFFF")
_DAY_FILL = PatternFill("solid", fgColor="EEF3F9")
_DAY_ALIGN = Alignment(text_rotation=90, horizontal="center", vertical="center", wrap_text=True)
_POSITION_PREFIX = {
    "професор": "проф.",
    "доцент": "доц.",
    "асистент": "ас.",
    "старший викладач": "ст.викл.",
    "викладач": "викл.",
}
_ROMAN = ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))


@dataclass(frozen=True)
class FacultyColumn:
    group_id: int
    title: str  # назва групи, напр. "121"
    course: int | None
    department: str  # назва кафедри для шапки (коротка, якщо є)


@dataclass(frozen=True)
class FacultyLesson:
    group_id: int
    day_of_week: int
    pair_number: int
    parity: Parity
    text: str  # вже відрендерений текст заняття (один рядок-блок)


@dataclass
class FacultySlot:
    """Одна пара одного дня: тексти для непарного й парного тижня по кожній колонці групи."""

    day: int
    pair: PairSlot
    odd: list[str]
    even: list[str]


@dataclass(frozen=True)
class CellRect:
    """Прямокутник обʼєднання, 1-based рядки й колонки (включно)."""

    top: int
    left: int
    bottom: int
    right: int

    @property
    def ref(self) -> str:
        return f"{get_column_letter(self.left)}{self.top}:{get_column_letter(self.right)}{self.bottom}"


def sort_columns(columns: list[FacultyColumn]) -> list[FacultyColumn]:
    """Порядок колонок: курс (без курсу — останні), кафедра, природне сортування назви."""
    return sorted(
        columns,
        key=lambda c: (c.course is None, c.course or 0, c.department, natural_key(c.title)),
    )


def roman(n: int) -> str:
    if n <= 0:
        return str(n)
    out = ""
    for value, symbol in _ROMAN:
        while n >= value:
            out += symbol
            n -= value
    return out


def course_label(course: int | None) -> str:
    return _NO_COURSE if course is None else f"{roman(course)} курс"


def build_faculty_matrix(
    columns: list[FacultyColumn], lessons: list[FacultyLesson], pairs: list[PairSlot]
) -> list[FacultySlot]:
    """Розкладає заняття по слотах (день, пара) з текстами по колонках груп.

    Накладки в одному слоті (наприклад, підгрупи грА/грБ) склеюються через "\\n",
    жодне заняття не перезаписується. Заняття з Parity.BOTH потрапляють в обидва тижні.
    Сб/Нд додаються лише за наявності занять у вибраних групах.
    """
    index = {c.group_id: i for i, c in enumerate(columns)}
    placed = [lesson for lesson in lessons if lesson.group_id in index]
    used_days = {lesson.day_of_week for lesson in placed}
    days = list(WEEKDAYS) + [d for d in (6, 7) if d in used_days]

    cells: dict[tuple[int, int, int, Parity], list[str]] = {}
    for lesson in placed:
        targets = [Parity.ODD, Parity.EVEN] if lesson.parity is Parity.BOTH else [lesson.parity]
        for parity in targets:
            key = (lesson.day_of_week, lesson.pair_number, index[lesson.group_id], parity)
            cells.setdefault(key, []).append(lesson.text)

    n = len(columns)
    slots: list[FacultySlot] = []
    for day in days:
        for pair in sorted(pairs, key=lambda p: p.number):
            odd = ["\n".join(cells.get((day, pair.number, j, Parity.ODD), [])) for j in range(n)]
            even = ["\n".join(cells.get((day, pair.number, j, Parity.EVEN), [])) for j in range(n)]
            slots.append(FacultySlot(day=day, pair=pair, odd=odd, even=even))
    return slots


def _runs(values: list[str], eligible: list[bool]) -> list[tuple[int, int]]:
    """Серії сусідніх колонок (start, end) з однаковим текстом; довжина серії ≥ 2."""
    runs: list[tuple[int, int]] = []
    j = 0
    while j < len(values):
        if not eligible[j]:
            j += 1
            continue
        k = j
        while k + 1 < len(values) and eligible[k + 1] and values[k + 1] == values[j]:
            k += 1
        if k > j:
            runs.append((j, k))
        j = k + 1
    return runs


def plan_body_merges(
    slots: list[FacultySlot],
    column_count: int,
    first_row: int = BODY_FIRST_ROW,
    first_col: int = GROUP_FIRST_COL,
) -> list[CellRect]:
    """Обʼєднання клітинок груп у тілі таблиці (без колонок дня/пари/часу).

    Правила:
    1. "Full" — колонка, де непарний і парний текст однакові й непорожні: 2 рядки
       зливаються вертикально.
    2. Серія сусідніх full-колонок з однаковим текстом зливається в блок 2×k.
    3. Серія сусідніх НЕ-full колонок з однаковим непорожнім непарним текстом
       зливається в непарному рядку; так само для парного рядка.
    Full-колонки не беруть участі в горизонтальних злиттях половин рядків, тому
    прямокутники ніколи не перетинаються.
    """
    merges: list[CellRect] = []
    for i, slot in enumerate(slots):
        odd_row = first_row + 2 * i
        even_row = odd_row + 1
        odd, even = slot.odd, slot.even

        full = [bool(odd[j]) and odd[j] == even[j] for j in range(column_count)]
        in_block = [False] * column_count
        for start, end in _runs(odd, full):
            merges.append(CellRect(odd_row, first_col + start, even_row, first_col + end))
            for j in range(start, end + 1):
                in_block[j] = True
        for j in range(column_count):
            if full[j] and not in_block[j]:
                merges.append(CellRect(odd_row, first_col + j, even_row, first_col + j))

        half_odd = [not full[j] and bool(odd[j]) for j in range(column_count)]
        for start, end in _runs(odd, half_odd):
            merges.append(CellRect(odd_row, first_col + start, odd_row, first_col + end))

        half_even = [not full[j] and bool(even[j]) for j in range(column_count)]
        for start, end in _runs(even, half_even):
            merges.append(CellRect(even_row, first_col + start, even_row, first_col + end))
    return merges


def _equal_spans(keys: list) -> list[tuple[int, int]]:
    """Усі серії сусідніх однакових ключів (включно з одиночними) — для шапки."""
    spans: list[tuple[int, int]] = []
    start = 0
    for j in range(1, len(keys) + 1):
        if j == len(keys) or keys[j] != keys[start]:
            spans.append((start, j - 1))
            start = j
    return spans


def _text_lines(text: str) -> int:
    if not text:
        return 1
    return sum(max(1, math.ceil(len(line) / _CHARS_PER_LINE)) for line in text.split("\n"))


def _slot_height(slot: FacultySlot) -> float:
    lines = 1
    for odd_text, even_text in zip(slot.odd, slot.even):
        if odd_text and odd_text == even_text:
            # Вертикально злиті клітинки займають обидва рядки разом.
            lines = max(lines, math.ceil(_text_lines(odd_text) / 2))
        else:
            lines = max(lines, _text_lines(odd_text), _text_lines(even_text))
    return max(15.0, 11.0 * lines + 4)


def _write_faculty_header(ws: Worksheet, title: str, columns: list[FacultyColumn]) -> None:
    last_col = GROUP_FIRST_COL + len(columns) - 1
    _put_text(ws.cell(row=TITLE_ROW, column=1), title)
    ws.merge_cells(start_row=TITLE_ROW, start_column=1, end_row=TITLE_ROW, end_column=last_col)

    for col, label in ((DAY_COL, "День"), (PAIR_COL, "Пара"), (TIME_COL, "Час")):
        _put_text(ws.cell(row=GROUP_ROW, column=col), label)

    for j, column in enumerate(columns):
        _put_text(ws.cell(row=GROUP_ROW, column=GROUP_FIRST_COL + j), column.title)

    course_spans = _equal_spans([c.course for c in columns])
    for start, end in course_spans:
        col = GROUP_FIRST_COL + start
        _put_text(ws.cell(row=COURSE_ROW, column=col), course_label(columns[start].course))
        if end > start:
            ws.merge_cells(start_row=COURSE_ROW, start_column=col,
                           end_row=COURSE_ROW, end_column=GROUP_FIRST_COL + end)

    dept_keys = [(c.course, c.department) for c in columns]
    for start, end in _equal_spans(dept_keys):
        col = GROUP_FIRST_COL + start
        _put_text(ws.cell(row=DEPT_ROW, column=col), columns[start].department)
        if end > start:
            ws.merge_cells(start_row=DEPT_ROW, start_column=col,
                           end_row=DEPT_ROW, end_column=GROUP_FIRST_COL + end)


def _write_faculty_body(ws: Worksheet, columns: list[FacultyColumn], slots: list[FacultySlot]) -> None:
    n = len(columns)
    for i, slot in enumerate(slots):
        odd_row = BODY_FIRST_ROW + 2 * i
        even_row = odd_row + 1
        ws.row_dimensions[odd_row].height = _slot_height(slot)
        ws.row_dimensions[even_row].height = _slot_height(slot)

        _put_text(ws.cell(row=odd_row, column=PAIR_COL), slot.pair.number)
        _put_text(ws.cell(row=odd_row, column=TIME_COL), slot.pair.time_label() or None)
        for j in range(n):
            _put_text(ws.cell(row=odd_row, column=GROUP_FIRST_COL + j), slot.odd[j] or None)
            _put_text(ws.cell(row=even_row, column=GROUP_FIRST_COL + j), slot.even[j] or None)

    # День тижня — обʼєднання по всіх рядках свого дня.
    day_spans: list[tuple[int, int, int]] = []  # (day, first_slot, last_slot)
    for i, slot in enumerate(slots):
        if day_spans and day_spans[-1][0] == slot.day:
            day_spans[-1] = (slot.day, day_spans[-1][1], i)
        else:
            day_spans.append((slot.day, i, i))
    for day, first, last in day_spans:
        top = BODY_FIRST_ROW + 2 * first
        bottom = BODY_FIRST_ROW + 2 * last + 1
        _put_text(ws.cell(row=top, column=DAY_COL), DAY_NAMES[day])
        if bottom > top:
            ws.merge_cells(start_row=top, start_column=DAY_COL, end_row=bottom, end_column=DAY_COL)

    # Пара й час — на два рядки (odd/even).
    for i in range(len(slots)):
        odd_row = BODY_FIRST_ROW + 2 * i
        even_row = odd_row + 1
        for col in (PAIR_COL, TIME_COL):
            ws.merge_cells(start_row=odd_row, start_column=col, end_row=even_row, end_column=col)

    for rect in plan_body_merges(slots, n):
        ws.merge_cells(start_row=rect.top, start_column=rect.left,
                       end_row=rect.bottom, end_column=rect.right)


def _style_faculty_sheet(ws: Worksheet, last_row: int, last_col: int) -> None:
    for row in range(TITLE_ROW, last_row + 1):
        for col in range(1, last_col + 1):
            c = ws.cell(row=row, column=col)
            c.border = _BORDER  # і клітинки, покриті обʼєднаннями, теж — для друку
            if row < BODY_FIRST_ROW:
                c.fill = _HEADER_FILL
                c.font = _HEADER_FONT
                c.alignment = _WRAP
            elif col == DAY_COL:
                c.fill = _DAY_FILL
                c.font = _LABEL_FONT
                c.alignment = _DAY_ALIGN
            else:
                c.font = _BODY_FONT
                c.alignment = _WRAP


def _write_faculty_sheet(
    ws: Worksheet, title: str, columns: list[FacultyColumn], slots: list[FacultySlot]
) -> None:
    ws.title = _SHEET_TITLE_FALLBACK
    _write_faculty_header(ws, title, columns)
    _write_faculty_body(ws, columns, slots)

    last_row = BODY_FIRST_ROW + 2 * len(slots) - 1 if slots else GROUP_ROW
    last_col = GROUP_FIRST_COL + len(columns) - 1
    _style_faculty_sheet(ws, last_row, last_col)

    ws.column_dimensions[get_column_letter(DAY_COL)].width = 5
    ws.column_dimensions[get_column_letter(PAIR_COL)].width = 6
    ws.column_dimensions[get_column_letter(TIME_COL)].width = 13
    for j in range(len(columns)):
        ws.column_dimensions[get_column_letter(GROUP_FIRST_COL + j)].width = 22
    ws.row_dimensions[TITLE_ROW].height = 22
    ws.row_dimensions[COURSE_ROW].height = 16
    ws.row_dimensions[DEPT_ROW].height = 28
    ws.row_dimensions[GROUP_ROW].height = 18

    ws.freeze_panes = f"{get_column_letter(GROUP_FIRST_COL)}{BODY_FIRST_ROW}"  # D5
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{TITLE_ROW}:{GROUP_ROW}"


def generate_faculty_workbook(
    title: str,
    columns: list[FacultyColumn],
    lessons: list[FacultyLesson],
    pairs: list[PairSlot],
) -> bytes:
    """Паперовий макет: один аркуш, колонки груп поруч, повертає байти .xlsx."""
    if not columns:
        raise ValueError("Немає груп для експорту")

    ordered = sort_columns(columns)
    slots = build_faculty_matrix(ordered, lessons, pairs)

    wb = Workbook()
    ws = wb.active
    _write_faculty_sheet(ws, title, ordered, slots)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
