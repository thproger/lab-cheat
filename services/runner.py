from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from config import DEFAULT_CODE_TIMEOUT
from services.screenshot import capture_web_screenshot, render_console_screenshot

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
ALLOWED_RUNNERS = {"python", "python3", "py", "node", "dotnet"}
WINDOWS_CSC_CANDIDATES = (
    r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe",
)


def _find_csc_binary() -> str | None:
    found = shutil.which("csc")
    if found:
        return found
    for candidate in WINDOWS_CSC_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None
LOCAL_REF_RE = re.compile(r"""(?:src|href)\s*=\s*["']([^"']+)["']""", flags=re.IGNORECASE)
AUTO_SCREENSHOT_NAMES = {"console_output.png", "web_screenshot.png"}


def _normalize_stdin_lines(stdin_inputs: list[str] | str | None) -> list[str]:
    if stdin_inputs is None:
        return []
    if isinstance(stdin_inputs, str):
        return [line for line in stdin_inputs.splitlines()]
    return [str(item) for item in stdin_inputs]


def _snapshot_images(code_dir: Path) -> set[Path]:
    if not code_dir.exists():
        return set()
    return {
        p.resolve()
        for p in code_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    }


def _clean_auto_screenshots(images_dir: Path | None) -> None:
    if images_dir is None or not images_dir.exists():
        return
    for name in AUTO_SCREENSHOT_NAMES:
        candidate = images_dir / name
        if candidate.exists():
            try:
                candidate.unlink()
            except OSError:
                pass


def _collect_new_images(before: set[Path], code_dir: Path, images_dir: Path | None) -> list[str]:
    after = _snapshot_images(code_dir)
    created = sorted(after - before)
    if not created or images_dir is None:
        return [str(p) for p in created]

    images_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for img in created:
        dest = images_dir / img.name
        idx = 1
        while dest.exists():
            dest = images_dir / f"{img.stem}_{idx}{img.suffix}"
            idx += 1
        shutil.copy2(img, dest)
        copied.append(str(dest))
    return copied


def _decode_bytes(data: bytes | None) -> str:
    if not data:
        return ""
    for enc in ("utf-8", "cp866", "cp1251"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _run_subprocess(
    cmd: list[str],
    cwd: Path,
    timeout: int,
    stdin_lines: list[str] | None = None,
) -> tuple[int, str, str, int]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    stdin_payload = ("\n".join(stdin_lines) + "\n").encode("utf-8") if stdin_lines else None
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            input=stdin_payload,
            capture_output=True,
            timeout=timeout,
            shell=False,
        )
        duration_ms = int((time.perf_counter() - start) * 1000)
        return proc.returncode, _decode_bytes(proc.stdout), _decode_bytes(proc.stderr), duration_ms
    except subprocess.TimeoutExpired as exc:
        duration_ms = int((time.perf_counter() - start) * 1000)
        out = _decode_bytes(exc.stdout) if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = f"Execution timed out ({timeout}s)."
        return 124, out, err, duration_ms
    except OSError as exc:
        duration_ms = int((time.perf_counter() - start) * 1000)
        return 127, "", f"Failed to start process: {exc}", duration_ms


def _validate_static_web(
    code_dir: Path,
    timeout: int,
    *,
    images_dir: Path | None = None,
    capture_screenshot: bool = True,
    stdin_lines: list[str] | None = None,
) -> dict[str, Any]:
    html_files = sorted(code_dir.rglob("*.html"))
    js_files = sorted(code_dir.rglob("*.js"))
    errors: list[str] = []
    notes: list[str] = []

    if not html_files:
        return {
            "execution_ok": False,
            "mode": "static_web",
            "returncode": 1,
            "command": "static_web_check",
            "stdout": "",
            "stderr": "Не знайдено жодного HTML-файлу для веб-проєкту.",
            "duration_ms": 0,
            "images_found": [],
        }

    for html_file in html_files:
        content = html_file.read_text(encoding="utf-8", errors="replace")
        if "<html" not in content.lower() and "<!doctype" not in content.lower():
            errors.append(f"{html_file.name}: відсутня базова структура HTML.")
        for ref in LOCAL_REF_RE.findall(content):
            if ref.startswith(("http://", "https://", "//", "data:", "#", "mailto:", "tel:")):
                continue
            clean_ref = ref.split("?", 1)[0].split("#", 1)[0]
            if clean_ref and not (html_file.parent / clean_ref).exists():
                errors.append(f"{html_file.name}: відсутній локальний ресурс '{clean_ref}'.")

    notes.append(f"Перевірено HTML-файлів: {len(html_files)}.")

    node_bin = shutil.which("node")
    if js_files and node_bin:
        for js_file in js_files:
            rc, _out, err, _ms = _run_subprocess([node_bin, "--check", str(js_file)], code_dir, timeout)
            if rc != 0:
                errors.append(f"Синтаксична помилка у {js_file.name}: {err.strip()}")
            else:
                notes.append(f"JS syntax OK: {js_file.name}")
    elif js_files:
        notes.append(f"JS-файлів підключено: {len(js_files)}.")

    ok = len(errors) == 0
    images_found: list[str] = []
    if ok and capture_screenshot and images_dir is not None:
        images_dir.mkdir(parents=True, exist_ok=True)
        main_html = next((p for p in html_files if p.name.lower() == "index.html"), html_files[0])
        web_shot = capture_web_screenshot(
            main_html,
            images_dir / "web_screenshot.png",
            timeout=20,
            stdin_lines=stdin_lines,
        )
        if web_shot is not None:
            images_found.append(str(web_shot))
            notes.append(f"Знімок інтерфейсу збережено: {web_shot.name}")
        else:
            fallback = render_console_screenshot(
                output_path=images_dir / "console_output.png",
                command=f"validate {main_html.name}",
                stdout="\n".join(notes),
                returncode=0,
                title="Перевірка веб-проєкту",
            )
            images_found.append(str(fallback))

    return {
        "execution_ok": ok,
        "mode": "static_web",
        "returncode": 0 if ok else 1,
        "command": "static_web_check",
        "stdout": "\n".join(notes),
        "stderr": "\n".join(errors),
        "duration_ms": 0,
        "images_found": images_found,
    }


def _resolve_custom_command(run_command: str | None) -> list[str] | None:
    if not run_command:
        return None
    try:
        tokens = shlex.split(run_command, posix=(os.name != "nt"))
    except ValueError:
        return None
    if not tokens:
        return None
    head = Path(tokens[0]).stem.lower()
    if head not in ALLOWED_RUNNERS:
        return None
    if head in {"python", "python3", "py"}:
        tokens[0] = sys.executable
    elif head == "node":
        node_bin = shutil.which("node")
        if not node_bin:
            return None
        tokens[0] = node_bin
    elif head == "dotnet":
        dotnet_bin = shutil.which("dotnet")
        if not dotnet_bin:
            return None
        tokens[0] = dotnet_bin
    return tokens


def _maybe_render_console_shot(
    *,
    execution_ok: bool,
    capture_screenshot: bool,
    images_found: list[str],
    images_dir: Path | None,
    command_label: str,
    stdout: str,
    stderr: str,
    stdin_lines: list[str],
    returncode: int,
) -> list[str]:
    if not execution_ok or not capture_screenshot or images_found or images_dir is None:
        return images_found
    shot = render_console_screenshot(
        output_path=images_dir / "console_output.png",
        command=command_label,
        stdout=stdout,
        stderr=stderr,
        stdin_lines=stdin_lines,
        returncode=returncode,
    )
    return [str(shot)]


def run_generated_code(
    code_dir: str | Path,
    *,
    main_file: str | None = None,
    run_command: str | None = None,
    stdin_inputs: list[str] | str | None = None,
    images_dir: str | Path | None = None,
    capture_screenshot: bool = True,
    timeout: int = DEFAULT_CODE_TIMEOUT,
) -> dict[str, Any]:
    """Executes or validates generated code inside code_dir with optional stdin auto-input and screenshot capture."""
    root = Path(code_dir).resolve()
    if not root.exists():
        return {
            "execution_ok": False,
            "mode": "missing",
            "returncode": 1,
            "command": "",
            "stdout": "",
            "stderr": f"Папка з кодом не існує: {root}",
            "duration_ms": 0,
            "images_found": [],
            "stdin_used": [],
        }

    stdin_lines = _normalize_stdin_lines(stdin_inputs)
    img_dir_path = Path(images_dir).resolve() if images_dir else None
    _clean_auto_screenshots(img_dir_path)
    before_images = _snapshot_images(root)

    all_files = [p for p in sorted(root.rglob("*")) if p.is_file()]
    if not all_files:
        return {
            "execution_ok": False,
            "mode": "empty",
            "returncode": 1,
            "command": "",
            "stdout": "",
            "stderr": "У папці з кодом немає згенерованих файлів.",
            "duration_ms": 0,
            "images_found": [],
            "stdin_used": stdin_lines,
        }

    target = (root / main_file).resolve() if main_file else None
    if target is None or not target.exists():
        py_files = [p for p in all_files if p.suffix.lower() == ".py"]
        cs_files = [p for p in all_files if p.suffix.lower() == ".cs"]
        html_files = [p for p in all_files if p.suffix.lower() == ".html"]
        js_files = [p for p in all_files if p.suffix.lower() in {".js", ".mjs"}]
        if cs_files:
            target = cs_files[0]
        elif py_files:
            target = py_files[0]
        elif html_files:
            target = html_files[0]
        elif js_files:
            target = js_files[0]
        else:
            target = all_files[0]

    suffix = target.suffix.lower()

    # Static web project check when main file is HTML or HTML exists alongside JS/CSS.
    if suffix == ".html" or (
        suffix in {".js", ".css"} and any(p.suffix.lower() == ".html" for p in all_files)
    ):
        web_res = _validate_static_web(
            root,
            timeout,
            images_dir=img_dir_path,
            capture_screenshot=capture_screenshot,
            stdin_lines=stdin_lines,
        )
        web_res["stdin_used"] = stdin_lines
        return web_res

    # Custom allowlisted command (if LLM specified one).
    custom_cmd = _resolve_custom_command(run_command)
    if custom_cmd and suffix not in {".html"}:
        cmd_label = run_command or " ".join(Path(t).name for t in custom_cmd)
        rc, out, err, ms = _run_subprocess(custom_cmd, root, timeout, stdin_lines=stdin_lines)
        images = _collect_new_images(before_images, root, img_dir_path)
        images = _maybe_render_console_shot(
            execution_ok=(rc == 0),
            capture_screenshot=capture_screenshot,
            images_found=images,
            images_dir=img_dir_path,
            command_label=cmd_label,
            stdout=out.strip(),
            stderr=err.strip(),
            stdin_lines=stdin_lines,
            returncode=rc,
        )
        return {
            "execution_ok": rc == 0,
            "mode": "custom",
            "returncode": rc,
            "command": cmd_label,
            "stdout": out.strip(),
            "stderr": err.strip(),
            "duration_ms": ms,
            "images_found": images,
            "stdin_used": stdin_lines,
        }

    # C# compilation and execution via dotnet or Windows Framework csc.exe.
    if suffix == ".cs":
        cs_files = sorted(p for p in all_files if p.suffix.lower() == ".cs")
        csproj_files = sorted(p for p in all_files if p.suffix.lower() == ".csproj")
        dotnet_bin = shutil.which("dotnet")
        if dotnet_bin and csproj_files:
            cmd = [dotnet_bin, "run", "--project", str(csproj_files[0])]
            cmd_label = f"dotnet run {csproj_files[0].name}"
            rc, out, err, ms = _run_subprocess(cmd, root, max(timeout, 45), stdin_lines=stdin_lines)
            images = _collect_new_images(before_images, root, img_dir_path)
            images = _maybe_render_console_shot(
                execution_ok=(rc == 0),
                capture_screenshot=capture_screenshot,
                images_found=images,
                images_dir=img_dir_path,
                command_label=cmd_label,
                stdout=out.strip(),
                stderr=err.strip(),
                stdin_lines=stdin_lines,
                returncode=rc,
            )
            return {
                "execution_ok": rc == 0,
                "mode": "csharp_dotnet",
                "returncode": rc,
                "command": cmd_label,
                "stdout": out.strip(),
                "stderr": err.strip(),
                "duration_ms": ms,
                "images_found": images,
                "stdin_used": stdin_lines,
            }

        csc_bin = _find_csc_binary()
        if not csc_bin:
            return {
                "execution_ok": True,
                "mode": "csharp_no_compiler",
                "returncode": 0,
                "command": "csc_unavailable",
                "stdout": f"Файл {target.name} збережено (компілятор C# не знайдено).",
                "stderr": "",
                "duration_ms": 0,
                "images_found": [],
                "stdin_used": stdin_lines,
            }

        exe_path = root / "program.exe"
        compile_cmd = [
            csc_bin,
            "/nologo",
            "/utf8output",
            f"/out:{exe_path}",
            *(str(p) for p in cs_files),
        ]
        rc, comp_out, comp_err, comp_ms = _run_subprocess(compile_cmd, root, timeout)
        if rc != 0:
            err_msg = "\n".join(x.strip() for x in (comp_out, comp_err) if x.strip())
            return {
                "execution_ok": False,
                "mode": "csharp_csc",
                "returncode": rc,
                "command": f"csc {target.name}",
                "stdout": comp_out.strip(),
                "stderr": err_msg or "Помилка компіляції C#.",
                "duration_ms": comp_ms,
                "images_found": [],
                "stdin_used": stdin_lines,
            }

        run_label = "program.exe"
        rc, out, err, run_ms = _run_subprocess([str(exe_path)], root, timeout, stdin_lines=stdin_lines)
        images = _collect_new_images(before_images, root, img_dir_path)
        images = _maybe_render_console_shot(
            execution_ok=(rc == 0),
            capture_screenshot=capture_screenshot,
            images_found=images,
            images_dir=img_dir_path,
            command_label=run_label,
            stdout=out.strip(),
            stderr=err.strip(),
            stdin_lines=stdin_lines,
            returncode=rc,
        )
        return {
            "execution_ok": rc == 0,
            "mode": "csharp_csc",
            "returncode": rc,
            "command": run_label,
            "stdout": out.strip(),
            "stderr": err.strip(),
            "duration_ms": comp_ms + run_ms,
            "images_found": images,
            "stdin_used": stdin_lines,
        }

    # Python script execution.
    if suffix == ".py":
        cmd = [sys.executable, str(target)]
        cmd_label = f"python {target.name}"
        rc, out, err, ms = _run_subprocess(cmd, root, timeout, stdin_lines=stdin_lines)
        images = _collect_new_images(before_images, root, img_dir_path)
        images = _maybe_render_console_shot(
            execution_ok=(rc == 0),
            capture_screenshot=capture_screenshot,
            images_found=images,
            images_dir=img_dir_path,
            command_label=cmd_label,
            stdout=out.strip(),
            stderr=err.strip(),
            stdin_lines=stdin_lines,
            returncode=rc,
        )
        return {
            "execution_ok": rc == 0,
            "mode": "python",
            "returncode": rc,
            "command": cmd_label,
            "stdout": out.strip(),
            "stderr": err.strip(),
            "duration_ms": ms,
            "images_found": images,
            "stdin_used": stdin_lines,
        }

    # Standalone JS script execution via Node (if installed).
    if suffix in {".js", ".mjs"}:
        node_bin = shutil.which("node")
        if not node_bin:
            return {
                "execution_ok": True,
                "mode": "syntax_skipped",
                "returncode": 0,
                "command": "node_unavailable",
                "stdout": f"Node.js не встановлено; файл {target.name} збережено без запуску.",
                "stderr": "",
                "duration_ms": 0,
                "images_found": [],
                "stdin_used": stdin_lines,
            }
        cmd = [node_bin, str(target)]
        cmd_label = f"node {target.name}"
        rc, out, err, ms = _run_subprocess(cmd, root, timeout, stdin_lines=stdin_lines)
        images = _collect_new_images(before_images, root, img_dir_path)
        images = _maybe_render_console_shot(
            execution_ok=(rc == 0),
            capture_screenshot=capture_screenshot,
            images_found=images,
            images_dir=img_dir_path,
            command_label=cmd_label,
            stdout=out.strip(),
            stderr=err.strip(),
            stdin_lines=stdin_lines,
            returncode=rc,
        )
        return {
            "execution_ok": rc == 0,
            "mode": "node",
            "returncode": rc,
            "command": cmd_label,
            "stdout": out.strip(),
            "stderr": err.strip(),
            "duration_ms": ms,
            "images_found": images,
            "stdin_used": stdin_lines,
        }

    # Fallback: file exists and is readable.
    return {
        "execution_ok": target.stat().st_size > 0,
        "mode": "file_check",
        "returncode": 0 if target.stat().st_size > 0 else 1,
        "command": f"exists:{target.name}",
        "stdout": f"Файл {target.name} створено ({target.stat().st_size} байт).",
        "stderr": "" if target.stat().st_size > 0 else f"Файл {target.name} порожній.",
        "duration_ms": 0,
        "images_found": [],
        "stdin_used": stdin_lines,
    }
