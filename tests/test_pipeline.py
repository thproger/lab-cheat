from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document
from fastmcp import Client
from starlette.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import graph as pipeline_graph
from mcp_servers.pipeline_server import mcp as pipeline_mcp
from mcp_servers.report_server import mcp as report_mcp
from web.app import app as web_app
from services.llm import (
    CodeGenerationResponse,
    GeneratedFile,
    ReportContentResponse,
    StructuredLabInput,
    write_generated_files,
)
from services.read_question import parse_lab_input, sanitize_theme
from services.response import Report, create_response
from services.runner import run_generated_code


class TestInputParsing(unittest.TestCase):
    def test_parse_lab_docx_with_tables_and_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = parse_lab_input(
                file_path=str(PROJECT_ROOT / "lab.docx"),
                images_dir=str(Path(tmp) / "imgs"),
            )
            self.assertNotIn("error", res)
            self.assertEqual(res["source"], "file")
            self.assertEqual(res["work_number"], 9)
            self.assertEqual(
                res["goal"],
                "Закріпити навички маніпулювання стилями CSS через JavaScript.",
            )
            # Clean task text must NOT contain raw table pipes or figure/table captions.
            self.assertNotIn("|", res["task"])
            self.assertNotIn("Рисунок 1 –", res["task"])
            self.assertNotIn("Таблиця 1 –", res["task"])
            # Structured tables and LLM tables_text must preserve the table content.
            self.assertEqual(len(res["tables"]), 1)
            self.assertEqual(res["tables"][0]["title"], "Таблиця 1 – Номінали карт")
            self.assertEqual(res["tables"][0]["rows"][1][0], "1")
            self.assertIn("Валет", res["tables_text"])
            self.assertTrue(res["images"])

    def test_parse_prompt_only_structured(self) -> None:
        prompt = (
            "Лабораторна робота № 4\n"
            "Тема: Сортування масивів\n"
            "Мета: Дослідити швидкість алгоритмів\n"
            "Завдання:\n"
            "- Реалізувати quicksort\n"
            "- Порівняти з mergesort\n"
            "Контрольні питання:\n"
            "1. Яка складність quicksort?"
        )
        res = parse_lab_input(prompt=prompt)
        self.assertEqual(res["source"], "prompt")
        self.assertEqual(res["work_number"], 4)
        self.assertEqual(res["topic"], "Сортування масивів")
        self.assertIn("quicksort", res["task"])
        self.assertEqual(len(res["control_questions"]), 1)

    def test_parse_prompt_raw(self) -> None:
        res = parse_lab_input(prompt="Напиши скрипт для обчислення чисел Фібоначчі")
        self.assertEqual(res["source"], "prompt")
        self.assertIn("Фібоначчі", res["task"])

    def test_parse_file_and_prompt_combined(self) -> None:
        res = parse_lab_input(
            file_path=str(PROJECT_ROOT / "lab.docx"),
            prompt="Додай адаптивність для мобільних екранів.",
        )
        self.assertEqual(res["source"], "file+prompt")
        self.assertIn("Додай адаптивність для мобільних екранів.", res["task"])

    def test_parse_missing_input(self) -> None:
        res = parse_lab_input()
        self.assertIn("error", res)

    def test_sanitize_theme_strips_lab_number_and_noise(self) -> None:
        self.assertEqual(
            sanitize_theme("Лабораторна робота № 9\nJavaScript. Маніпулювання стилями CSS."),
            "JavaScript. Маніпулювання стилями CSS",
        )
        self.assertEqual(
            sanitize_theme("input-10258520460573203944.docx20.08.2025\n«Типи даних у мові C#»."),
            "Типи даних у мові C#",
        )

    def test_parse_csharp_style_document(self) -> None:
        sample = (
            "input-10258520460573203944.docx20.08.2025\n"
            "Тема: Типи даних у мові C#, введення та виведення інформації.\n"
            "Мета:\n"
            "1. Ознайомитися з базовими типами даних C# та .NET.\n"
            "КОРОТКІ ТЕОРЕТИЧНІ ВІДОМОСТІ\n"
            "1. Огляд бібліотечних класів\n"
            "ПОРЯДОК ВИКОНАННЯ РОБОТИ\n"
            "1. Оголосіть чотири змінні різних типів.\n"
            "2. Реалізуйте консольне меню через switch.\n"
            "ПРИКЛАД ВИКОНАННЯ ЗАВДАНЬ:\n"
            "//завдання 1\nint i=4;\n"
            "КОНТРОЛЬНІ ПИТАННЯ ДО ЗАХИСТУ\n"
            "1. Як працювати із довідковою системою Visual Studio?\n"
            "2. Поясніть неявну типізацію (var).\n"
            "3"
        )
        res = parse_lab_input(prompt=sample)
        self.assertEqual(res["topic"], "Типи даних у мові C#, введення та виведення інформації")
        self.assertIn("Ознайомитися з базовими типами", res["goal"])
        self.assertIn("switch", res["task"])
        self.assertNotIn("int i=4", res["task"])
        self.assertEqual(len(res["control_questions"]), 2)
        self.assertFalse(res["control_questions"][0].startswith("1."))


class TestSecurityAndRunner(unittest.TestCase):
    def test_path_traversal_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                write_generated_files(
                    [GeneratedFile(name="../evil.py", content="print(1)", is_main=True)],
                    tmp,
                )

    def test_python_runner_success_and_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code_dir = Path(tmp) / "code"
            write_generated_files(
                [GeneratedFile(name="main.py", content="print('Привіт, LabCheat!')", is_main=True)],
                code_dir,
            )
            ok = run_generated_code(code_dir, main_file="main.py")
            self.assertTrue(ok["execution_ok"])
            self.assertIn("Привіт", ok["stdout"])

            write_generated_files(
                [GeneratedFile(name="bad.py", content="raise ValueError('boom')", is_main=True)],
                code_dir,
            )
            bad = run_generated_code(code_dir, main_file="bad.py")
            self.assertFalse(bad["execution_ok"])
            self.assertIn("boom", bad["stderr"])

    def test_static_web_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            web_dir = Path(tmp) / "web"
            write_generated_files(
                [
                    GeneratedFile(
                        name="index.html",
                        content="<!DOCTYPE html><html lang='uk'><head><meta charset='utf-8'><link rel='stylesheet' href='style.css'><script src='script.js' defer></script></head><body><h1>Гра 21</h1></body></html>",
                        is_main=True,
                    ),
                    GeneratedFile(name="style.css", content="body { font-family: Arial; }"),
                    GeneratedFile(name="script.js", content="console.log('ok');"),
                ],
                web_dir,
            )
            res = run_generated_code(web_dir, main_file="index.html", capture_screenshot=False)
            self.assertEqual(res["mode"], "static_web")
            self.assertTrue(res["execution_ok"], msg=res["stderr"])

    def test_interactive_stdin_and_console_screenshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code_dir = Path(tmp) / "code"
            images_dir = Path(tmp) / "images"
            script = (
                "name = input('Ім’я: ')\n"
                "a = int(input('Число: '))\n"
                "print(f'Привіт, {name}! Квадрат = {a * a}')\n"
            )
            write_generated_files(
                [GeneratedFile(name="interactive.py", content=script, is_main=True)],
                code_dir,
            )
            res = run_generated_code(
                code_dir,
                main_file="interactive.py",
                stdin_inputs=["Сергій", "7"],
                images_dir=images_dir,
                capture_screenshot=True,
            )
            self.assertTrue(res["execution_ok"], msg=res["stderr"])
            self.assertIn("Привіт, Сергій! Квадрат = 49", res["stdout"])
            self.assertEqual(res["stdin_used"], ["Сергій", "7"])
            self.assertEqual(len(res["images_found"]), 1)
            shot = Path(res["images_found"][0])
            self.assertTrue(shot.exists())
            self.assertGreater(shot.stat().st_size, 5000)

    def test_csharp_csc_compile_and_run_with_stdin(self) -> None:
        from services.runner import _find_csc_binary

        if not _find_csc_binary():
            self.skipTest("csc.exe not available")
        with tempfile.TemporaryDirectory() as tmp:
            code_dir = Path(tmp) / "code"
            imgs_dir = Path(tmp) / "images"
            cs_code = (
                "using System;\n"
                "class Program {\n"
                "  static void Main() {\n"
                "    string name = Console.ReadLine();\n"
                "    int age = 0;\n"
                "    if (int.TryParse(Console.ReadLine(), out age)) {\n"
                "      Console.WriteLine(\"Hello, \" + name + \"! 2x age = \" + (age * 2));\n"
                "    }\n"
                "  }\n"
                "}\n"
            )
            write_generated_files([GeneratedFile(name="Program.cs", content=cs_code, is_main=True)], code_dir)
            res = run_generated_code(
                code_dir,
                main_file="Program.cs",
                stdin_inputs=["Serhii", "20"],
                images_dir=imgs_dir,
                capture_screenshot=True,
            )
            self.assertTrue(res["execution_ok"], msg=res["stderr"])
            self.assertIn("Hello, Serhii! 2x age = 40", res["stdout"])
            self.assertTrue(res["images_found"])

    def test_title_page_trims_spacers_for_long_theme(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "long_theme.docx"
            long_theme = "Лабораторна робота № 9\nТипи даних у мові C#, введення та виведення інформації та робота з класом Environment"
            res = create_response(
                Report(
                    theme=long_theme,
                    task="Реалізувати консольний застосунок",
                    work_number=1,
                    variant=15,
                    teacher="Світлана БОРОВЛЬОВА",
                    discipline="Основи програмування на платформі .NET",
                    output_path=str(out_path),
                )
            )
            self.assertEqual(res["status"], "ok")
            doc = Document(str(out_path))
            joined = "\n".join(p.text for p in doc.paragraphs)
            self.assertNotIn("Лабораторна робота № 9", joined)
            lr_idx = next(i for i, p in enumerate(doc.paragraphs) if p.text.startswith("ЛАБОРАТОРНА РОБОТА 1"))
            title_empty_count = sum(1 for p in doc.paragraphs[:lr_idx] if not p.text.strip())
            self.assertLessEqual(title_empty_count, 7)


class TestReportFormatting(unittest.TestCase):
    def test_create_response_formats_docx_properly(self) -> None:
        from services.screenshot import render_console_screenshot

        with tempfile.TemporaryDirectory() as tmp:
            code_dir = Path(tmp) / "code"
            imgs_dir = Path(tmp) / "images"
            write_generated_files(
                [GeneratedFile(name="index.html", content="<!DOCTYPE html><html><body>Hi</body></html>", is_main=True)],
                code_dir,
            )
            render_console_screenshot(
                output_path=imgs_dir / "image_1.png",
                command="python main.py",
                stdout="ok",
                returncode=0,
            )
            out_path = Path(tmp) / "out.docx"
            result = create_response(
                Report(
                    theme="JavaScript. Маніпулювання стилями CSS",
                    goal="Закріпити навички роботи з DOM",
                    task="Розробити гру «21»\nТаблиця 1 – Номінали карт\n№ | Карта | Номінал\nПеревірити валідацію",
                    tables=[
                        {
                            "title": "Таблиця 1 – Номінали карт",
                            "rows": [["№", "Карта", "Номінал"], ["1", "Валет", "2"]],
                        }
                    ],
                    work_number=9,
                    variant=15,
                    teacher="Світлана БОРОВЛЬОВА",
                    reglaments=None,
                    discipline="Фронтенд-розробка",
                    code_dir=str(code_dir),
                    images_dir=str(imgs_dir),
                    conclusion="Усі вимоги лабораторної роботи виконано.",
                    questions=["Що таке DOM? — Програмний інтерфейс для HTML-документів."],
                    output_path=str(out_path),
                )
            )
            self.assertEqual(result["status"], "ok")
            self.assertTrue(out_path.exists())
            self.assertIn("index.html", result["files_included"])
            self.assertIn("image_1.png", result["images_included"])

            doc = Document(str(out_path))
            texts = [p.text for p in doc.paragraphs if p.text.strip()]
            joined = "\n".join(texts)
            self.assertIn("ЛАБОРАТОРНА РОБОТА 9", joined)
            lr_p = next(p for p in doc.paragraphs if p.text.startswith("ЛАБОРАТОРНА РОБОТА 9"))
            self.assertTrue(lr_p.paragraph_format.page_break_before)
            self.assertIn("Рисунок 1", joined)
            self.assertIn("Висновок:", joined)
            self.assertIn("Контрольні питання:", joined)
            self.assertNotIn("VARIANT", joined)
            self.assertNotIn("THEME", joined)
            self.assertNotIn("|", joined)
            self.assertNotIn("таблиця 1 – номінали карт;", joined.lower())
            self.assertIn("таблиця 1 – номінали карт", joined.lower())
            # Title page table + real task table.
            self.assertEqual(len(doc.tables), 2)

            # Verify 'Рисунок 1' is placed immediately before 'Висновок:'.
            idx_fig = next(i for i, p in enumerate(texts) if p == "Рисунок 1")
            idx_conc = next(i for i, p in enumerate(texts) if p.startswith("Висновок:"))
            self.assertEqual(idx_conc, idx_fig + 1)

            # Verify 'Мета:' run is bold (regression test for the original bug).
            meta_p = next(p for p in doc.paragraphs if p.text.startswith("Мета:"))
            self.assertTrue(meta_p.runs[0].bold)


class TestLangGraphPipeline(unittest.TestCase):
    def test_retry_then_success_and_report_creation(self) -> None:
        calls = {"n": 0}

        def fake_call_structured_llm(*, name, system_prompt, user_prompt, schema, model=None, metadata=None):
            if name == "structure_input":
                return StructuredLabInput(
                    work_number=3,
                    theme="Лабораторна робота № 3\nСума списку.",
                    goal=["Навчитися обчислювати суму елементів"],
                    task=["Порахувати суму чисел 1, 2, 3"],
                    control_questions=["Що робить sum?"],
                    language="python",
                    sample_inputs=[],
                )
            if name == "generate_code":
                calls["n"] += 1
                if calls["n"] == 1:
                    return CodeGenerationResponse(
                        files=[GeneratedFile(name="main.py", content="1 / 0", is_main=True)],
                        summary="Buggy first attempt",
                    )
                self.assertIn("ZeroDivisionError", user_prompt)
                return CodeGenerationResponse(
                    files=[
                        GeneratedFile(
                            name="main.py",
                            content="print('sum=', sum([1, 2, 3]))",
                            is_main=True,
                        )
                    ],
                    summary="Fixed second attempt",
                )
            return ReportContentResponse(
                conclusion="Програму успішно реалізовано та перевірено.",
                questions_answers=["Що робить sum? — Обчислює суму елементів."],
            )

        with tempfile.TemporaryDirectory() as tmp:
            with patch("services.llm._call_structured_llm", side_effect=fake_call_structured_llm):
                res = pipeline_graph.run_pipeline(
                    prompt=(
                        "Лабораторна робота № 3\n"
                        "Тема: Сума списку\n"
                        "Завдання: Порахувати суму чисел 1, 2, 3\n"
                        "Контрольні питання:\n"
                        "Що робить sum?"
                    ),
                    max_retries=2,
                    runs_dir=tmp,
                )
            self.assertEqual(res["status"], "completed")
            self.assertEqual(res["theme"], "Сума списку")
            self.assertTrue(res["execution_ok"])
            self.assertEqual(res["attempt"], 2)
            self.assertTrue(res["screenshots"])
            self.assertTrue(Path(res["output_path"]).exists())
            self.assertTrue(Path(res["manifest_path"]).exists())

            doc = Document(res["output_path"])
            texts = [p.text for p in doc.paragraphs if p.text.strip()]
            idx_fig = next(i for i, t in enumerate(texts) if t == "Рисунок 1")
            idx_conc = next(i for i, t in enumerate(texts) if t.startswith("Висновок:"))
            self.assertEqual(idx_conc, idx_fig + 1)

            manifest = pipeline_graph.get_run_manifest(res["run_id"], runs_dir=tmp)
            self.assertEqual(manifest["status"], "completed")

    def test_stops_without_report_when_retries_exhausted(self) -> None:
        def fake_always_bad(*, name, system_prompt, user_prompt, schema, model=None, metadata=None):
            if name == "structure_input":
                return StructuredLabInput(
                    theme="Падаючий скрипт",
                    task=["Згенерувати скрипт"],
                )
            if name == "generate_code":
                return CodeGenerationResponse(
                    files=[GeneratedFile(name="main.py", content="raise RuntimeError('nope')", is_main=True)],
                    summary="Always failing",
                )
            return ReportContentResponse(conclusion="ok")

        with tempfile.TemporaryDirectory() as tmp:
            with patch("services.llm._call_structured_llm", side_effect=fake_always_bad):
                res = pipeline_graph.run_pipeline(
                    prompt="Напиши скрипт, який завжди падає",
                    max_retries=2,
                    runs_dir=tmp,
                )
            self.assertEqual(res["status"], "failed")
            self.assertFalse(res["execution_ok"])
            self.assertEqual(res["attempt"], 2)
            self.assertIsNone(res["output_path"])

    def test_missing_input_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = pipeline_graph.run_pipeline(runs_dir=tmp)
            self.assertEqual(res["status"], "failed")
            self.assertIn("Потрібно передати", res["error"])


class TestMCPServers(unittest.TestCase):
    def test_report_server_creates_docx(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = str(Path(tmp) / "mcp_report.docx")
                async with Client(report_mcp) as client:
                    tools = {t.name for t in await client.list_tools()}
                    self.assertIn("create_lab_report", tools)
                    self.assertIn("list_report_templates", tools)

                    result = await client.call_tool(
                        "create_lab_report",
                        {
                            "theme": "Тест MCP звіту",
                            "task": "Перевірити генерацію через MCP",
                            "work_number": 2,
                            "variant": 7,
                            "code_dir": str(PROJECT_ROOT / "files"),
                            "images_dir": str(PROJECT_ROOT / "images"),
                            "output_path": out_path,
                        },
                    )
                    payload = json.loads(result.content[0].text)
                    self.assertEqual(payload["status"], "ok")
                    self.assertTrue(Path(out_path).exists())

        asyncio.run(_run())

    def test_pipeline_server_tools(self) -> None:
        async def _run() -> None:
            async with Client(pipeline_mcp) as client:
                tools = {t.name for t in await client.list_tools()}
                self.assertIn("run_lab_pipeline", tools)
                self.assertIn("parse_lab_input_tool", tools)
                self.assertIn("get_pipeline_status", tools)
                self.assertIn("list_pipeline_runs", tools)

                parsed_res = await client.call_tool(
                    "parse_lab_input_tool",
                    {"prompt": "Тема: Демо\nЗавдання: Перевірити парсер"},
                )
                payload = json.loads(parsed_res.content[0].text)
                self.assertEqual(payload["topic"], "Демо")

        asyncio.run(_run())


class TestWebChatUI(unittest.TestCase):
    def test_web_routes(self) -> None:
        client = TestClient(web_app)
        res_home = client.get("/")
        self.assertEqual(res_home.status_code, 200)
        self.assertIn("LabCheat", res_home.text)

        res_def = client.get("/api/defaults")
        self.assertEqual(res_def.status_code, 200)
        self.assertIn("model", res_def.json())

        res_runs = client.get("/api/runs")
        self.assertEqual(res_runs.status_code, 200)
        runs = res_runs.json()["runs"]
        self.assertIsInstance(runs, list)

        # Regression test: runs with "error": null in run.json must NOT return 404.
        completed = next((r for r in runs if r.get("status") == "completed" and r.get("report_url")), None)
        if completed:
            rid = completed["run_id"]
            self.assertEqual(client.get(f"/api/runs/{rid}").status_code, 200)
            self.assertEqual(client.get(completed["report_url"]).status_code, 200)
            if completed.get("image_urls"):
                self.assertEqual(client.get(completed["image_urls"][0]).status_code, 200)
            if completed.get("generated_files"):
                first_file = completed["generated_files"][0]
                self.assertEqual(client.get(f"/api/runs/{rid}/files/{first_file}").status_code, 200)

        res_empty = client.post("/api/run", data={"mode": "pipeline", "prompt": ""})
        self.assertEqual(res_empty.status_code, 400)

        with patch("web.app.run_pipeline", return_value={"run_id": "mock123", "status": "completed", "theme": "Demo"}) as mock_run:
            with open(PROJECT_ROOT / "lab.docx", "rb") as f:
                res_up = client.post(
                    "/api/run",
                    data={"mode": "pipeline", "prompt": "Add responsive design"},
                    files={"file": ("lab.docx", f, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                )
            self.assertEqual(res_up.status_code, 200)
            self.assertEqual(mock_run.call_args.kwargs["prompt"], "Add responsive design")
            uploaded_path = Path(mock_run.call_args.kwargs["file_path"])
            self.assertTrue(uploaded_path.exists())
            uploaded_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
