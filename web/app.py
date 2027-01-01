from __future__ import annotations

import asyncio
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import uvicorn
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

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
from graph import get_run_manifest, list_runs, run_pipeline
from services.response import Report, create_response

WEB_DIR = Path(__file__).resolve().parent
UPLOADS_DIR = DEFAULT_RUNS_DIR / "_uploads"


def _safe_child(base: Path, name: str) -> Path | None:
    if not name or ".." in name or "/" in name or "\\" in name:
        return None
    resolved_base = base.resolve()
    target = (resolved_base / name).resolve()
    try:
        target.relative_to(resolved_base)
    except ValueError:
        return None
    return target


def _safe_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^\w.\-() ]+", "_", base, flags=re.UNICODE).strip()
    return cleaned or "lab.docx"


def _is_valid_manifest(manifest: dict[str, Any]) -> bool:
    return bool(manifest and manifest.get("run_id"))


def _serialize_run(manifest: dict[str, Any]) -> dict[str, Any]:
    run_id = manifest.get("run_id") or ""
    images_dir = Path(manifest["images_dir"]) if manifest.get("images_dir") else None
    image_urls: list[str] = []
    if images_dir and images_dir.exists():
        for p in sorted(images_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
                image_urls.append(f"/api/runs/{run_id}/images/{p.name}")

    output_path = manifest.get("output_path")
    has_report = bool(output_path and Path(output_path).exists())
    source_path = manifest.get("source_file_path")
    has_source_file = bool(source_path and Path(source_path).exists())

    return {
        **manifest,
        "image_urls": image_urls,
        "report_url": f"/api/runs/{run_id}/report" if has_report else None,
        "can_reuse_file": has_source_file,
    }


async def index(_request) -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


async def api_defaults(_request) -> JSONResponse:
    return JSONResponse(
        {
            "model": DEFAULT_MODEL,
            "discipline": DEFAULT_DISCIPLINE,
            "teacher": DEFAULT_TEACHER,
            "reglaments": DEFAULT_REGLAMENTS,
            "variant": DEFAULT_VARIANT,
            "work_number": DEFAULT_WORK_NUMBER,
            "max_retries": DEFAULT_MAX_RETRIES,
        }
    )


async def api_list_runs(_request) -> JSONResponse:
    items = [_serialize_run(m) for m in list_runs(limit=40)]
    return JSONResponse({"runs": items})


async def api_get_run(request) -> JSONResponse:
    run_id = request.path_params["run_id"]
    manifest = get_run_manifest(run_id)
    if not _is_valid_manifest(manifest):
        return JSONResponse({"error": manifest.get("error", "Запуск не знайдено")}, status_code=404)
    return JSONResponse(_serialize_run(manifest))


async def api_download_report(request):
    run_id = request.path_params["run_id"]
    manifest = get_run_manifest(run_id)
    if not _is_valid_manifest(manifest) or not manifest.get("output_path"):
        return JSONResponse({"error": "Звіт не знайдено"}, status_code=404)
    report_path = Path(manifest["output_path"])
    if not report_path.exists():
        return JSONResponse({"error": "Файл звіту відсутній"}, status_code=404)
    work_num = manifest.get("work_number") or "report"
    return FileResponse(
        report_path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=f"lab_{work_num}_{run_id}.docx",
    )


async def api_get_image(request):
    run_id = request.path_params["run_id"]
    filename = request.path_params["filename"]
    manifest = get_run_manifest(run_id)
    if not _is_valid_manifest(manifest) or not manifest.get("images_dir"):
        return JSONResponse({"error": "Не знайдено"}, status_code=404)
    target = _safe_child(Path(manifest["images_dir"]), filename)
    if target is None or not target.exists():
        return JSONResponse({"error": "Файл не знайдено"}, status_code=404)
    return FileResponse(target)


async def api_get_code_file(request):
    run_id = request.path_params["run_id"]
    filename = request.path_params["filename"]
    manifest = get_run_manifest(run_id)
    if not _is_valid_manifest(manifest) or not manifest.get("code_dir"):
        return JSONResponse({"error": "Не знайдено"}, status_code=404)
    code_root = Path(manifest["code_dir"]).resolve()
    target = (code_root / filename).resolve()
    try:
        target.relative_to(code_root)
    except ValueError:
        return JSONResponse({"error": "Некоректний шлях"}, status_code=400)
    if not target.exists() or not target.is_file():
        return JSONResponse({"error": "Файл не знайдено"}, status_code=404)
    return JSONResponse(
        {
            "name": filename,
            "content": target.read_text(encoding="utf-8", errors="replace"),
        }
    )


def _to_int(val: Any, fallback: int) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return fallback


async def api_run(request) -> JSONResponse:
    form = await request.form()
    mode = str(form.get("mode") or "pipeline").strip()
    prompt = str(form.get("prompt") or "").strip() or None
    reuse_run_id = str(form.get("reuse_run_id") or "").strip() or None
    work_number_raw = str(form.get("work_number") or "").strip()
    work_number = int(work_number_raw) if work_number_raw.isdigit() else None
    variant = _to_int(form.get("variant"), DEFAULT_VARIANT)
    teacher = str(form.get("teacher") or DEFAULT_TEACHER).strip()
    reglaments = str(form.get("reglaments") or DEFAULT_REGLAMENTS or "").strip() or None
    discipline = str(form.get("discipline") or DEFAULT_DISCIPLINE).strip()
    model = str(form.get("model") or DEFAULT_MODEL).strip() or DEFAULT_MODEL
    max_retries = max(1, min(5, _to_int(form.get("max_retries"), DEFAULT_MAX_RETRIES)))
    stdin_raw = str(form.get("stdin_inputs") or "").strip()
    stdin_inputs = [line for line in stdin_raw.splitlines() if line.strip()] or None
    auto_screenshot = str(form.get("auto_screenshot") or "true").lower() in {"true", "1", "on", "yes"}
    use_llm_parser = str(form.get("use_llm_parser") or "true").lower() in {"true", "1", "on", "yes"}

    uploaded = form.get("file")
    saved_file_path: str | None = None
    if uploaded is not None and getattr(uploaded, "filename", ""):
        orig_name = _safe_filename(uploaded.filename)
        if not orig_name.lower().endswith(".docx"):
            return JSONResponse(
                {"status": "failed", "error": "Поки підтримуються лише файли .docx."},
                status_code=400,
            )
        UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        dest = (UPLOADS_DIR / f"{uuid.uuid4().hex[:8]}_{orig_name}").resolve()
        content = await uploaded.read()
        if not content:
            return JSONResponse(
                {"status": "failed", "error": "Завантажений файл порожній."},
                status_code=400,
            )
        dest.write_bytes(content)
        saved_file_path = str(dest)
    elif reuse_run_id:
        prev_manifest = get_run_manifest(reuse_run_id)
        prev_file = prev_manifest.get("source_file_path") if _is_valid_manifest(prev_manifest) else None
        if prev_file and Path(prev_file).exists():
            saved_file_path = prev_file

    if mode == "report_only":
        code_dir = str(form.get("code_dir") or "").strip() or None
        images_dir = str(form.get("images_dir") or "").strip() or None
        theme = str(form.get("theme") or "Лабораторна робота").strip()
        task = prompt or ""
        if not task:
            return JSONResponse({"status": "failed", "error": "Вкажіть текст завдання."}, status_code=400)
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        out_path = DEFAULT_RUNS_DIR / run_id / "result.docx"
        report_res = await asyncio.to_thread(
            create_response,
            Report(
                theme=theme,
                task=task,
                work_number=work_number or DEFAULT_WORK_NUMBER,
                variant=variant,
                teacher=teacher,
                reglaments=reglaments,
                discipline=discipline,
                code_dir=code_dir,
                images_dir=images_dir,
                template_path=str(DEFAULT_TEMPLATE_PATH),
                output_path=str(out_path),
            ),
        )
        if report_res.get("status") != "ok":
            return JSONResponse({"status": "failed", "error": report_res.get("error")}, status_code=400)
        manifest = {
            "run_id": run_id,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "status": "completed",
            "error": None,
            "theme": theme,
            "work_number": work_number or DEFAULT_WORK_NUMBER,
            "variant": variant,
            "discipline": discipline,
            "code_dir": code_dir,
            "images_dir": images_dir,
            "generated_files": report_res.get("files_included", []),
            "output_path": report_res.get("output_path"),
            "report_result": report_res,
        }
        run_dir = DEFAULT_RUNS_DIR / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "run.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return JSONResponse(_serialize_run(manifest))

    if not prompt and not saved_file_path:
        return JSONResponse(
            {"status": "failed", "error": "Перетягніть .docx файл або опишіть завдання."},
            status_code=400,
        )

    result = await asyncio.to_thread(
        run_pipeline,
        prompt=prompt,
        file_path=saved_file_path,
        work_number=work_number,
        variant=variant,
        teacher=teacher,
        reglaments=reglaments,
        discipline=discipline,
        model=model,
        max_retries=max_retries,
        auto_screenshot=auto_screenshot,
        use_llm_parser=use_llm_parser,
        stdin_inputs=stdin_inputs,
    )
    return JSONResponse(_serialize_run(result))


routes = [
    Route("/", index),
    Route("/api/defaults", api_defaults),
    Route("/api/runs", api_list_runs),
    Route("/api/runs/{run_id}", api_get_run),
    Route("/api/runs/{run_id}/report", api_download_report),
    Route("/api/runs/{run_id}/images/{filename}", api_get_image),
    Route("/api/runs/{run_id}/files/{filename:path}", api_get_code_file),
    Route("/api/run", api_run, methods=["POST"]),
    Mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static"),
]

app = Starlette(routes=routes)


def main() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8080)


if __name__ == "__main__":
    main()
