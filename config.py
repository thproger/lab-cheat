from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _get_list_env(name: str) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def _resolve_path_env(name: str, default: Path) -> Path:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default.resolve()
    p = Path(raw)
    return p.resolve() if p.is_absolute() else (BASE_DIR / p).resolve()


DEFAULT_TEMPLATE_PATH = _resolve_path_env("LABCHEAT_TEMPLATE_PATH", BASE_DIR / "res.docx")
DEFAULT_RUNS_DIR = _resolve_path_env("LABCHEAT_RUNS_DIR", BASE_DIR / "runs")
DEFAULT_MODEL = os.getenv("LLM_MODEL", "openai/gpt-6-luna")
DEFAULT_FALLBACK_MODELS = _get_list_env("LLM_FALLBACK_MODELS")
DEFAULT_LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "60"))
DEFAULT_CODE_TIMEOUT = int(os.getenv("CODE_EXECUTION_TIMEOUT", "30"))
DEFAULT_MAX_RETRIES = int(os.getenv("PIPELINE_MAX_RETRIES", "2"))

DEFAULT_TEACHER = os.getenv("LABCHEAT_TEACHER", "Світлана БОРОВЛЬОВА")
DEFAULT_REGLAMENTS = os.getenv("LABCHEAT_REGLAMENTS", "старша викладачка")
DEFAULT_DISCIPLINE = os.getenv("LABCHEAT_DISCIPLINE", "Програмування")
DEFAULT_VARIANT = int(os.getenv("LABCHEAT_VARIANT", "1"))
DEFAULT_WORK_NUMBER = int(os.getenv("LABCHEAT_WORK_NUMBER", "1"))
