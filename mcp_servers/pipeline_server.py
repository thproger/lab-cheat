from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

# Ensure project root is importable regardless of current working directory.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastmcp import FastMCP

from config import (
    DEFAULT_DISCIPLINE,
    DEFAULT_MAX_RETRIES,
    DEFAULT_REGLAMENTS,
    DEFAULT_TEACHER,
    DEFAULT_VARIANT,
)
from graph import get_run_manifest, list_runs, run_pipeline
from services.read_question import parse_lab_input

mcp = FastMCP(
    name="labcheat-pipeline",
    instructions=(
        "MCP-сервер повного циклу LabCheat: приймає промпт та/або шлях до .docx, "
        "парсить умову, генерує код через LLM, запускає та перевіряє його "
        "(з автовиправленням при помилках) і у разі успіху оформлює готовий .docx звіт. "
        "Підтримує трейсинг у Langfuse."
    ),
)


@mcp.tool()
def run_lab_pipeline(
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
    images_dir: str | None = None,
    template_path: str | None = None,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Запускає повний LangGraph пайплайн: вхід -> генерація коду -> запуск -> звіт .docx."""
    return run_pipeline(
        prompt=prompt,
        file_path=file_path,
        theme=theme,
        goal=goal,
        work_number=work_number,
        variant=variant,
        teacher=teacher,
        reglaments=reglaments,
        discipline=discipline,
        model=model,
        max_retries=max_retries,
        auto_conclusion=auto_conclusion,
        auto_screenshot=auto_screenshot,
        use_llm_parser=use_llm_parser,
        stdin_inputs=stdin_inputs,
        conclusion=conclusion,
        images_dir=images_dir,
        template_path=template_path,
        output_path=output_path,
    )


@mcp.tool()
def parse_lab_input_tool(
    prompt: str | None = None,
    file_path: str | None = None,
    images_dir: str | None = None,
    use_llm_parser: bool = False,
) -> dict[str, Any]:
    """Попередньо парсить умову лабораторної з .docx файлу, промпту або обох (опціонально через LLM)."""
    parsed = parse_lab_input(file_path=file_path, prompt=prompt, images_dir=images_dir)
    if "error" in parsed or not use_llm_parser:
        return parsed
    from services.llm import structure_lab_input_with_llm

    return structure_lab_input_with_llm(
        parsed.get("raw_text") or "",
        tables_text=parsed.get("tables_text"),
        fallback_parsed=parsed,
    )


@mcp.tool()
def get_pipeline_status(run_id: str) -> dict[str, Any]:
    """Повертає збережений статус і шляхи до артефактів запуску за run_id."""
    return get_run_manifest(run_id)


@mcp.tool()
def list_pipeline_runs(limit: int = 10) -> dict[str, Any]:
    """Повертає список останніх запусків пайплайна."""
    return {"runs": list_runs(limit=limit)}


def main() -> None:
    parser = argparse.ArgumentParser(description="LabCheat full-cycle LangGraph MCP server")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.transport == "http":
        mcp.run(transport="http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
