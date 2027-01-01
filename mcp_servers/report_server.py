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
    DEFAULT_REGLAMENTS,
    DEFAULT_TEACHER,
    DEFAULT_TEMPLATE_PATH,
    DEFAULT_VARIANT,
    DEFAULT_WORK_NUMBER,
)
from services.response import Report, create_response

mcp = FastMCP(
    name="labcheat-report",
    instructions=(
        "MCP-сервер для оформлення звітів з лабораторних робіт у форматі .docx "
        "за шаблоном університету (ДСТУ). Не викликає LLM — використовуйте цей "
        "сервер, коли код і результати вже готові."
    ),
)


@mcp.tool()
def create_lab_report(
    theme: str,
    task: str,
    work_number: int = DEFAULT_WORK_NUMBER,
    variant: int = DEFAULT_VARIANT,
    teacher: str = DEFAULT_TEACHER,
    discipline: str = DEFAULT_DISCIPLINE,
    goal: str | None = None,
    reglaments: str | None = DEFAULT_REGLAMENTS,
    code_dir: str | None = None,
    images_dir: str | None = None,
    conclusion: str | None = None,
    questions: list[str] | str | None = None,
    template_path: str | None = None,
    output_path: str | None = None,
) -> dict[str, Any]:
    """Створює оформлений .docx звіт з лабораторної роботи за шаблоном res.docx."""
    report = Report(
        theme=theme,
        goal=goal,
        task=task,
        work_number=work_number,
        variant=variant,
        teacher=teacher,
        reglaments=reglaments,
        discipline=discipline,
        code_dir=code_dir,
        images_dir=images_dir,
        conclusion=conclusion,
        questions=questions,
        template_path=template_path or str(DEFAULT_TEMPLATE_PATH),
        output_path=output_path,
    )
    return create_response(report)


@mcp.tool()
def list_report_templates() -> dict[str, Any]:
    """Повертає список доступних .docx файлів-шаблонів у корені проєкту."""
    templates = [
        str(p.resolve())
        for p in sorted(PROJECT_ROOT.glob("*.docx"))
        if p.is_file() and not p.name.startswith("~$")
    ]
    return {
        "default_template": str(DEFAULT_TEMPLATE_PATH),
        "templates": templates,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="LabCheat standalone report MCP server")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    if args.transport == "http":
        mcp.run(transport="http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
