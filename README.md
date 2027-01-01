# LabCheat

Повноцінний пайплайн для виконання лабораторних робіт та оформлення `.docx` звітів (за ДСТУ-шаблоном `res.docx`) на **LangGraph + LiteLLM + Langfuse + FastMCP**.

## Архітектура

```text
START
  -> parse_input              (промпт, .docx файл, або обидва; таблиці + зображення)
  -> generate_code            (LLM через LiteLLM -> JSON -> безпечний запис у runs/<id>/code/)
  -> run_code                 (запуск Python/Node або валідація HTML/CSS/JS з таймаутом)
       ├─ помилка і attempt < max_retries -> повернення до generate_code з traceback
       ├─ помилка і attempt >= max_retries -> status="failed", END (звіт не створюється)
       └─ успіх -> finalize_report_content (висновок + відповіді на контрольні питання)
                -> create_report           (оформлення .docx через res.docx)
                -> END
```

## Структура проєкту

- `config.py` — налаштування з `.env`
- `state.py` — схема стану LangGraph (`State`)
- `graph.py` — повний граф LangGraph, `run_pipeline()`, маніфест запусків `run.json`
- `main.py` — CLI для запуску повного циклу
- `services/read_question.py` — універсальний парсер `.docx` (включно з таблицями та картинками) і промптів
- `services/llm.py` — генерація коду та висновків через LiteLLM із безпечним записом файлів і Langfuse-генераціями
- `services/runner.py` — ізольований запуск Python/Node коду з автовведенням `stdin`, валідація статичних веб-проєктів (`index.html`/`styles.css`/`script.js`) та автостворення знімків результату
- `services/screenshot.py` — фото реального інтерфейсу для HTML/CSS/JS (Playwright + системний Edge/Chrome з автообробкою `prompt()`/`alert()`) та рендер терміналу для консольних програм (Pillow)
- `web/` — легенький веб-інтерфейс чату на Starlette (`app.py`, `index.html`, `styles.css`, `app.js`)
- `services/response.py` — оформлення `.docx` звіту за шаблоном `res.docx`
- `services/observability.py` — інтеграція Langfuse v5 (`CallbackHandler`, `trace_context`, `observe_generation`, `flush`)
- `mcp_servers/pipeline_server.py` — **окремий MCP-сервер** для повного циклу
- `mcp_servers/report_server.py` — **окремий MCP-сервер** тільки для створення звіту (без LLM)
- `tests/test_pipeline.py` — автотести парсера, раннера, форматування `.docx`, LangGraph retry-циклу та обох MCP-серверів

## Налаштування `.env`

Скопіюйте `.env.example` у `.env` і вкажіть потрібні ключі:

```env
LLM_MODEL=openai/gpt-6-luna
OPENAI_API_KEY=...
# або GEMINI_API_KEY=... з LLM_MODEL=gemini/gemini-2.5-flash

# Опціонально (якщо порожньо — трейсинг просто вимкнений без помилок)
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_HOST=https://cloud.langfuse.com
```

## Веб-інтерфейс чату

```powershell
.venv\Scripts\python.exe web\app.py
```

Відкрийте `http://127.0.0.1:8080` — можна прикріпити `.docx`, написати завдання/побажання, вказати автовведення (`stdin` / `prompt()`), переглянути згенерований код і фото інтерфейсу/консолі та завантажити готовий `.docx` звіт.

## Запуск з CLI

```powershell
# З .docx файлу
.venv\Scripts\python.exe main.py --file lab.docx --variant 15 --discipline "Фронтенд-розробка"

# Тільки з промпту
.venv\Scripts\python.exe main.py --prompt "Тема: Сортування\nЗавдання: Реалізувати mergesort на Python" --work-number 4 --variant 15

# З автовведенням у консоль (за замовчуванням автоматично робиться знімок екрана -> Рисунок 1 перед Висновком)
.venv\Scripts\python.exe main.py --prompt "Напиши калькулятор квадрата числа через input()" --stdin "Сергій" --stdin "7"

# Вимкнути автознімок
.venv\Scripts\python.exe main.py --file lab.docx --no-screenshot
```

## Окремі MCP-сервери

### 1. MCP-сервер повного циклу (`mcp_servers/pipeline_server.py`)
Інструменти:
- `run_lab_pipeline` — повний LangGraph цикл (вхід → код → запуск → автовиправлення → звіт `.docx`)
- `parse_lab_input_tool` — попередній парсинг `.docx` або промпту без LLM
- `get_pipeline_status` — статус і шляхи до артефактів запуску за `run_id`
- `list_pipeline_runs` — список останніх запусків

### 2. MCP-сервер тільки для звіту (`mcp_servers/report_server.py`)
Інструменти:
- `create_lab_report` — створення `.docx` звіту напряму з готової папки коду/зображень (без LLM)
- `list_report_templates` — список доступних `.docx` шаблонів

### Підключення до Gemini CLI (`~/.gemini/settings.json`)

```json
{
  "mcpServers": {
    "labcheat-pipeline": {
      "command": "C:\\Users\\Acer\\PycharmProjects\\LabCheat\\.venv\\Scripts\\python.exe",
      "args": [
        "C:\\Users\\Acer\\PycharmProjects\\LabCheat\\mcp_servers\\pipeline_server.py"
      ]
    },
    "labcheat-report": {
      "command": "C:\\Users\\Acer\\PycharmProjects\\LabCheat\\.venv\\Scripts\\python.exe",
      "args": [
        "C:\\Users\\Acer\\PycharmProjects\\LabCheat\\mcp_servers\\report_server.py"
      ]
    }
  }
}
```

### HTTP-режим (опціонально)

```powershell
.venv\Scripts\python.exe mcp_servers\pipeline_server.py --transport http --port 8000
.venv\Scripts\python.exe mcp_servers\report_server.py --transport http --port 8001
```

## Тести

```powershell
.venv\Scripts\python.exe tests\test_pipeline.py
.venv\Scripts\python.exe test.py
```
