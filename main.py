from __future__ import annotations

import argparse
import json

from config import (
    DEFAULT_DISCIPLINE,
    DEFAULT_MAX_RETRIES,
    DEFAULT_MODEL,
    DEFAULT_REGLAMENTS,
    DEFAULT_TEACHER,
    DEFAULT_VARIANT,
)
from graph import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="LabCheat — повний пайплайн виконання лабораторної роботи та оформлення звіту (.docx)"
    )
    parser.add_argument("--prompt", type=str, default=None, help="Текст завдання або додаткові вимоги")
    parser.add_argument("--file", dest="file_path", type=str, default=None, help="Шлях до .docx з умовою лабораторної")
    parser.add_argument("--theme", type=str, default=None, help="Явна тема роботи")
    parser.add_argument("--goal", type=str, default=None, help="Явна мета роботи")
    parser.add_argument("--work-number", type=int, default=None, help="Номер лабораторної роботи")
    parser.add_argument("--variant", type=int, default=DEFAULT_VARIANT, help="Варіант здобувача")
    parser.add_argument("--teacher", type=str, default=DEFAULT_TEACHER, help="Викладач")
    parser.add_argument("--reglaments", type=str, default=DEFAULT_REGLAMENTS, help="Регалії викладача")
    parser.add_argument("--discipline", type=str, default=DEFAULT_DISCIPLINE, help="Дисципліна")
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL, help="Модель LiteLLM (напр. openai/gpt-4o-mini або gemini/gemini-2.5-flash)")
    parser.add_argument("--max-retries", type=int, default=DEFAULT_MAX_RETRIES, help="Макс. кількість спроб генерації та запуску коду")
    parser.add_argument("--images-dir", type=str, default=None, help="Папка зі скріншотами результату виконання")
    parser.add_argument(
        "--stdin",
        action="append",
        dest="stdin_inputs",
        default=None,
        help="Рядок для автовведення в консоль (можна вказувати кілька разів)",
    )
    parser.add_argument("--no-screenshot", action="store_true", help="Не створювати автоматичний знімок екрана/консолі")
    parser.add_argument("--no-llm-parser", action="store_true", help="Не використовувати LLM для структурування умови (лише regex)")
    parser.add_argument("--template", dest="template_path", type=str, default=None, help="Шлях до .docx шаблону")
    parser.add_argument("--output", dest="output_path", type=str, default=None, help="Куди зберегти готовий .docx")
    parser.add_argument("--no-auto-conclusion", action="store_true", help="Не генерувати висновок через LLM")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if not args.prompt and not args.file_path:
        args.file_path = "lab.docx"

    result = run_pipeline(
        prompt=args.prompt,
        file_path=args.file_path,
        theme=args.theme,
        goal=args.goal,
        work_number=args.work_number,
        variant=args.variant,
        teacher=args.teacher,
        reglaments=args.reglaments,
        discipline=args.discipline,
        model=args.model,
        max_retries=args.max_retries,
        auto_conclusion=not args.no_auto_conclusion,
        auto_screenshot=not args.no_screenshot,
        use_llm_parser=not args.no_llm_parser,
        stdin_inputs=args.stdin_inputs,
        template_path=args.template_path,
        output_path=args.output_path,
        images_dir=args.images_dir,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
