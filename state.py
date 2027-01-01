from __future__ import annotations

from typing import Any, Literal, TypedDict


class State(TypedDict, total=False):
    # Input
    prompt: str | None
    file_path: str | None
    source: str | None

    # Parsed / report metadata
    theme: str | None
    goal: str | None
    theory: str | None
    task: str | None
    tables: list[dict[str, Any]]
    tables_text: str | None
    control_questions: list[str]
    extracted_images: list[str]
    work_number: int | None
    variant: int
    teacher: str
    reglaments: str | None
    discipline: str

    # Runtime configuration
    model: str | None
    run_id: str
    run_dir: str
    code_dir: str
    images_dir: str
    input_images_dir: str
    template_path: str | None
    output_path: str
    max_retries: int
    auto_conclusion: bool
    auto_screenshot: bool
    use_llm_parser: bool
    stdin_inputs: list[str] | str | None
    custom_images_dir: str | None

    # Code generation & execution
    attempt: int
    generated_files: list[str]
    files_map: dict[str, str]
    main_file: str | None
    run_command: str | None
    sample_inputs: list[str]
    code_summary: str
    llm_fatal_error: bool

    execution_ok: bool
    execution_mode: str
    execution_returncode: int
    execution_stdout: str
    execution_stderr: str
    execution_duration_ms: int
    execution_summary: str
    screenshots: list[str]
    stdin_used: list[str]
    last_error: str | None

    # Report output
    conclusion: str | None
    questions_answers: list[str]
    report_result: dict[str, Any]

    # Pipeline status
    status: Literal["running", "completed", "failed"]
    error: str | None
