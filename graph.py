from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph

from config import (
    DEFAULT_DISCIPLINE,
    DEFAULT_MAX_RETRIES,
    DEFAULT_MODEL,
    DEFAULT_REGLAMENTS,
    DEFAULT_RUNS_DIR,
    DEFAULT_TEACHER,
    DEFAULT_TEMPLATE_PATH,
    DEFAULT_VARIANT,
    DEFAULT_WORK_NUMBER,
)
from services.llm import (
    generate_code_for_lab,
    generate_report_content,
    structure_lab_input_with_llm,
)
from services.observability import (
    create_langgraph_callback,
    flush_langfuse,
    trace_context,
)
from services.read_question import parse_lab_input, sanitize_theme
from services.response import Report, create_response
from services.runner import run_generated_code
from state import State


def _build_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{uuid.uuid4().hex[:6]}"


def parse_input_node(state: State) -> dict[str, Any]:
    """Parses prompt and/or .docx file, optionally enriching with one fast LLM structuring call."""
    input_images_dir = state.get("input_images_dir")
    parsed = parse_lab_input(
        file_path=state.get("file_path"),
        prompt=state.get("prompt"),
        images_dir=input_images_dir,
    )
    if "error" in parsed:
        return {
            "status": "failed",
            "error": parsed["error"],
        }

    use_llm_parser = state.get("use_llm_parser", True)
    raw_text = parsed.get("raw_text") or ""
    if use_llm_parser and raw_text.strip():
        try:
            parsed = structure_lab_input_with_llm(
                raw_text,
                tables_text=parsed.get("tables_text"),
                fallback_parsed=parsed,
                model=state.get("model"),
            )
        except Exception:
            pass

    detected_num = parsed.get("work_number")
    work_number = state.get("work_number") or detected_num or DEFAULT_WORK_NUMBER
    theme = sanitize_theme(state.get("theme") or parsed.get("topic"))
    goal = state.get("goal") or parsed.get("goal")
    task = state.get("task") or parsed.get("task") or ""
    if not task.strip():
        return {
            "status": "failed",
            "error": "Після обробки вхідних даних поле 'task' виявилося порожнім.",
        }

    updates: dict[str, Any] = {
        "source": parsed.get("source"),
        "theme": theme,
        "goal": goal,
        "theory": parsed.get("theory"),
        "task": task,
        "tables": parsed.get("tables") or [],
        "tables_text": parsed.get("tables_text"),
        "control_questions": parsed.get("control_questions") or [],
        "extracted_images": parsed.get("images") or [],
        "work_number": work_number,
        "status": "running",
        "error": None,
    }
    if not state.get("stdin_inputs") and parsed.get("suggested_stdin"):
        updates["sample_inputs"] = parsed["suggested_stdin"]
    return updates


def generate_code_node(state: State) -> dict[str, Any]:
    """Calls LLM to generate runnable code (or fix code after a failed run)."""
    attempt = int(state.get("attempt") or 0) + 1
    lab_data = {
        "topic": state.get("theme"),
        "goal": state.get("goal"),
        "theory": state.get("theory"),
        "task": state.get("task"),
        "tables_text": state.get("tables_text"),
        "control_questions": state.get("control_questions") or [],
    }
    try:
        result = generate_code_for_lab(
            lab_data,
            code_dir=state["code_dir"],
            model=state.get("model"),
            previous_error=state.get("last_error"),
            previous_files=state.get("files_map"),
            attempt=attempt,
        )
    except Exception as exc:
        return {
            "attempt": attempt,
            "llm_fatal_error": True,
            "execution_ok": False,
            "status": "failed",
            "error": f"Помилка генерації коду через LLM (спроба {attempt}): {exc}",
        }

    return {
        "attempt": attempt,
        "llm_fatal_error": False,
        "generated_files": result["generated_files"],
        "files_map": result["files_map"],
        "main_file": result["main_file"],
        "run_command": result["run_command"],
        "sample_inputs": result.get("sample_inputs") or [],
        "code_summary": result["code_summary"],
    }


def run_code_node(state: State) -> dict[str, Any]:
    """Executes or validates the generated code, feeds auto-input stdin, and captures a screenshot."""
    effective_stdin = state.get("stdin_inputs")
    if not effective_stdin:
        effective_stdin = state.get("sample_inputs") or None

    result = run_generated_code(
        state["code_dir"],
        main_file=state.get("main_file"),
        run_command=state.get("run_command"),
        stdin_inputs=effective_stdin,
        images_dir=state.get("images_dir"),
        capture_screenshot=state.get("auto_screenshot", True),
    )

    ok = bool(result["execution_ok"])
    attempt = int(state.get("attempt") or 1)
    max_retries = int(state.get("max_retries") or DEFAULT_MAX_RETRIES)

    error_text = None
    if not ok:
        parts = []
        if result.get("stderr"):
            parts.append(result["stderr"])
        if result.get("stdout"):
            parts.append(f"stdout:\n{result['stdout']}")
        error_text = "\n".join(parts).strip() or f"Код завершився з кодом {result['returncode']}."

    summary_lines = [
        f"Режим: {result['mode']}",
        f"Команда: {result['command']}",
        f"Код повернення: {result['returncode']}",
        f"Тривалість: {result['duration_ms']} мс",
    ]
    if result.get("stdout"):
        summary_lines.append(f"Вивід:\n{result['stdout'][:1500]}")
    if result.get("images_found"):
        summary_lines.append(f"Збережено зображень: {len(result['images_found'])}")
    if error_text:
        summary_lines.append(f"Помилка:\n{error_text[:1500]}")

    updates: dict[str, Any] = {
        "execution_ok": ok,
        "execution_mode": result["mode"],
        "execution_returncode": result["returncode"],
        "execution_stdout": result["stdout"],
        "execution_stderr": result["stderr"],
        "execution_duration_ms": result["duration_ms"],
        "execution_summary": "\n".join(summary_lines),
        "screenshots": result.get("images_found") or [],
        "stdin_used": result.get("stdin_used") or [],
        "last_error": error_text,
    }
    if not ok and attempt >= max_retries:
        updates["status"] = "failed"
        updates["error"] = (
            f"Код не пройшов перевірку після {attempt} спроб(и). Остання помилка:\n{error_text}"
        )
    return updates


def finalize_report_content_node(state: State) -> dict[str, Any]:
    """Generates conclusion and answers to control questions if enabled."""
    existing_conclusion = (state.get("conclusion") or "").strip()
    control_questions = state.get("control_questions") or []
    auto_conclusion = state.get("auto_conclusion", True)

    if existing_conclusion and (not control_questions or state.get("questions_answers")):
        return {}

    if not auto_conclusion:
        fallback = existing_conclusion or (
            f"Під час виконання лабораторної роботи №{state.get('work_number')} "
            f"на тему «{state.get('theme')}» було розроблено та успішно перевірено програмну реалізацію."
        )
        return {"conclusion": fallback}

    try:
        generated = generate_report_content(
            {
                "topic": state.get("theme"),
                "goal": state.get("goal"),
                "task": state.get("task"),
                "control_questions": control_questions,
            },
            execution_summary=state.get("execution_summary") or "Виконання успішне.",
            model=state.get("model"),
        )
        return {
            "conclusion": existing_conclusion or generated["conclusion"],
            "questions_answers": generated["questions_answers"],
        }
    except Exception:
        fallback = existing_conclusion or (
            f"Під час виконання лабораторної роботи №{state.get('work_number')} "
            f"на тему «{state.get('theme')}» було розроблено та успішно протестовано програмний код."
        )
        return {
            "conclusion": fallback,
            "questions_answers": control_questions,
        }


def create_report_node(state: State) -> dict[str, Any]:
    """Formats the final .docx lab report using the existing template logic."""
    images_dir = state.get("custom_images_dir") or state.get("images_dir")
    questions_payload = state.get("questions_answers") or state.get("control_questions") or None

    report = Report(
        theme=state.get("theme") or "Лабораторна робота",
        goal=state.get("goal"),
        task=state.get("task") or "",
        work_number=int(state.get("work_number") or DEFAULT_WORK_NUMBER),
        variant=int(state.get("variant") or DEFAULT_VARIANT),
        teacher=state.get("teacher") or DEFAULT_TEACHER,
        reglaments=state.get("reglaments") or DEFAULT_REGLAMENTS,
        discipline=state.get("discipline") or DEFAULT_DISCIPLINE,
        code_dir=state["code_dir"],
        images_dir=images_dir,
        conclusion=state.get("conclusion"),
        questions=questions_payload,
        tables=state.get("tables") or None,
        template_path=state.get("template_path") or str(DEFAULT_TEMPLATE_PATH),
        output_path=state.get("output_path"),
    )
    report_result = create_response(report)
    if report_result.get("status") != "ok":
        return {
            "report_result": report_result,
            "status": "failed",
            "error": report_result.get("error", "Не вдалося сформувати звіт."),
        }

    return {
        "report_result": report_result,
        "status": "completed",
        "error": None,
    }


def _route_after_parse(state: State) -> str:
    return "end" if state.get("status") == "failed" else "generate_code"


def _route_after_generate(state: State) -> str:
    return "end" if state.get("llm_fatal_error") or state.get("status") == "failed" else "run_code"


def _route_after_run(state: State) -> str:
    if state.get("execution_ok"):
        return "finalize_report_content"
    attempt = int(state.get("attempt") or 0)
    max_retries = int(state.get("max_retries") or DEFAULT_MAX_RETRIES)
    if attempt < max_retries:
        return "generate_code"
    return "end"


def build_graph():
    """Builds and compiles the full LabCheat LangGraph workflow."""
    builder = StateGraph(State)

    builder.add_node("parse_input", parse_input_node)
    builder.add_node("generate_code", generate_code_node)
    builder.add_node("run_code", run_code_node)
    builder.add_node("finalize_report_content", finalize_report_content_node)
    builder.add_node("create_report", create_report_node)

    builder.add_edge(START, "parse_input")
    builder.add_conditional_edges(
        "parse_input",
        _route_after_parse,
        {"generate_code": "generate_code", "end": END},
    )
    builder.add_conditional_edges(
        "generate_code",
        _route_after_generate,
        {"run_code": "run_code", "end": END},
    )
    builder.add_conditional_edges(
        "run_code",
        _route_after_run,
        {
            "finalize_report_content": "finalize_report_content",
            "generate_code": "generate_code",
            "end": END,
        },
    )
    builder.add_edge("finalize_report_content", "create_report")
    builder.add_edge("create_report", END)

    return builder.compile()


graph = build_graph()


def _save_run_manifest(run_dir: Path, final_state: dict[str, Any]) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": final_state.get("run_id"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "status": final_state.get("status"),
        "error": final_state.get("error"),
        "source": final_state.get("source"),
        "theme": final_state.get("theme"),
        "work_number": final_state.get("work_number"),
        "variant": final_state.get("variant"),
        "discipline": final_state.get("discipline"),
        "model": final_state.get("model"),
        "attempt": final_state.get("attempt"),
        "max_retries": final_state.get("max_retries"),
        "generated_files": final_state.get("generated_files", []),
        "main_file": final_state.get("main_file"),
        "code_dir": final_state.get("code_dir"),
        "images_dir": final_state.get("images_dir"),
        "source_file_path": final_state.get("file_path"),
        "source_file_name": Path(final_state["file_path"]).name if final_state.get("file_path") else None,
        "execution_ok": final_state.get("execution_ok"),
        "execution_mode": final_state.get("execution_mode"),
        "execution_summary": final_state.get("execution_summary"),
        "stdin_used": final_state.get("stdin_used", []),
        "screenshots": final_state.get("screenshots", []),
        "output_path": (final_state.get("report_result") or {}).get("output_path"),
        "report_result": final_state.get("report_result"),
    }
    manifest_path = run_dir / "run.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest_path


def run_pipeline(
    *,
    prompt: str | None = None,
    file_path: str | None = None,
    theme: str | None = None,
    goal: str | None = None,
    work_number: int | None = None,
    variant: int = DEFAULT_VARIANT,
    teacher: str = DEFAULT_TEACHER,
    reglaments: str | None = DEFAULT_REGLAMENTS,
    discipline: str = DEFAULT_DISCIPLINE,
    model: str | None = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    auto_conclusion: bool = True,
    auto_screenshot: bool = True,
    use_llm_parser: bool = True,
    stdin_inputs: list[str] | str | None = None,
    conclusion: str | None = None,
    template_path: str | None = None,
    output_path: str | None = None,
    images_dir: str | None = None,
    runs_dir: str | Path | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Runs the full LabCheat LangGraph pipeline with Langfuse tracing and saves run metadata."""
    resolved_run_id = run_id or _build_run_id()
    base_runs = Path(runs_dir) if runs_dir else DEFAULT_RUNS_DIR
    run_dir = (base_runs / resolved_run_id).resolve()
    code_dir = run_dir / "code"
    run_images_dir = run_dir / "images"
    input_images_dir = run_dir / "input_images"
    resolved_output = str(Path(output_path).resolve()) if output_path else str(run_dir / "result.docx")
    resolved_model = model or DEFAULT_MODEL

    initial_state: State = {
        "prompt": prompt,
        "file_path": file_path,
        "theme": theme,
        "goal": goal,
        "work_number": work_number,
        "variant": variant,
        "teacher": teacher,
        "reglaments": reglaments,
        "discipline": discipline,
        "model": resolved_model,
        "run_id": resolved_run_id,
        "run_dir": str(run_dir),
        "code_dir": str(code_dir),
        "images_dir": str(run_images_dir),
        "input_images_dir": str(input_images_dir),
        "custom_images_dir": str(Path(images_dir).resolve()) if images_dir else None,
        "template_path": template_path or str(DEFAULT_TEMPLATE_PATH),
        "output_path": resolved_output,
        "max_retries": max(1, int(max_retries)),
        "auto_conclusion": auto_conclusion,
        "auto_screenshot": auto_screenshot,
        "use_llm_parser": use_llm_parser,
        "stdin_inputs": stdin_inputs,
        "conclusion": conclusion,
        "attempt": 0,
        "generated_files": [],
        "files_map": {},
        "sample_inputs": [],
        "screenshots": [],
        "stdin_used": [],
        "execution_ok": False,
        "status": "running",
        "error": None,
    }

    try:
        with trace_context(
            name="labcheat_pipeline",
            session_id=resolved_run_id,
            tags=["labcheat", "langgraph"],
            metadata={
                "run_id": resolved_run_id,
                "model": resolved_model,
                "has_file": bool(file_path),
                "has_prompt": bool(prompt),
                "max_retries": max_retries,
            },
        ):
            callbacks = []
            lf_handler = create_langgraph_callback()
            if lf_handler is not None:
                callbacks.append(lf_handler)

            invoke_config: dict[str, Any] = {
                "run_name": "labcheat_pipeline",
                "metadata": {"run_id": resolved_run_id, "model": resolved_model},
            }
            if callbacks:
                invoke_config["callbacks"] = callbacks

            final_state = graph.invoke(initial_state, config=invoke_config)
    finally:
        flush_langfuse()

    manifest_path = _save_run_manifest(run_dir, final_state)
    final_state["manifest_path"] = str(manifest_path)
    return {
        "run_id": resolved_run_id,
        "status": final_state.get("status"),
        "error": final_state.get("error"),
        "source": final_state.get("source"),
        "theme": final_state.get("theme"),
        "work_number": final_state.get("work_number"),
        "attempt": final_state.get("attempt"),
        "generated_files": final_state.get("generated_files", []),
        "main_file": final_state.get("main_file"),
        "code_dir": final_state.get("code_dir"),
        "images_dir": final_state.get("images_dir"),
        "source_file_path": final_state.get("file_path"),
        "source_file_name": Path(final_state["file_path"]).name if final_state.get("file_path") else None,
        "execution_ok": final_state.get("execution_ok"),
        "execution_mode": final_state.get("execution_mode"),
        "execution_summary": final_state.get("execution_summary"),
        "stdin_used": final_state.get("stdin_used", []),
        "screenshots": final_state.get("screenshots", []),
        "output_path": (final_state.get("report_result") or {}).get("output_path"),
        "report_result": final_state.get("report_result"),
        "manifest_path": str(manifest_path),
    }


def get_run_manifest(run_id: str, runs_dir: str | Path | None = None) -> dict[str, Any]:
    base_runs = Path(runs_dir) if runs_dir else DEFAULT_RUNS_DIR
    manifest_path = (base_runs / run_id / "run.json").resolve()
    try:
        manifest_path.relative_to(base_runs.resolve())
    except ValueError:
        return {"error": f"Некоректний run_id: {run_id!r}"}
    if not manifest_path.exists():
        return {"error": f"Запуск '{run_id}' не знайдено."}
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def list_runs(runs_dir: str | Path | None = None, limit: int = 20) -> list[dict[str, Any]]:
    base_runs = Path(runs_dir) if runs_dir else DEFAULT_RUNS_DIR
    if not base_runs.exists():
        return []
    manifests = sorted(
        base_runs.glob("*/run.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    items: list[dict[str, Any]] = []
    for path in manifests[: max(1, limit)]:
        try:
            items.append(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return items
