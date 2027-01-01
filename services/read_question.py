from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document

SECTION_ALIASES = {
    "topic": [r"тема роботи", r"тема"],
    "goal": [r"мета роботи", r"мета"],
    "theory": [
        r"короткі теоретичні відомості",
        r"теоретичні відомості",
        r"теорія",
    ],
    "task": [
        r"порядок виконання роботи",
        r"завдання до лабораторної роботи",
        r"хід роботи",
        r"виконання роботи",
        r"завдання",
    ],
    "example": [
        r"приклад виконання завдань",
        r"приклад виконання завдання",
        r"приклад виконання",
        r"приклади виконання",
    ],
    "control_questions": [
        r"контрольні питання до захисту",
        r"контрольні питання",
        r"питання для самоперевірки",
        r"питання до захисту",
    ],
}

WORK_NUMBER_RE = re.compile(
    r"лабораторн[аої]?\s+робот[аи]\s*(?:№|#)?\s*(\d+)",
    flags=re.IGNORECASE,
)
LAB_HEADER_PREFIX_RE = re.compile(
    r"^\s*лабораторн[аої]?\s+робот[аи]\s*(?:№|#)?\s*\d*\s*[–—\-:.]?\s*",
    flags=re.IGNORECASE,
)
LAB_HEADER_LINE_RE = re.compile(
    r"^\s*лабораторн[аої]?\s+робот[аи]\s*(?:№|#)?\s*\d*\s*[–—\-:.]?\s*$",
    flags=re.IGNORECASE,
)
FILENAME_STAMP_RE = re.compile(
    r"^\s*(?:input[-_]|lab[-_]?)?[\w.\-]+\.(?:docx?|pdf)\s*\d{2}\.\d{2}\.\d{4}\s*$",
    flags=re.IGNORECASE,
)
PAGE_NUMBER_LINE_RE = re.compile(r"^\s*\d{1,3}\s*$")
FIG_CAPTION_RE = re.compile(r"^(?:рис\.?|рисунок)\s*\d+\s*[–—\-:.]", flags=re.IGNORECASE)
TABLE_CAPTION_RE = re.compile(r"^(?:табл\.?|таблиця)\s*\d+\s*[–—\-:.]", flags=re.IGNORECASE)
PIPE_ROW_RE = re.compile(r"\|")
LIST_MARKER_PREFIX_RE = re.compile(r"^\s*(?:\d+[.)]|[a-zа-яіїєґ][.)]|[-–—•*])\s+", flags=re.IGNORECASE)


def sanitize_theme(theme: str | None, fallback: str = "Лабораторна робота") -> str:
    """Cleans report theme: removes 'Лабораторна робота № X', quotes, newlines, and trailing dots."""
    if not theme:
        return fallback
    cleaned_lines: list[str] = []
    for raw in str(theme).splitlines():
        line = raw.strip()
        if not line:
            continue
        if FILENAME_STAMP_RE.match(line) or PAGE_NUMBER_LINE_RE.match(line):
            continue
        if LAB_HEADER_LINE_RE.match(line):
            continue
        line = LAB_HEADER_PREFIX_RE.sub("", line).strip()
        if line:
            cleaned_lines.append(line)

    merged = " ".join(cleaned_lines)
    merged = re.sub(r"\s+", " ", merged).strip()
    merged = merged.rstrip(".,;:").strip()
    merged = merged.strip("«»\"'“”").strip()
    merged = merged.rstrip(".,;:").strip()
    return merged or fallback


def _strip_noise_lines(text: str) -> str:
    kept: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if FILENAME_STAMP_RE.match(line):
            continue
        if PAGE_NUMBER_LINE_RE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept)


def _match_heading(line: str) -> tuple[str | None, str]:
    cleaned = line.strip()
    for key, aliases in SECTION_ALIASES.items():
        pattern = r"^(?:" + "|".join(aliases) + r")\s*:?\s*(.*)$"
        m = re.match(pattern, cleaned, flags=re.IGNORECASE)
        if m:
            return key, m.group(1).strip()
    return None, cleaned


def extract_work_number(text: str) -> int | None:
    """Attempts to detect the lab work number from text."""
    match = WORK_NUMBER_RE.search(text or "")
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def extract_images(doc: Document, out_dir: Path) -> list[str]:
    """Зберігає вбудовані зображення з .docx у вказану папку."""
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    idx = 1
    for rel in doc.part.rels.values():
        if "image" in str(rel.target_ref):
            ext = Path(rel.target_ref).suffix or ".png"
            img_path = out_dir / f"image_{idx}{ext}"
            img_path.write_bytes(rel.target_part.blob)
            saved.append(str(img_path))
            idx += 1
    return saved


def _extract_tables_structured(
    doc: Document,
    table_titles: list[str] | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """Extracts DOCX tables into structured dicts (for report rendering) and text (for LLM context)."""
    titles = table_titles or []
    structured: list[dict[str, Any]] = []
    text_lines: list[str] = []

    for t_idx, table in enumerate(doc.tables):
        rows: list[list[str]] = []
        for row in table.rows:
            cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
            if any(cells):
                rows.append(cells)
        if not rows:
            continue

        title = titles[t_idx] if t_idx < len(titles) else f"Таблиця {t_idx + 1}"
        if rows and rows[0] and rows[0][0] in {"№", "#"}:
            for r_i, row in enumerate(rows[1:], start=1):
                if row and not row[0]:
                    row[0] = str(r_i)

        structured.append({"title": title, "rows": rows})
        text_lines.append(f"{title}:")
        for row in rows:
            text_lines.append(" | ".join(row))

    return structured, ("\n".join(text_lines) if text_lines else None)


def _clean_task_lines(lines: list[str]) -> tuple[list[str], list[str]]:
    """Removes standalone figure/table caption lines and raw pipe rows from task bullets."""
    clean: list[str] = []
    table_titles: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if FILENAME_STAMP_RE.match(line) or PAGE_NUMBER_LINE_RE.match(line):
            continue
        if FIG_CAPTION_RE.match(line):
            continue
        if TABLE_CAPTION_RE.match(line):
            table_titles.append(line.rstrip(":"))
            continue
        if PIPE_ROW_RE.search(line) and line.count("|") >= 2:
            continue
        clean.append(line)
    return clean, table_titles


def _clean_question_lines(lines: list[str]) -> list[str]:
    cleaned: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line or FILENAME_STAMP_RE.match(line) or PAGE_NUMBER_LINE_RE.match(line):
            continue
        line = LIST_MARKER_PREFIX_RE.sub("", line).strip()
        if line:
            cleaned.append(line)
    return cleaned


def parse_lab_text(text: str) -> dict[str, Any]:
    """Спільний парсер для будь-якого тексту (і з .docx, і з промпту)."""
    clean_text = _strip_noise_lines(text)
    sections: dict[str, list[str]] = {k: [] for k in SECTION_ALIASES}
    current_key: str | None = None
    unmatched_header: list[str] = []

    for line in clean_text.splitlines():
        line = line.strip()
        if not line:
            continue

        key, rest = _match_heading(line)
        if key:
            current_key = key
            if rest:
                sections[current_key].append(rest)
        elif current_key:
            sections[current_key].append(line)
        else:
            unmatched_header.append(line)

    has_any_section = any(sections.values())
    work_number = extract_work_number(clean_text)

    if not has_any_section and unmatched_header:
        clean_task, table_titles = _clean_task_lines(unmatched_header)
        return {
            "topic": None,
            "goal": None,
            "theory": None,
            "task": "\n".join(clean_task).strip(),
            "example": None,
            "control_questions": [],
            "work_number": work_number,
            "table_titles": table_titles,
            "raw_text": clean_text,
        }

    raw_topic = "\n".join(sections["topic"]).strip() or "\n".join(unmatched_header).strip()
    topic = sanitize_theme(raw_topic, fallback="") or None

    clean_task, table_titles = _clean_task_lines(sections["task"])
    goal_lines = [LIST_MARKER_PREFIX_RE.sub("", line).strip() for line in sections["goal"] if line.strip()]
    example_text = "\n".join(sections["example"]).strip() or None

    return {
        "topic": topic,
        "goal": "\n".join(goal_lines).strip() or None,
        "theory": "\n".join(sections["theory"]).strip() or None,
        "task": "\n".join(clean_task).strip() or None,
        "example": example_text,
        "control_questions": _clean_question_lines(sections["control_questions"]),
        "work_number": work_number,
        "table_titles": table_titles,
        "raw_text": clean_text,
    }


def parse_lab_docx_universal(file_path: str, images_dir: str | None = None) -> dict[str, Any]:
    """Читає .docx файл і повертає структуровані секції, таблиці окремо, raw_text та шляхи до картинок."""
    path = Path(file_path)
    if not path.exists() or path.suffix.lower() != ".docx":
        return {"error": f"Файл не знайдено або це не .docx: {path}"}

    try:
        doc = Document(str(path))
    except Exception as e:
        return {"error": f"Не вдалося відкрити файл: {e}"}

    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    full_text = "\n".join(paragraphs)
    parsed = parse_lab_text(full_text)

    table_titles = parsed.pop("table_titles", [])
    tables, tables_text = _extract_tables_structured(doc, table_titles=table_titles)
    parsed["tables"] = tables
    parsed["tables_text"] = tables_text

    parsed["images"] = extract_images(doc, Path(images_dir)) if images_dir else []
    parsed["source"] = "file"
    return parsed


def parse_lab_input(
    file_path: str | None = None,
    prompt: str | None = None,
    images_dir: str | None = None,
) -> dict[str, Any]:
    """
    Головна функція-обгортка (для FastMCP / LangGraph / Web UI):
    - якщо є file_path — бере дані з файлу;
    - якщо файлу немає, але є prompt — парсить промпт;
    - якщо є обидва — бере файл як основу і дозаповнює/уточнює з промпту.
    """
    if not file_path and not prompt:
        return {"error": "Потрібно передати file_path або prompt."}

    from_file = None
    if file_path:
        from_file = parse_lab_docx_universal(file_path, images_dir=images_dir)
        if "error" in from_file:
            if not prompt:
                return from_file
            from_file = None

    from_prompt = parse_lab_text(prompt) if prompt else None
    if from_prompt is not None:
        from_prompt.pop("table_titles", None)

    if from_file and not from_prompt:
        return from_file

    if from_prompt and not from_file:
        from_prompt["images"] = []
        from_prompt["tables"] = []
        from_prompt["tables_text"] = None
        from_prompt["source"] = "prompt"
        return from_prompt

    task_value = from_file["task"] or from_prompt["task"]
    if from_file["task"] and from_prompt["task"] and from_prompt["task"] not in from_file["task"]:
        task_value = f"{from_file['task']}\n{from_prompt['task']}"

    raw_combined = "\n\n".join(
        part for part in (from_file.get("raw_text"), f"Додаткові вимоги:\n{prompt}" if prompt else None) if part
    )

    return {
        "topic": from_file["topic"] or from_prompt["topic"],
        "goal": from_file["goal"] or from_prompt["goal"],
        "theory": from_file["theory"] or from_prompt["theory"],
        "task": task_value,
        "example": from_file.get("example") or from_prompt.get("example"),
        "control_questions": from_file["control_questions"] or from_prompt["control_questions"],
        "work_number": from_file.get("work_number") or from_prompt.get("work_number"),
        "tables": from_file.get("tables") or [],
        "tables_text": from_file.get("tables_text"),
        "images": from_file["images"],
        "raw_text": raw_combined,
        "source": "file+prompt",
    }


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    sample_doc = project_root / "lab.docx"
    print("1. З файлу:", parse_lab_input(file_path=str(sample_doc)))
