"""Сторінки «Оцінювання проєктної частини»: список спринтів і пунктів, як у Google Doc
курсу, і окрема чиста сторінка на кожен пункт з кнопками «назад», «попередній»,
«наступний».

Дані:
  - items.json — пункти дослівно з документа курсу (id, текст, коротка назва, тип);
  - _items/<id>.md — зміст сторінки пункту. Перший блок між рядками `---` — метадані:
      status: done | partial | todo     (обов'язково)
      evidence: короткий опис доказу    (необов'язково)
    Решта — Markdown. Файл відсутній → сторінка-заглушка зі статусом «не описано».
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import markdown

SITE = Path(__file__).resolve().parent
ITEMS_DIR = SITE / "_items"
OUT_DIR = SITE / "p"

KIND_LABEL = {
    "doc": "Документ",
    "template": "Шаблон / таблиця",
    "meeting": "Зустріч / протокол",
    "diagram": "Діаграма",
    "mockup": "Дизайн / макет",
    "jira": "Jira / трекер",
    "dev": "Розробка",
    "lab": "Лабораторна",
}

def _asset_version() -> str:
    """Короткий хеш CSS і JS: після кожної зміни стилів браузер бере свіжий файл, а не кеш."""
    import hashlib
    digest = hashlib.sha1()
    for name in ("site.css", "site.js"):
        digest.update((SITE / name).read_bytes())
    return digest.hexdigest()[:8]


ASSET_V = _asset_version()

STATUS_LABEL = {
    "done": "Виконано",
    "partial": "Частково",
    "todo": "Не виконано",
    "missing": "Не описано",
}


def esc(value: str) -> str:
    return html.escape(value or "", quote=True)


def load() -> list[dict]:
    data = json.loads((SITE / "items.json").read_text(encoding="utf-8"))
    for sprint in data:
        for item in sprint["items"]:
            item["sprint"] = sprint["n"]
    return data


def flat(data: list[dict]) -> list[dict]:
    return [item for sprint in data for item in sprint["items"]]


def read_md(item_id: str) -> tuple[dict, str] | None:
    path = ITEMS_DIR / f"{item_id}.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    meta: dict = {}
    match = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    if match:
        for line in match.group(1).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip()
        text = text[match.end():]
    return meta, text


MERMAID = (
    '<script type="module">import mermaid from '
    '"https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.esm.min.mjs";'
    'mermaid.initialize({startOnLoad:true,theme:"neutral",securityLevel:"strict"});</script>'
)


def md_to_html(text: str) -> str:
    out = markdown.Markdown(
        extensions=["tables", "fenced_code", "attr_list", "sane_lists", "md_in_html"],
    ).convert(text)
    # ```mermaid → <pre class="mermaid">: діаграма малюється в браузері.
    return re.sub(
        r'<pre><code class="language-mermaid">(.*?)</code></pre>',
        lambda m: f'<pre class="mermaid">{m.group(1)}</pre>',
        out,
        flags=re.S,
    )


def lab_children(item: dict, data: list[dict]) -> list[dict]:
    lab = item["summary_of_lab"]
    related = [it for it in data[item["sprint"]]["items"] if it.get("lab") == lab]
    return related or [it for it in flat(data) if it.get("lab") == lab]


def item_status(item: dict, data: list[dict] | None = None) -> str:
    if item["kind"] == "lab" and item.get("summary_of_lab") and data is not None:
        children = [item_status(child) for child in lab_children(item, data)]
        if children and all(s == "done" for s in children):
            return "done"
        if any(s in ("done", "partial") for s in children):
            return "partial"
        return "todo"
    source = read_md(item.get("same_as") or item["id"])
    if source is None:
        return "missing"
    return source[0].get("status", "missing")


def status_badge(status: str) -> str:
    return f'<span class="ip-status ip-status--{esc(status)}">{esc(STATUS_LABEL.get(status, status))}</span>'


def item_href(item: dict, prefix: str = "") -> str:
    return f"{prefix}{item['id']}.html"


def page_shell(title: str, body: str, *, css: str, js: str, home: str, extra: str = "") -> str:
    return f"""<!doctype html>
<html lang="uk" class="ip-light" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Playfair+Display:wght@600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{css}?v={ASSET_V}">
</head>
<body class="ip-body">
{body}
<script src="{js}?v={ASSET_V}"></script>
{extra}
</body>
</html>
"""


def lab_body(item: dict, data: list[dict]) -> str:
    """Підсумок лабораторної: усі пункти цієї лаби в цьому спринті."""
    lab = item["summary_of_lab"]
    related = lab_children(item, data)
    rows = "".join(
        f'<li><a href="{item_href(it)}">{esc(it["title"])}</a> {status_badge(item_status(it))}</li>'
        for it in related
    )
    note = (
        f"<p>У цьому спринті до лабораторної {lab} належать такі пункти. "
        "Кожен відкривається окремою сторінкою.</p>"
    )
    out = note + f'<ol class="ip-lablist">{rows}</ol>'

    # Лаба в чек-листі курсу розкидана по спринтах: показуємо й решту її пунктів,
    # щоб сторінка будь-якої «Лаби N» давала повну картину.
    own = {it["id"] for it in related}
    for n, sprint in enumerate(data):
        if n == item["sprint"]:
            continue
        others = [
            it for it in sprint["items"]
            if it.get("lab") == lab and it["id"] not in own and it["kind"] != "lab"
        ]
        if not others:
            continue
        other_rows = "".join(
            f'<li><a href="{item_href(it)}">{esc(it["title"])}</a> {status_badge(item_status(it))}</li>'
            for it in others
        )
        out += (
            f"<h2>Пункти лабораторної {lab} у Спринті {n}</h2>"
            f'<ol class="ip-lablist">{other_rows}</ol>'
        )
    return out


# Блоки «потрібно від команди» — робочі нотатки, а не зміст сайту: на сторінки
# вони не потрапляють, а збираються в _items/_dlia-komandy.md.
NEED_RE = re.compile(r'<div class="need">(.*?)</div>', re.S)
NEEDS: list[tuple[dict, str]] = []


def strip_needs(item: dict, content: str) -> str:
    for match in NEED_RE.finditer(content):
        text = re.sub(r"<[^>]+>", "", match.group(1))
        text = html.unescape(" ".join(text.split()))
        text = re.sub(r"^Потрібно від команди:\s*", "", text)
        NEEDS.append((item, text))
    return NEED_RE.sub("", content)


def write_needs_report() -> None:
    lines = [
        "# Що доробити команді",
        "",
        "Згенеровано `build.py` з блоків `need` у `_items/*.md`. На сайті ці блоки не показуються.",
        "",
    ]
    for item, text in NEEDS:
        lines.append(f"- **{item['id']} · {item['title']}** — {text}")
    report = "\n".join(lines) + "\n"
    (ITEMS_DIR / "_dlia-komandy.md").write_text(report, encoding="utf-8")


def render_item(item: dict, prev: dict | None, nxt: dict | None, data: list[dict]) -> None:
    n = item["sprint"]
    sprint_items = data[n]["items"]
    position = sprint_items.index(item) + 1
    source_id = item.get("same_as") or item["id"]
    source = read_md(source_id)
    status = "missing" if source is None else source[0].get("status", "missing")

    if item["kind"] == "lab" and item.get("summary_of_lab"):
        content = lab_body(item, data)
        if source is not None:
            content = md_to_html(source[1]) + content
        status = item_status(item, data)
    elif source is None:
        content = (
            '<div class="ip-empty"><p><strong>Сторінку ще не описано.</strong></p>'
            "<p>Тут має бути результат цього пункту.</p></div>"
        )
    else:
        content = md_to_html(source[1])

    if item.get("same_as"):
        original = next(it for it in flat(data) if it["id"] == item["same_as"])
        content = (
            f'<p class="ip-note">Пункт повторює <a href="{item_href(original)}">Спринт '
            f'{original["sprint"]}</a>: виконувався тоді, оцінюється в Спринті {n}.</p>'
            + content
        )

    if not item.get("same_as"):
        content = strip_needs(item, content)
    else:
        content = NEED_RE.sub("", content)

    back = f"../sprint-{n}.html#{item['id']}"
    prev_html = (
        f'<a class="ip-nav ip-nav--prev" href="{item_href(prev)}" rel="prev" title="{esc(prev["title"])}">'
        f'<span class="ip-nav__dir">← Попередній</span><span class="ip-nav__title">{esc(prev["title"])}</span></a>'
        if prev else '<span class="ip-nav ip-nav--prev ip-nav--off"></span>'
    )
    next_html = (
        f'<a class="ip-nav ip-nav--next" href="{item_href(nxt)}" rel="next" title="{esc(nxt["title"])}">'
        f'<span class="ip-nav__dir">Наступний →</span><span class="ip-nav__title">{esc(nxt["title"])}</span></a>'
        if nxt else '<span class="ip-nav ip-nav--next ip-nav--off"></span>'
    )
    roles = f'<span>{esc(item["roles"])}</span>' if item.get("roles") else ""
    # Формулювання з документа курсу показуємо, лише якщо воно не дублює заголовок.
    task_html = (
        f'<p class="ip-task">{esc(item["text"])}</p>'
        if item["text"].strip(" .") != item["title"].strip(" .") else ""
    )
    body = f"""<div class="ip-wrap">
<nav class="ip-top" aria-label="Навігація">
  <a class="ip-back" href="{back}" data-back>← Спринт {n}</a>
  <span class="ip-pos">Пункт {position} з {len(sprint_items)}</span>
</nav>
<main class="ip-main" id="main">
  <header class="ip-head">
    <p class="ip-eyebrow">Спринт {n} · {esc(KIND_LABEL.get(item["kind"], ""))}</p>
    <h1>{esc(item["title"])}</h1>
    {task_html}
    <div class="ip-meta">{status_badge(status)}{roles}</div>
  </header>
  <article class="ip-content prose">
{content}
  </article>
</main>
<nav class="ip-foot" aria-label="Перехід між пунктами">
  {prev_html}
  <a class="ip-list" href="{back}" data-back>До списку</a>
  {next_html}
</nav>
</div>"""
    html_doc = page_shell(
        f"{item['title']} · Спринт {n}", body, css="../site.css", js="../site.js", home="../../../index.html",
        extra=MERMAID if 'class="mermaid"' in content else "",
    )
    (OUT_DIR / f"{item['id']}.html").write_text(html_doc, encoding="utf-8")


def sprint_list_html(sprint: dict, prefix: str, data: list[dict] | None = None) -> str:
    """Список пунктів спринту як у документі курсу; кожен пункт — посилання."""
    rows = []
    for item in sprint["items"]:
        status = item_status(item, data)
        rows.append(
            f'<li id="{item["id"]}" class="ev-item ev-item--{item["kind"]}">'
            f'<a href="{prefix}{item["id"]}.html">'
            f'<span class="ev-item__text">{esc(item["text"])}</span>'
            f'<span class="ev-item__meta"><span class="ev-kind">{esc(KIND_LABEL[item["kind"]])}</span>'
            f"{status_badge(status)}</span></a></li>"
        )
    return f'<ul class="ev-list">{"".join(rows)}</ul>'


def counts(sprint: dict) -> tuple[int, int, int]:
    statuses = [item_status(item) for item in sprint["items"] if item["kind"] != "lab"]
    return (
        sum(s == "done" for s in statuses),
        sum(s == "partial" for s in statuses),
        len(statuses),
    )


def evaluation_section(data: list[dict], prefix: str, sprint_prefix: str, collapsed: bool = False) -> str:
    """Усі спринти з підпунктами, як у Google Doc: для головної й окремої сторінки."""
    blocks = []
    for sprint in data:
        n = sprint["n"]
        done, partial, total = counts(sprint)
        intro = "".join(f"<p>{esc(line)}</p>" for line in sprint["intro"])
        state = "" if collapsed else " open"
        blocks.append(f"""<details class="ev-sprint" id="ev-sprint-{n}"{state}>
<summary><span class="ev-sprint__n">{n}</span><span class="ev-sprint__title">{esc(sprint['heading'])}</span>
<span class="ev-sprint__count">{done} виконано · {partial} частково · {total} пунктів</span></summary>
<div class="ev-sprint__body">{intro}{sprint_list_html(sprint, prefix, data)}
<p class="ev-sprint__more"><a href="{sprint_prefix}sprint-{n}.html">Сторінка спринту {n} →</a> · <a href="{sprint_prefix}report-{n}.html">Звіт за спринт {n} →</a></p></div>
</details>""")
    return "".join(blocks)


def build(data: list[dict] | None = None) -> list[dict]:
    data = data or load()
    OUT_DIR.mkdir(exist_ok=True)
    items = flat(data)
    NEEDS.clear()
    for index, item in enumerate(items):
        prev = items[index - 1] if index > 0 else None
        nxt = items[index + 1] if index + 1 < len(items) else None
        render_item(item, prev, nxt, data)
    write_needs_report()
    return data
