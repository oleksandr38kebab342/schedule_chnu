from datetime import time
from io import BytesIO

import pytest
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.models import Parity
from app.services.excel_export import (
    Lesson,
    PairSlot,
    build_grid,
    generate_workbook,
)

PAIRS = [
    PairSlot(1, time(8, 20), time(9, 40)),
    PairSlot(2, time(9, 50), time(11, 10)),
]


def test_weekdays_always_present_even_without_lessons():
    grid = build_grid([], PAIRS)
    assert grid.days == [1, 2, 3, 4, 5]


def test_saturday_added_only_when_lesson_exists():
    grid = build_grid([Lesson(6, 1, Parity.ODD, "Субота")], PAIRS)
    assert 6 in grid.days
    assert 7 not in grid.days


def test_both_parity_fills_odd_and_even():
    grid = build_grid([Lesson(1, 1, Parity.BOTH, "Лекція")], PAIRS)
    assert grid.cell(1, 1, Parity.ODD) == ["Лекція"]
    assert grid.cell(1, 1, Parity.EVEN) == ["Лекція"]


def test_odd_only_does_not_fill_even():
    grid = build_grid([Lesson(1, 1, Parity.ODD, "Тільки непарний")], PAIRS)
    assert grid.cell(1, 1, Parity.ODD) == ["Тільки непарний"]
    assert grid.cell(1, 1, Parity.EVEN) == []


def test_overlaps_collected_not_overwritten():
    # DoD: накладки виводяться списком, а не перезаписом клітинки.
    lessons = [
        Lesson(1, 1, Parity.ODD, "Заняття A"),
        Lesson(1, 1, Parity.ODD, "Заняття B"),
    ]
    grid = build_grid(lessons, PAIRS)
    assert grid.cell(1, 1, Parity.ODD) == ["Заняття A", "Заняття B"]


def test_nonstandard_time_slot_survives_empty_label():
    # Пара без заданого часу: слот лишається, підпис порожній (час не губиться на інших).
    grid = build_grid([], [PairSlot(3, None, None)])
    assert grid.pairs[0].number == 3
    assert grid.pairs[0].time_label() == ""


def test_workbook_is_valid_xlsx_with_header():
    grid = build_grid([Lesson(1, 1, Parity.ODD, "Математика\nІваненко\nА.203")], PAIRS)
    content = generate_workbook([("121", grid)])
    assert content[:2] == b"PK"  # xlsx = zip

    wb = load_workbook(BytesIO(content))
    ws = wb["121"]
    assert ws["A2"].value == "Пара"
    assert ws["B2"].value == "Час"
    assert ws["C2"].value == "Понеділок"
    assert ws.freeze_panes == "C3"
    assert ws.page_setup.orientation == "landscape"


def test_empty_sheets_rejected():
    import pytest

    with pytest.raises(ValueError):
        generate_workbook([])


def test_multiple_group_sheets():
    g1 = build_grid([Lesson(1, 1, Parity.ODD, "A")], PAIRS)
    g2 = build_grid([Lesson(2, 1, Parity.ODD, "B")], PAIRS)
    content = generate_workbook([("121", g1), ("122", g2)])
    wb = load_workbook(BytesIO(content))
    assert wb.sheetnames == ["121", "122"]


# ---------------------------------------------------------------------------
# Факультетський макет
# ---------------------------------------------------------------------------

from app.services.excel_export import (  # noqa: E402
    FacultyColumn,
    FacultyLesson,
    FacultySlot,
    generate_faculty_workbook,
    plan_body_merges,
)


def _slot(odd: list[str], even: list[str], day: int = 1, pair: int = 1) -> FacultySlot:
    return FacultySlot(day=day, pair=PairSlot(pair), odd=odd, even=even)


def _refs(merges) -> list[str]:
    return sorted(m.ref for m in merges)


def test_vertical_merge_when_odd_equals_even():
    # Однаково для обох тижнів -> 2 рядки однієї колонки (D5:D6).
    merges = plan_body_merges([_slot(["Лекція"], ["Лекція"])], column_count=1)
    assert _refs(merges) == ["D5:D6"]


def test_stream_block_merges_full_columns_as_2xk():
    # Потік: три сусідні групи з однаковим текстом в обидва тижні -> блок 2×3.
    text = "Матан (Лк)\nІваненко І.\nк.A, а.203"
    merges = plan_body_merges([_slot([text, text, text], [text, text, text])], column_count=3)
    assert _refs(merges) == ["D5:F6"]


def test_full_columns_with_different_texts_are_not_block_merged():
    merges = plan_body_merges([_slot(["A", "B"], ["A", "B"])], column_count=2)
    assert _refs(merges) == ["D5:D6", "E5:E6"]


def test_half_row_horizontal_merge_for_identical_odd_text():
    # Однаковий непарний текст у сусідніх колонках, парний різний -> лише непарний рядок.
    merges = plan_body_merges([_slot(["Потік", "Потік", ""], ["", "", "X"])], column_count=3)
    assert _refs(merges) == ["D5:E5"]


def test_half_row_horizontal_merge_for_even_row():
    merges = plan_body_merges([_slot(["", ""], ["Потік", "Потік"])], column_count=2)
    assert _refs(merges) == ["D6:E6"]


def test_no_merge_for_different_texts():
    merges = plan_body_merges([_slot(["A", "B"], ["C", "D"])], column_count=2)
    assert merges == []


def test_no_merge_of_empty_cells():
    merges = plan_body_merges([_slot(["", ""], ["", ""])], column_count=2)
    assert merges == []


def test_mixed_full_and_half_not_merged_horizontally():
    # Колонка D злита вертикально (full), E лише непарна з тим самим текстом —
    # горизонтально їх не зливаємо, щоб не було перетину обʼєднань.
    merges = plan_body_merges([_slot(["X", "X"], ["X", "Y"])], column_count=2)
    assert _refs(merges) == ["D5:D6"]


def test_merges_do_not_overlap_and_follow_slot_rows():
    slots = [
        _slot(["A", "A"], ["A", "A"], pair=1),  # пара 1 -> рядки 5-6: блок D5:E6
        _slot(["B", "B"], ["C", "C"], pair=2),  # пара 2 -> рядки 7-8: половини D7:E7, D8:E8
    ]
    merges = plan_body_merges(slots, column_count=2)
    assert _refs(merges) == ["D5:E6", "D7:E7", "D8:E8"]


def test_faculty_workbook_headers_bands_and_merges():
    from openpyxl import load_workbook

    columns = [
        FacultyColumn(1, "122", 1, "ПЗ"),
        FacultyColumn(2, "121", 1, "ПЗ"),
        FacultyColumn(3, "211", 2, "ПЗ"),
        FacultyColumn(4, "KN-10", None, "ІПЗ"),
        FacultyColumn(5, "KN-2", None, "ІПЗ"),
    ]
    lessons = [
        FacultyLesson(1, 1, 1, Parity.ODD, "Матан (Лк)"),  # група 122 -> колонка E
        FacultyLesson(2, 1, 1, Parity.ODD, "Матан (Лк)"),  # група 121 -> колонка D
        FacultyLesson(3, 1, 1, Parity.BOTH, "Фізика"),     # група 211 -> колонка F
    ]
    content = generate_faculty_workbook("Розклад занять — I семестр", columns, lessons, PAIRS)
    ws = load_workbook(BytesIO(content))["Розклад"]

    # Порядок колонок: курс (None останній), кафедра, природне сортування назви.
    assert [ws.cell(4, c).value for c in range(4, 9)] == ["121", "122", "211", "KN-2", "KN-10"]
    assert ws["A1"].value == "Розклад занять — I семестр"
    assert ws["D2"].value == "I курс"
    assert ws["F2"].value == "II курс"
    assert ws["G2"].value == "Без курсу"
    assert ws["D3"].value == "ПЗ"
    assert ws["G3"].value == "ІПЗ"
    assert ws["A4"].value == "День"

    merged = {str(r) for r in ws.merged_cells.ranges}
    assert "A1:H1" in merged     # заголовок на всю ширину
    assert "D2:E2" in merged     # I курс: 121 і 122
    assert "G2:H2" in merged     # без курсу: KN-2 і KN-10
    assert "D3:E3" in merged     # кафедра ПЗ в межах I курсу
    assert "G3:H3" in merged     # кафедра ІПЗ без курсу
    assert "A5:A8" in merged     # понеділок: 2 пари × 2 рядки
    assert "B5:B6" in merged     # номер пари 1 на два рядки
    assert "C5:C6" in merged     # час пари 1 на два рядки
    assert "D5:E5" in merged     # потік: однаковий непарний текст у 121 і 122
    assert "F5:F6" in merged     # BOTH -> однаковий текст в обидва тижні
    assert ws.freeze_panes == "D5"
    assert ws.print_title_rows == "$1:$4"  # openpyxl читає діапазон у абсолютній формі
    assert ws.page_setup.orientation == "landscape"

    assert ws["D5"].value == "Матан (Лк)"
    assert ws["F5"].value == "Фізика"
    assert ws["E5"].border.top.style == "thin"  # покрита обʼєднанням клітинка теж з рамкою


def test_faculty_workbook_requires_columns():
    import pytest

    with pytest.raises(ValueError):
        generate_faculty_workbook("x", [], [], PAIRS)


# ---------------------------------------------------------------------------
# Безпека комірок: formula injection, назви аркушів
# ---------------------------------------------------------------------------

DANGEROUS = [
    '=HYPERLINK("http://x")',
    "+1-2",
    "-3+4",
    "@SUM(1)",
    "\tтаб",
    "\rповерн",
]


def _all_cells(content: bytes):
    wb = load_workbook(BytesIO(content))
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                yield ws, cell


def _xml_text(text: str) -> str:
    """XML при читанні нормалізує CR до LF; очікуємо саме це, а не втрату тексту."""
    return text.replace("\r", "\n")


def _assert_no_formula_cells(content: bytes) -> None:
    for ws, cell in _all_cells(content):
        assert cell.data_type != "f", f"{ws.title}!{cell.coordinate} збережено як формулу"


@pytest.mark.parametrize("text", DANGEROUS)
def test_group_layout_text_is_never_a_formula(text):
    grid = build_grid([Lesson(1, 1, Parity.ODD, text)], PAIRS)
    content = generate_workbook([("121", grid)])
    _assert_no_formula_cells(content)
    # Видимий текст не змінюється: клітинка містить саме вхідний рядок.
    values = [cell.value for _, cell in _all_cells(content)]
    assert _xml_text(text) in values


@pytest.mark.parametrize("text", DANGEROUS)
def test_faculty_layout_text_is_never_a_formula(text):
    columns = [FacultyColumn(1, text, 1, text)]  # назва групи і кафедри теж користувацькі
    lessons = [FacultyLesson(1, 1, 1, Parity.BOTH, text)]
    content = generate_faculty_workbook(text, columns, lessons, PAIRS)
    _assert_no_formula_cells(content)
    values = [cell.value for _, cell in _all_cells(content)]
    # заголовок, назва групи, кафедра, заняття — тексти збережені
    assert values.count(_xml_text(text)) >= 3


@pytest.mark.parametrize(
    "raw",
    ["КН[1]", "КН:1", "a*b?c", "гр/1", "гр\\1", "'початок'", "   ", ""],
)
def test_group_sheet_titles_with_forbidden_chars_do_not_crash(raw):
    grid = build_grid([Lesson(1, 1, Parity.ODD, "A")], PAIRS)
    content = generate_workbook([(raw, grid)])
    (name,) = load_workbook(BytesIO(content)).sheetnames
    assert name
    assert not set(name) & set("[]:*?/\\")
    assert not name.startswith("'") and not name.endswith("'")
    assert len(name) <= 31


def test_long_sheet_title_truncated_to_31():
    grid = build_grid([], PAIRS)
    content = generate_workbook([("Г" * 40, grid)])
    (name,) = load_workbook(BytesIO(content)).sheetnames
    assert name == "Г" * 31


def test_duplicate_sheet_titles_are_suffixed_case_insensitively():
    grid = build_grid([], PAIRS)
    content = generate_workbook(
        [("121", grid), ("121", grid), ("ab", grid), ("AB", grid), ("ab", grid)]
    )
    names = load_workbook(BytesIO(content)).sheetnames
    assert names == ["121", "121 (2)", "ab", "AB (2)", "ab (3)"]
    assert len({n.casefold() for n in names}) == len(names)


def test_duplicate_long_titles_stay_within_limit():
    grid = build_grid([], PAIRS)
    long_name = "Д" * 31
    content = generate_workbook([(long_name, grid), (long_name, grid)])
    names = load_workbook(BytesIO(content)).sheetnames
    assert names[0] == long_name
    assert names[1].endswith(" (2)")
    assert len(names[1]) <= 31
    assert len(set(names)) == 2


def test_sheet_title_cell_keeps_original_group_name():
    grid = build_grid([], PAIRS)
    content = generate_workbook([("КН[1]", grid)])
    ws: Worksheet = load_workbook(BytesIO(content)).worksheets[0]
    assert ws.title == "КН_1_"
    assert ws["A1"].value == "КН[1]"
