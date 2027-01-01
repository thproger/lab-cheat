from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt
from pydantic import BaseModel, Field

from config import BASE_DIR, DEFAULT_TEMPLATE_PATH
from services.read_question import sanitize_theme

CAPTION_NOISE_RE = re.compile(
    r"^(?:рис\.?|рисунок|табл\.?|таблиця)\s*\d+\s*(?:[–—\-:.]|$)",
    flags=re.IGNORECASE,
)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
SKIP_DIR_NAMES = {"__pycache__", ".git", ".venv", "node_modules", ".pytest_cache"}
SKIP_FILE_SUFFIXES = {".pyc", ".pyo", ".pyd", ".exe", ".dll", ".so", ".bin", ".zip", ".docx", ".pdf"}
MAX_LISTING_FILE_BYTES = 200_000


class Report(BaseModel):
    theme: str = Field(description="Тема лабораторної роботи")
    goal: str | None = Field(default=None, description="Мета лабораторної роботи")
    task: str = Field(description="Завдання, яке потрібно виконати")
    work_number: int = Field(description="Номер лабораторної роботи")
    variant: int = Field(description="Варіант здобувача")
    teacher: str = Field(description="Викладач")
    reglaments: str | None = Field(default="", description="Регалії викладача")
    discipline: str = Field(description="Дисципліна з якої оформлюється звіт")
    code_dir: str | None = Field(default=None, description="Шлях до папки з кодом лабораторної роботи")
    images_dir: str | None = Field(default=None, description="Шлях до папки з результатом виконання коду")
    conclusion: str | None = Field(default=None, description="Висновки до лабораторної роботи")
    questions: str | list[str] | None = Field(
        default=None,
        description="Контрольні питання або відповіді на контрольні питання",
    )
    tables: list[dict[str, Any]] | None = Field(
        default=None,
        description="Структуровані таблиці з умови завдання (title, rows)",
    )
    template_path: str | None = Field(
        default=None,
        description="Шлях до .docx шаблону титульної сторінки (за замовчуванням res.docx)",
    )
    output_path: str | None = Field(
        default=None,
        description="Куди зберегти готовий .docx звіт (за замовчуванням result.docx)",
    )


def format_list_dstu(items: list[str]) -> list[str]:
    clean_items = [item.strip().lstrip("-–—•*").strip() for item in items if item.strip()]
    clean_items = [
        item
        for item in clean_items
        if not CAPTION_NOISE_RE.match(item) and not (item.count("|") >= 2)
    ]
    result: list[str] = []

    for i, item in enumerate(clean_items):
        text = item.rstrip(".,;:")
        if not text:
            continue
        text = text[0].lower() + text[1:]
        result.append(text)

    formatted: list[str] = []
    for i, text in enumerate(result):
        end_char = "." if i == len(result) - 1 else ";"
        formatted.append(f"{text}{end_char}")

    return formatted


def _add_word_table(doc: Document, title: str | None, rows: list[list[str]]) -> None:
    if not rows:
        return
    if title:
        p_t = doc.add_paragraph()
        p_t.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_t.paragraph_format.first_line_indent = Cm(1.25)
        p_t.paragraph_format.space_before = Pt(6)
        p_t.paragraph_format.space_after = Pt(3)
        p_t.paragraph_format.line_spacing = 1.15
        rt = p_t.add_run(title)
        rt.font.name = "Times New Roman"
        rt.font.size = Pt(12)
        rt.italic = True

    col_count = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=col_count)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    for r_idx, row_vals in enumerate(rows):
        for c_idx in range(col_count):
            cell = table.cell(r_idx, c_idx)
            val = row_vals[c_idx] if c_idx < len(row_vals) else ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if c_idx != 1 or r_idx == 0 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.first_line_indent = Cm(0)
            run = p.add_run(str(val))
            run.font.name = "Times New Roman"
            run.font.size = Pt(12)
            if r_idx == 0:
                run.bold = True


def add_dash_list(doc: Document, items: list[str]) -> None:
    if not items:
        return
    numbering = doc.part.numbering_part.numbering_definitions._numbering
    abs_id = (
        max(
            (
                int(e.get(qn("w:abstractNumId")))
                for e in numbering.findall(qn("w:abstractNum"))
            ),
            default=0,
        )
        + 1
    )
    num_id = (
        max(
            (int(e.get(qn("w:numId"))) for e in numbering.findall(qn("w:num"))),
            default=0,
        )
        + 1
    )

    numbering.append(
        parse_xml(f"""
        <w:abstractNum {nsdecls("w")} w:abstractNumId="{abs_id}">
            <w:lvl w:ilvl="0">
                <w:start w:val="1"/>
                <w:numFmt w:val="bullet"/>
                <w:lvlText w:val="–"/>
                <w:lvlJc w:val="left"/>
                <w:pPr>
                    <w:ind w:left="0" w:firstLine="709"/>
                    <w:tabs>
                        <w:tab w:val="num" w:pos="992"/>
                    </w:tabs>
                </w:pPr>
                <w:rPr>
                    <w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/>
                </w:rPr>
            </w:lvl>
        </w:abstractNum>
    """)
    )
    numbering.append(
        parse_xml(
            f'<w:num {nsdecls("w")} w:numId="{num_id}"><w:abstractNumId'
            f' w:val="{abs_id}"/></w:num>'
        )
    )

    for item in items:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p._p.get_or_add_pPr().append(
            parse_xml(
                f'<w:numPr {nsdecls("w")}><w:ilvl w:val="0"/><w:numId'
                f' w:val="{num_id}"/></w:numPr>'
            )
        )
        run = p.add_run(item)
        run.font.name = "Times New Roman"
        run.font.size = Pt(14)


def replace_tags(doc: Document, replacements: dict[str, str]) -> None:
    paragraphs = list(doc.paragraphs) + [
        p
        for table in doc.tables
        for row in table.rows
        for cell in row.cells
        for p in cell.paragraphs
    ]
    for p in paragraphs:
        if not p.runs:
            continue
        replaced_in_run = False
        for run in p.runs:
            for key, value in replacements.items():
                if key in run.text:
                    run.text = run.text.replace(key, value)
                    replaced_in_run = True

        # Fallback: handle placeholder split across multiple runs in the same paragraph.
        full_text = "".join(run.text for run in p.runs)
        if not replaced_in_run and any(key in full_text for key in replacements):
            updated = full_text
            for key, value in replacements.items():
                updated = updated.replace(key, value)
            if updated != full_text:
                p.runs[0].text = updated
                for run in p.runs[1:]:
                    run.text = ""


def _add_body_paragraph(doc: Document, label: str | None = None, text: str | None = None) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.first_line_indent = Cm(1.25)

    if label:
        r_label = p.add_run(label)
        r_label.bold = True
        r_label.font.name = "Times New Roman"
        r_label.font.size = Pt(14)
    if text:
        prefix = " " if label else ""
        r_text = p.add_run(prefix + text)
        r_text.font.name = "Times New Roman"
        r_text.font.size = Pt(14)


def _iter_code_files(code_dir: Path) -> list[Path]:
    files: list[Path] = []
    if not code_dir.exists() or not code_dir.is_dir():
        return files
    for path in sorted(code_dir.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.relative_to(code_dir).parts):
            continue
        if path.suffix.lower() in SKIP_FILE_SUFFIXES:
            continue
        if path.stat().st_size > MAX_LISTING_FILE_BYTES:
            continue
        files.append(path)
    return files


def _iter_image_files(images_dir: Path) -> list[Path]:
    if not images_dir.exists() or not images_dir.is_dir():
        return []
    return [
        path
        for path in sorted(images_dir.iterdir())
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    ]


def _resolve_template(template_path: str | None) -> Path:
    if template_path:
        p = Path(template_path)
        return p if p.is_absolute() else (BASE_DIR / p).resolve()
    return DEFAULT_TEMPLATE_PATH


def _resolve_output(output_path: str | None) -> Path:
    if output_path:
        p = Path(output_path)
        return p if p.is_absolute() else (BASE_DIR / p).resolve()
    return (BASE_DIR / "result.docx").resolve()


def _format_questions_lines(questions: str | list[str] | None) -> list[str]:
    if not questions:
        return []
    if isinstance(questions, list):
        return [q.strip() for q in questions if q and q.strip()]
    return [line.strip() for line in questions.splitlines() if line.strip()]


def _remove_paragraph(paragraph) -> None:
    el = paragraph._element
    parent = el.getparent()
    if parent is not None:
        parent.remove(el)


def _fit_title_page_to_one_page(doc: Document, *, clean_theme: str, discipline: str) -> None:
    """Ensures the title page always fits on a single A4 page without spilling over."""
    title_paragraphs = list(doc.paragraphs)
    if not title_paragraphs:
        return

    # Normalize spacing on title paragraphs and signature table cells.
    for p in title_paragraphs:
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(0)
                    p.paragraph_format.line_spacing = 1.15

    # Estimate extra wrapped lines introduced by long theme / discipline values.
    chars_per_line = 50
    theme_lines = max(1, math.ceil((len(clean_theme) + 2) / chars_per_line))
    disc_lines = max(1, math.ceil((len(discipline) + 14) / chars_per_line))
    extra_lines = (theme_lines - 1) + (disc_lines - 1)

    # Tighten font slightly only for unusually long themes.
    if len(clean_theme) > 80:
        for p in title_paragraphs:
            if clean_theme in p.text:
                for r in p.runs:
                    r.font.size = Pt(12)

    # Collect empty spacer paragraphs in top vs bottom gaps so we remove excess spacers cleanly.
    empty_indices = [i for i, p in enumerate(title_paragraphs) if not p.text.strip()]
    for idx in empty_indices:
        title_paragraphs[idx].paragraph_format.line_spacing = 1.0 if extra_lines >= 2 else 1.15

    # Always trim at least 2 bottom spacers when there is extra wrapping, keeping at least 1 spacer per gap.
    to_remove_count = min(max(0, extra_lines + 1), max(0, len(empty_indices) - 3))
    if len(empty_indices) > 8 and to_remove_count < 2:
        to_remove_count = 2

    # Remove from the end of the bottom spacer block first, preserving balanced layout.
    removable = list(reversed(empty_indices))
    removed = 0
    for idx in removable:
        if removed >= to_remove_count:
            break
        # Keep at least 1 empty paragraph near the top (before ЗВІТ) and 1 before city/year.
        if idx in (empty_indices[0], empty_indices[-1]):
            continue
        _remove_paragraph(title_paragraphs[idx])
        removed += 1


def create_response(data: Report | dict[str, Any]) -> dict[str, Any]:
    """Формує оформлений .docx звіт за шаблоном res.docx і повертає метадані результату."""
    if isinstance(data, dict):
        data = Report.model_validate(data)

    template_file = _resolve_template(data.template_path)
    if not template_file.exists() or template_file.suffix.lower() != ".docx":
        return {"status": "error", "error": f"Файл шаблону не знайдено або це не .docx: {template_file}"}

    try:
        doc = Document(str(template_file))
    except Exception as e:
        return {"status": "error", "error": f"Не вдалося відкрити шаблон: {e}"}

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(14)

    clean_theme = sanitize_theme(data.theme)
    clean_discipline = (data.discipline or "").strip()

    replace_tags(
        doc,
        {
            "VARIANT": str(data.variant),
            "THEME": clean_theme,
            "DISCIPLINE": clean_discipline,
            "REGLAMENTS": data.reglaments or "",
            "TEACHER": data.teacher or "",
            "NUMBER": str(data.work_number),
        },
    )

    _fit_title_page_to_one_page(doc, clean_theme=clean_theme, discipline=clean_discipline)

    p_title = doc.add_paragraph()
    p_title.paragraph_format.page_break_before = True
    r_title = p_title.add_run(f"ЛАБОРАТОРНА РОБОТА {data.work_number}")
    r_title.bold = True
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(14)
    p_title.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(0)
    p_title.paragraph_format.line_spacing = 1.5

    _add_body_paragraph(doc, label="Тема:", text=clean_theme + ".")

    if data.goal and data.goal.strip():
        goal_lines = [line.strip() for line in data.goal.splitlines() if line.strip()]
        if len(goal_lines) == 1:
            _add_body_paragraph(doc, label="Мета:", text=goal_lines[0].rstrip(".") + ".")
        else:
            _add_body_paragraph(doc, label="Мета:")
            add_dash_list(doc, format_list_dstu(goal_lines))

    task_lines = [line.strip() for line in (data.task or "").splitlines() if line.strip()]
    task_bullets = format_list_dstu(task_lines)
    if task_bullets:
        _add_body_paragraph(doc, label="Завдання:")
        if len(task_bullets) == 1:
            # Single clean sentence instead of a lonely bullet.
            single = task_bullets[0]
            single = single[0].upper() + single[1:] if single else single
            _add_body_paragraph(doc, text=single)
        else:
            add_dash_list(doc, task_bullets)

    if data.tables:
        for tbl in data.tables:
            rows = tbl.get("rows") or []
            if rows:
                _add_word_table(doc, tbl.get("title"), rows)

    files_included: list[str] = []
    if data.code_dir:
        code_dir = Path(data.code_dir)
        for file in _iter_code_files(code_dir):
            try:
                content = file.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue

            rel_name = str(file.relative_to(code_dir)).replace("\\", "/")
            _add_body_paragraph(doc, label=f"Лістинг коду {rel_name}:")

            p_code = doc.add_paragraph()
            r_code = p_code.add_run(content)
            r_code.font.name = "Courier New"
            r_code.font.size = Pt(10)
            fmt = p_code.paragraph_format
            fmt.alignment = WD_ALIGN_PARAGRAPH.LEFT
            fmt.line_spacing = 1.15
            fmt.space_before = Pt(0)
            fmt.space_after = Pt(6)
            fmt.first_line_indent = Cm(0)
            files_included.append(rel_name)

    images_included: list[str] = []
    if data.images_dir:
        images_dir = Path(data.images_dir)
        for idx, img_file in enumerate(_iter_image_files(images_dir), start=1):
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.first_line_indent = Cm(0)
            p_img.paragraph_format.space_before = Pt(6)
            p_img.paragraph_format.space_after = Pt(4)

            run = p_img.add_run()
            run.add_picture(str(img_file), width=Cm(14.5))

            p_cap = doc.add_paragraph(f"Рисунок {idx}")
            p_cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_cap.paragraph_format.first_line_indent = Cm(0)
            p_cap.paragraph_format.space_before = Pt(0)
            p_cap.paragraph_format.space_after = Pt(6)
            p_cap.paragraph_format.line_spacing = 1.5
            for r in p_cap.runs:
                r.font.name = "Times New Roman"
                r.font.size = Pt(14)
            images_included.append(img_file.name)

    if data.conclusion and data.conclusion.strip():
        conclusion_lines = [line.strip() for line in data.conclusion.splitlines() if line.strip()]
        _add_body_paragraph(doc, label="Висновок:", text=conclusion_lines[0])
        for extra_line in conclusion_lines[1:]:
            _add_body_paragraph(doc, text=extra_line)

    question_lines = _format_questions_lines(data.questions)
    if question_lines:
        _add_body_paragraph(doc, label="Контрольні питання:")
        for line in question_lines:
            _add_body_paragraph(doc, text=line)

    output_file = _resolve_output(data.output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_file))

    return {
        "status": "ok",
        "output_path": str(output_file),
        "template_path": str(template_file),
        "files_included": files_included,
        "images_included": images_included,
    }


if __name__ == "__main__":
    sample = Report(
        theme="JavaScript. Маніпулювання стилями CSS",
        work_number=9,
        goal="Закріпити навички маніпулювання стилями CSS через JavaScript",
        task="Розробити гру «21»\nВрахувати валідацію та адаптивність",
        variant=15,
        teacher="Світлана БОРОВЛЬОВА",
        reglaments="старша викладачка",
        discipline="Фронтенд-розробка",
        code_dir=str(BASE_DIR / "files"),
        images_dir=str(BASE_DIR / "images"),
        conclusion="Під час виконання лабораторної роботи було закріплено навички роботи з DOM та стилями CSS через JavaScript.",
        output_path=str(BASE_DIR / "result.docx"),
    )
    print(create_response(sample))
