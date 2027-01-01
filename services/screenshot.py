from __future__ import annotations

import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WINDOWS_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\CascadiaMono.ttf",
    r"C:\Windows\Fonts\consola.ttf",
    r"C:\Windows\Fonts\cour.ttf",
)
LINUX_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
)
BOLD_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\consolab.ttf",
    r"C:\Windows\Fonts\courbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
)

BROWSER_CANDIDATES = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)


def _load_mono_font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = BOLD_FONT_CANDIDATES if bold else (*WINDOWS_FONT_CANDIDATES, *LINUX_FONT_CANDIDATES)
    for path_str in candidates:
        p = Path(path_str)
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_lines(lines: list[tuple[str, str]], max_chars: int = 92) -> list[tuple[str, str]]:
    wrapped: list[tuple[str, str]] = []
    for text, kind in lines:
        expanded = text.expandtabs(4)
        if not expanded:
            wrapped.append(("", kind))
            continue
        chunks = textwrap.wrap(
            expanded,
            width=max_chars,
            replace_whitespace=False,
            drop_whitespace=False,
            break_long_words=True,
            break_on_hyphens=False,
        )
        for chunk in chunks or [""]:
            wrapped.append((chunk, kind))
    return wrapped


def render_console_screenshot(
    *,
    output_path: str | Path,
    command: str,
    stdout: str = "",
    stderr: str = "",
    stdin_lines: list[str] | None = None,
    returncode: int = 0,
    title: str = "Windows PowerShell",
    cwd_label: str = r"C:\Projects\Lab",
    max_lines: int = 46,
) -> Path:
    """Renders an authentic Windows Terminal / PowerShell screenshot PNG."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    palette = {
        "bg": (12, 12, 12),
        "titlebar": (31, 31, 31),
        "border": (56, 56, 56),
        "title_text": (220, 220, 220),
        "win_btn": (180, 180, 180),
        "prompt": (204, 204, 204),
        "cmd": (242, 242, 100),
        "stdout": (204, 204, 204),
        "stderr": (231, 72, 86),
    }

    display_cmd = command.strip()
    if display_cmd.lower().endswith(".exe") and not display_cmd.startswith((".\\", "./")):
        display_cmd = f".\\{display_cmd}"

    raw_lines: list[tuple[str, str]] = [
        (f"PS {cwd_label}> {display_cmd}", "stdout"),
    ]

    if stdout.strip():
        for line in stdout.rstrip().splitlines():
            raw_lines.append((line, "stdout"))

    if stderr.strip():
        for line in stderr.rstrip().splitlines():
            raw_lines.append((line, "stderr"))

    raw_lines.append(("", "stdout"))
    raw_lines.append((f"PS {cwd_label}> ", "prompt"))

    lines = _wrap_lines(raw_lines, max_chars=96)
    if len(lines) > max_lines:
        omitted = len(lines) - (max_lines - 2)
        lines = lines[: max_lines - 2] + [(f"... ({omitted} more lines)", "stdout"), (f"PS {cwd_label}> ", "prompt")]

    font = _load_mono_font(17)
    title_font = _load_mono_font(13)

    padding_x = 14
    padding_y = 12
    titlebar_h = 34
    line_h = 23
    min_width = 760
    max_width = 1180

    dummy = Image.new("RGB", (10, 10))
    dummy_draw = ImageDraw.Draw(dummy)
    widest = max((dummy_draw.textlength(text, font=font) for text, _ in lines), default=0)
    img_w = int(min(max_width, max(min_width, widest + padding_x * 2 + 18)))
    img_h = int(titlebar_h + padding_y * 2 + max(6, len(lines)) * line_h)

    img = Image.new("RGB", (img_w, img_h), palette["bg"])
    draw = ImageDraw.Draw(img)

    # Windows Terminal chrome (flat title bar + right-aligned min/max/close glyphs).
    draw.rectangle([0, 0, img_w, titlebar_h], fill=palette["titlebar"])
    draw.line([(0, titlebar_h), (img_w, titlebar_h)], fill=palette["border"], width=1)
    draw.rectangle([0, 0, img_w - 1, img_h - 1], outline=palette["border"], width=1)

    # Small terminal prompt icon + title.
    draw.rectangle([12, 10, 28, 24], outline=(160, 160, 160), width=1)
    draw.text((14, 10), ">_", font=_load_mono_font(10, bold=True), fill=(220, 220, 220))
    draw.text((38, 10), title, font=title_font, fill=palette["title_text"])

    # Window control icons (minimize, maximize, close).
    btn_y = titlebar_h // 2
    draw.line([(img_w - 110, btn_y), (img_w - 98, btn_y)], fill=palette["win_btn"], width=1)
    draw.rectangle([img_w - 72, btn_y - 5, img_w - 60, btn_y + 5], outline=palette["win_btn"], width=1)
    draw.line([(img_w - 30, btn_y - 5), (img_w - 20, btn_y + 5)], fill=palette["win_btn"], width=1)
    draw.line([(img_w - 20, btn_y - 5), (img_w - 30, btn_y + 5)], fill=palette["win_btn"], width=1)

    y = titlebar_h + padding_y
    for i, (text, kind) in enumerate(lines):
        if i == 0 and f"PS {cwd_label}> " in text:
            prefix = f"PS {cwd_label}> "
            cmd_part = text[len(prefix):]
            draw.text((padding_x, y), prefix, font=font, fill=palette["prompt"])
            px = padding_x + dummy_draw.textlength(prefix, font=font)
            draw.text((px, y), cmd_part, font=font, fill=palette["cmd"])
        else:
            draw.text((padding_x, y), text, font=font, fill=palette[kind])
        y += line_h

    img.save(str(out), format="PNG")
    return out


def _find_browser_binary() -> str | None:
    for candidate in BROWSER_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    for name in ("msedge", "chromium", "chromium-browser", "google-chrome", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _capture_with_playwright(
    url: str,
    out: Path,
    *,
    width: int,
    height: int,
    timeout_ms: int,
    stdin_lines: list[str] | None,
) -> Path | None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None

    dialog_answers = list(stdin_lines or []) or ["Сергій"]
    answer_idx = {"i": 0}

    with sync_playwright() as p:
        browser = None
        for launch_kwargs in (
            {"channel": "msedge", "headless": True},
            {"channel": "chrome", "headless": True},
            {"headless": True},
        ):
            try:
                browser = p.chromium.launch(**launch_kwargs)
                break
            except Exception:
                continue

        if browser is None:
            return None

        try:
            context = browser.new_context(viewport={"width": width, "height": height})
            page = context.new_page()

            def _handle_dialog(dialog) -> None:
                try:
                    if dialog.type == "prompt":
                        idx = answer_idx["i"]
                        answer = dialog_answers[idx] if idx < len(dialog_answers) else dialog_answers[-1]
                        answer_idx["i"] += 1
                        dialog.accept(answer)
                    else:
                        dialog.accept()
                except Exception:
                    pass

            page.on("dialog", _handle_dialog)
            page.goto(url, wait_until="load", timeout=timeout_ms)
            page.wait_for_timeout(600)
            page.screenshot(path=str(out), full_page=True)
            if out.exists() and out.stat().st_size > 0:
                return out
        except Exception:
            return None
        finally:
            try:
                browser.close()
            except Exception:
                pass
    return None


def _capture_with_cli_browser(
    url: str,
    out: Path,
    *,
    width: int,
    height: int,
    timeout: int,
) -> Path | None:
    browser = _find_browser_binary()
    if not browser:
        return None
    with tempfile.TemporaryDirectory(prefix="labcheat_browser_") as profile_dir:
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-popup-blocking",
            "--hide-scrollbars",
            f"--user-data-dir={profile_dir}",
            f"--window-size={width},{height}",
            "--virtual-time-budget=2500",
            f"--screenshot={out}",
            url,
        ]
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                shell=False,
            )
            if proc.returncode == 0 and out.exists() and out.stat().st_size > 0:
                return out
        except (subprocess.TimeoutExpired, OSError):
            return None
    return None


def capture_web_screenshot(
    html_file: str | Path,
    output_path: str | Path,
    *,
    width: int = 1280,
    height: int = 800,
    timeout: int = 20,
    stdin_lines: list[str] | None = None,
) -> Path | None:
    """Captures a real rendered UI screenshot of a local HTML file (Playwright + system Edge/Chrome, then CLI fallback)."""
    target = Path(html_file).resolve()
    if not target.exists():
        return None

    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    url = target.as_uri()
    shot = _capture_with_playwright(
        url,
        out,
        width=width,
        height=height,
        timeout_ms=timeout * 1000,
        stdin_lines=stdin_lines,
    )
    if shot is not None:
        return shot

    return _capture_with_cli_browser(url, out, width=width, height=height, timeout=timeout)
