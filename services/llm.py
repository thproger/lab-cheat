from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import litellm
from pydantic import BaseModel, Field

from config import DEFAULT_FALLBACK_MODELS, DEFAULT_LLM_TIMEOUT, DEFAULT_MODEL
from services.observability import observe_generation, record_generation_result
from services.read_question import sanitize_theme


class StructuredLabInput(BaseModel):
    work_number: int | None = Field(
        default=None,
        description="Номер лабораторної роботи (ціле число), або null якщо не вказано",
    )
    theme: str = Field(
        description="Чиста тема лабораторної БЕЗ 'Лабораторна робота №...', без лапок і без крапки в кінці",
    )
    goal: list[str] = Field(
        default_factory=list,
        description="Список пунктів мети роботи без маркерів (1., -, тощо)",
    )
    task: list[str] = Field(
        default_factory=list,
        description="Тільки конкретні вимоги до виконання (без теорії, без прикладів коду, без підписів рисунків/таблиць і без raw-таблиць)",
    )
    theory_summary: str | None = Field(
        default=None,
        description="Дуже стислий конспект ключових вимог/обмежень із теорії, якщо вони впливають на код (наприклад, заборона try/catch)",
    )
    control_questions: list[str] = Field(
        default_factory=list,
        description="Чистий список контрольних питань без нумерації на початку",
    )
    language: str | None = Field(
        default=None,
        description="Мова/стек завдання: python, csharp, html/css/js, javascript тощо",
    )
    sample_inputs: list[str] = Field(
        default_factory=list,
        description="Реалістичні рядки для автовведення в консоль/prompt(), якщо програма просить ввід",
    )


class GeneratedFile(BaseModel):
    name: str = Field(description="Відносне ім'я файлу, наприклад main.py або src/utils.py")
    content: str = Field(description="Повний валідний вміст файлу (код)")
    is_main: bool = Field(
        default=False,
        description="True тільки для головного файлу, який треба запускати або відкривати",
    )


class CodeGenerationResponse(BaseModel):
    files: list[GeneratedFile] = Field(description="Список усіх згенерованих файлів")
    run_command: str | None = Field(
        default=None,
        description="Опціональна команда запуску (наприклад, 'python main.py'). Не використовуй pip install.",
    )
    sample_inputs: list[str] = Field(
        default_factory=list,
        description="Тестові рядки для автовведення в stdin (кожен елемент = окремий рядок input()).",
    )
    summary: str = Field(
        default="",
        description="Короткий опис рішення українською мовою",
    )


class ReportContentResponse(BaseModel):
    conclusion: str = Field(
        description="Академічний висновок до лабораторної роботи українською мовою (2-4 речення)"
    )
    questions_answers: list[str] = Field(
        default_factory=list,
        description="Короткі та точні відповіді на контрольні питання (у форматі 'Питання — відповідь')",
    )


def _extract_json_text(raw: str) -> str:
    stripped = raw.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def _extract_usage(response: Any) -> dict[str, int] | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    prompt_tokens = getattr(usage, "prompt_tokens", None)
    completion_tokens = getattr(usage, "completion_tokens", None)
    total_tokens = getattr(usage, "total_tokens", None)
    details: dict[str, int] = {}
    if isinstance(prompt_tokens, int):
        details["input"] = prompt_tokens
    if isinstance(completion_tokens, int):
        details["output"] = completion_tokens
    if isinstance(total_tokens, int):
        details["total"] = total_tokens
    return details or None


def _safe_target_path(code_dir: Path, raw_name: str) -> Path:
    normalized = raw_name.strip().replace("\\", "/")
    candidate = Path(normalized)
    if candidate.is_absolute() or ".." in candidate.parts or not normalized:
        raise ValueError(f"Небезпечне або порожнє ім'я файлу від LLM: {raw_name!r}")
    root = code_dir.resolve()
    target = (root / candidate).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Шлях виходить за межі робочої папки: {raw_name!r}") from exc
    return target


def write_generated_files(files: list[GeneratedFile], code_dir: str | Path) -> tuple[list[str], str | None]:
    """Safely writes generated files into code_dir and returns (relative_paths, main_file)."""
    root = Path(code_dir)
    root.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    main_file: str | None = None

    for file in files:
        target = _safe_target_path(root, file.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(file.content, encoding="utf-8")
        rel = str(target.relative_to(root.resolve())).replace("\\", "/")
        written.append(rel)
        if file.is_main and main_file is None:
            main_file = rel

    if main_file is None and written:
        for candidate in ("main.py", "app.py", "index.html", "index.js"):
            if candidate in written:
                main_file = candidate
                break
        if main_file is None:
            main_file = written[0]

    return written, main_file


def _call_structured_llm(
    *,
    name: str,
    system_prompt: str,
    user_prompt: str,
    schema: type[BaseModel],
    model: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> BaseModel:
    target_model = model or DEFAULT_MODEL
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    with observe_generation(
        name=name,
        model=target_model,
        input_data={"messages": messages},
        metadata=metadata,
    ) as gen:
        kwargs: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
            "response_format": schema,
            "timeout": DEFAULT_LLM_TIMEOUT,
        }
        if DEFAULT_FALLBACK_MODELS:
            kwargs["fallbacks"] = DEFAULT_FALLBACK_MODELS

        response = litellm.completion(**kwargs)
        raw_content = response.choices[0].message.content
        if isinstance(raw_content, dict):
            parsed = schema.model_validate(raw_content)
        else:
            parsed = schema.model_validate_json(_extract_json_text(str(raw_content)))

        record_generation_result(
            gen,
            output=parsed.model_dump(),
            usage=_extract_usage(response),
            model=getattr(response, "model", None) or target_model,
        )
        return parsed


def generate_code_for_lab(
    data: dict[str, Any],
    *,
    code_dir: str | Path,
    model: str | None = None,
    previous_error: str | None = None,
    previous_files: dict[str, str] | None = None,
    attempt: int = 1,
) -> dict[str, Any]:
    """Generates runnable code files for a lab task and writes them into code_dir."""
    system_prompt = (
        "Ти студент старшого курсу спеціальності «Інженерія програмного забезпечення», який акуратно й чесно пише код до лабораторної роботи.\n"
        "Пиши простий, живий і зрозумілий код, схожий на реальну студентську роботу, а не на корпоративний фреймворк:\n"
        "1. Повертай результат СТРОГО у JSON-форматі згідно зі схемою.\n"
        "2. Позначай is_main=true лише для головного файлу запуску.\n"
        "3. Не переускладнюй архітектуру: без зайвих класів-обгорток, фабрик, патернів заради патернів і надлишкових коментарів до кожного рядка.\n"
        "4. КРИТИЧНЕ ПРАВИЛО ПРО МОВУ: якщо це НЕ фронтенд-файли (.html, .css, .js, .jsx, .ts, .tsx, .vue, .svelte), "
        "категорично ЗАБОРОНЕНО використовувати кирилицю ВЗАГАЛІ — ні в рядках виводу, ні в меню, ні в коментарях, ні в назвах змінних, ні в sample_inputs! "
        "Для Python, C#, C++, C, Java, Go, Rust, SQL, Bash тощо весь код і весь текст у консолі мають бути виключно англійською (ASCII).\n"
        "5. Кирилицю в тексті інтерфейсу можна використовувати ТІЛЬКИ у фронтенд-файлах (.html, .css, .js, .jsx, .ts, .tsx, .vue, .svelte), і навіть там назви змінних/функцій пиши англійською.\n"
        "6. Для Python-завдань використовуй стандартну бібліотеку (якщо умова прямо не вимагає інше). Якщо програма викликає input(), обов'язково додай реалістичні ASCII значення у sample_inputs.\n"
        "7. Для веб-завдань (HTML/CSS/JS) створюй прості й охайні index.html, style.css, script.js: зрозумілі назви класів, нормальна верстка, адаптивність і валідація якщо потрібно. Без пафосного AI-дизайну.\n"
        "8. Якщо сторінка використовує prompt() для імені або вхідних даних, вкажи тестове значення в sample_inputs.\n"
        "9. Для завдань на C# без .csproj пиши один чистий Program.cs, сумісний із C# 5 / .NET Framework csc.exe (без рядкової інтерполяції $\"...\", використовуй string.Format або конкатенацію +; без top-level statements — зі звичайним class Program { static void Main() }).\n"
        "10. У файлах не використовуй абсолютні шляхи або '..'."
    )

    parts = [
        f"Тема: {data.get('topic') or 'Не вказано'}",
        f"Мета: {data.get('goal') or 'Не вказано'}",
    ]
    if data.get("theory"):
        parts.append(f"Теоретичні відомості:\n{data['theory']}")
    parts.append(f"Завдання:\n{data.get('task') or 'Не вказано'}")
    if data.get("tables_text"):
        parts.append(f"Таблиці з умови:\n{data['tables_text']}")

    if previous_error:
        parts.append(
            "\n--- ПОПЕРЕДНЯ СПРОБА ЗАВЕРШИЛАСЯ ПОМИЛКОЮ ---\n"
            f"Помилка / результат перевірки:\n{previous_error}\n"
            "Виправ код так, щоб він виконувався без помилок."
        )
        if previous_files:
            prev_dump = json.dumps(previous_files, ensure_ascii=False, indent=2)
            parts.append(f"Попередні файли:\n{prev_dump[:12000]}")

    parsed: CodeGenerationResponse = _call_structured_llm(
        name="generate_code",
        system_prompt=system_prompt,
        user_prompt="\n\n".join(parts),
        schema=CodeGenerationResponse,
        model=model,
        metadata={"attempt": attempt, "has_retry_error": bool(previous_error)},
    )

    written_files, main_file = write_generated_files(parsed.files, code_dir)
    return {
        "generated_files": written_files,
        "main_file": main_file,
        "run_command": parsed.run_command,
        "sample_inputs": parsed.sample_inputs,
        "code_summary": parsed.summary,
        "files_map": {f.name.replace("\\", "/"): f.content for f in parsed.files},
    }


def generate_report_content(
    data: dict[str, Any],
    *,
    execution_summary: str,
    model: str | None = None,
) -> dict[str, Any]:
    """Generates academic conclusion and control question answers in Ukrainian."""
    control_questions = data.get("control_questions") or []
    system_prompt = (
        "Ти студент, який пише стислий і природний висновок до власної лабораторної роботи українською мовою (2–4 речення, стиль ДСТУ). "
        "Зосередься на тому, що саме було реалізовано, перевірено та які навички закріплено. "
        "НІКОЛИ не згадуй внутрішні інструменти перевірки, Node.js (якщо його не було в завданні), валідатори, LLM або автоматизацію. "
        "Якщо передані контрольні питання — дай короткі й точні відповіді на кожне. "
        "Повертай результат строго у JSON згідно зі схемою."
    )

    parts = [
        f"Тема: {data.get('topic') or 'Не вказано'}",
        f"Мета: {data.get('goal') or 'Не вказано'}",
        f"Завдання: {data.get('task') or 'Не вказано'}",
        f"Результат виконання коду: {execution_summary}",
    ]
    if control_questions:
        parts.append(
            "Контрольні питання:\n" + "\n".join(f"- {q}" for q in control_questions)
        )

    parsed: ReportContentResponse = _call_structured_llm(
        name="generate_report_content",
        system_prompt=system_prompt,
        user_prompt="\n\n".join(parts),
        schema=ReportContentResponse,
        model=model,
        metadata={"questions_count": len(control_questions)},
    )
    return {
        "conclusion": parsed.conclusion,
        "questions_answers": parsed.questions_answers,
    }


def structure_lab_input_with_llm(
    raw_text: str,
    *,
    tables_text: str | None = None,
    fallback_parsed: dict[str, Any] | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Uses a single compact LLM call to accurately structure arbitrary lab instructions."""
    system_prompt = (
        "Ти парсер умов лабораторних робіт українських університетів. "
        "Отримай сирий текст завдання (будь-який формат: 'Тема', 'Мета', 'Короткі теоретичні відомості', "
        "'Порядок виконання роботи', 'Приклад виконання завдань', 'Контрольні питання до захисту' тощо) "
        "і поверни строго структурований JSON за схемою.\n"
        "Правила:\n"
        "1. У полі theme НІКОЛИ не пиши 'Лабораторна робота № ...', назви файлів, дати чи крапку в кінці — тільки саму тему.\n"
        "2. Витягни work_number, якщо номер роботи вказаний у тексті.\n"
        "3. У task включай лише вимоги, які треба реалізувати в програмі. НЕ додавай туди теорію, приклади коду, "
        "підписи 'Рисунок N – ...' / 'Таблиця N – ...' або рядки таблиць із символом '|'.\n"
        "4. Якщо в теорії чи умові є важливі обмеження (наприклад, 'заборонено try/catch', 'використати Parse і TryParse', 'switch'), "
        "обов'язково збережи їх у task або theory_summary.\n"
        "5. У control_questions прибирай номери (1., 2., -).\n"
        "6. Якщо програма має інтерактивне введення (input, Console.ReadLine, prompt), запропонуй короткі реалістичні sample_inputs. "
        "Якщо завдання НЕ фронтенд (не html/css/js/jsx/ts/tsx), усі sample_inputs мають бути виключно англійською (ASCII, наприклад 'Olena', '20')."
    )

    clipped = raw_text.strip()
    if len(clipped) > 12000:
        clipped = clipped[:12000] + "\n... [текст скорочено]"

    parts = [f"Текст умови лабораторної роботи:\n{clipped}"]
    if tables_text:
        parts.append(f"Таблиці з документа:\n{tables_text[:4000]}")

    parsed: StructuredLabInput = _call_structured_llm(
        name="structure_input",
        system_prompt=system_prompt,
        user_prompt="\n\n".join(parts),
        schema=StructuredLabInput,
        model=model,
        metadata={"raw_chars": len(raw_text), "has_tables": bool(tables_text)},
    )

    base = dict(fallback_parsed or {})
    clean_theme = sanitize_theme(
        parsed.theme,
        fallback=sanitize_theme(base.get("topic")),
    )
    goal_text = "\n".join(line.strip() for line in parsed.goal if line.strip()) or base.get("goal")
    task_text = "\n".join(line.strip() for line in parsed.task if line.strip()) or base.get("task")
    questions = [q.strip() for q in parsed.control_questions if q.strip()] or base.get("control_questions") or []

    return {
        **base,
        "topic": clean_theme,
        "work_number": parsed.work_number or base.get("work_number"),
        "goal": goal_text,
        "task": task_text,
        "theory": parsed.theory_summary or base.get("theory"),
        "control_questions": questions,
        "language": parsed.language,
        "suggested_stdin": [str(x) for x in parsed.sample_inputs if str(x).strip()],
        "structured_by_llm": True,
    }


def work_llm(data: dict[str, Any], output_dir: str | Path = "runs/manual/code") -> dict[str, Any]:
    """Зручна сумісна обгортка для прямого виклику генерації коду."""
    return generate_code_for_lab(data, code_dir=output_dir)
