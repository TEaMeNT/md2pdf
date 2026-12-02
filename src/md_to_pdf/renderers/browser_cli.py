from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

DEFAULT_RENDER_TIMEOUT_SECONDS: float = 120.0
BROWSER_ENV_VAR: str = "MD2PDF_BROWSER"

_BROWSER_COMMAND_NAMES: tuple[str, ...] = (
    "msedge",
    "microsoft-edge",
    "microsoft-edge-stable",
    "google-chrome",
    "google-chrome-stable",
    "chrome",
    "chromium",
    "chromium-browser",
    "brave",
    "brave-browser",
)

_LOCK_ERROR_MARKERS = (
    "permission denied",
    "access is denied",
    "sharing violation",
    "being used by another process",
    "cannot open",
    "unable to open",
    "failed to write",
    "failed to save",
)


def _platform_browser_candidates(platform: str) -> list[str]:
    if platform == "win32":
        return [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\BraveSoftware\Brave-Browser\Application\brave.exe"),
            os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
        ]
    if platform == "darwin":
        return [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            os.path.expanduser("~/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
            os.path.expanduser("~/Applications/Chromium.app/Contents/MacOS/Chromium"),
            os.path.expanduser("~/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"),
        ]
    if platform.startswith("linux"):
        return [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/snap/bin/chromium",
            "/usr/bin/microsoft-edge",
            "/usr/bin/microsoft-edge-stable",
            "/usr/bin/brave-browser",
            "/opt/google/chrome/chrome",
            "/opt/microsoft/msedge/msedge",
        ]
    return []


def get_browser_path() -> str | None:
    """
    Находит установленный Chromium-браузер (Edge, Chrome, Chromium или Brave):
    1. Переменная окружения MD2PDF_BROWSER (путь к файлу или команда в PATH)
    2. Поиск бинарников в PATH через shutil.which
    3. Стандартные пути для Windows, macOS и Linux
    """
    env_browser = os.environ.get(BROWSER_ENV_VAR, "").strip()
    if env_browser:
        expanded = os.path.expanduser(os.path.expandvars(env_browser))
        if os.path.isfile(expanded):
            return expanded
        found_env = shutil.which(expanded)
        if found_env:
            return found_env

    for cmd_name in _BROWSER_COMMAND_NAMES:
        found = shutil.which(cmd_name)
        if found:
            return found

    for p in _platform_browser_candidates(sys.platform):
        if os.path.isfile(p):
            return p
    return None


def path_to_file_uri(path: str | os.PathLike[str]) -> str:
    """Корректно кодирует путь к файлу в file:/// URI (поддерживает #, %, ?, пробелы и Unicode)."""
    return Path(path).resolve().as_uri()


def _decode_output(data: bytes | str | None) -> str:
    if data is None:
        return ""
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace").strip()
    return data.strip()


def _is_file_locked(pdf_path: Path) -> bool:
    """Проверяет, заблокирован ли существующий целевой PDF другим процессом."""
    if not pdf_path.exists():
        return False
    try:
        with open(pdf_path, "r+b"):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def _looks_like_lock_error(stderr_text: str) -> bool:
    lower = stderr_text.lower()
    return any(marker in lower for marker in _LOCK_ERROR_MARKERS)


def _run_browser_print(
    browser_path: str,
    html_path: Path,
    output_pdf_path: Path,
    *,
    has_mermaid: bool,
    timeout: float,
) -> None:
    print(f"Временный HTML сохранен. Запуск рендерера: {os.path.basename(browser_path)}...")

    file_url = path_to_file_uri(html_path)
    time_budget = "10000" if has_mermaid else "6000"
    cmd = [
        browser_path,
        "--headless=new",
        "--disable-gpu",
        "--allow-file-access-from-files",
        "--run-all-compositor-stages-before-draw",
        f"--virtual-time-budget={time_budget}",
        "--no-pdf-header-footer",
        f"--print-to-pdf={output_pdf_path}",
        file_url,
    ]

    try:
        completed = subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        stderr_text = _decode_output(exc.stderr)
        details = f"\nstderr браузера:\n{stderr_text}" if stderr_text else ""
        raise RuntimeError(
            f"Превышен таймаут ({timeout} с) генерации PDF браузером "
            f"{os.path.basename(browser_path)} для '{output_pdf_path}'.{details}"
        ) from exc
    except subprocess.CalledProcessError as exc:
        stderr_text = _decode_output(exc.stderr)
        lock_hint = ""
        if _is_file_locked(output_pdf_path) or _looks_like_lock_error(stderr_text):
            lock_hint = (
                "\nПодсказка: возможно, целевой PDF-файл открыт в другой программе "
                "(например, в PDF-просмотрщике или браузере). Закройте файл и повторите попытку."
            )
        details = f"\nstderr браузера:\n{stderr_text}" if stderr_text else ""
        raise RuntimeError(
            f"Ошибка генерации PDF (код возврата {exc.returncode}) для '{output_pdf_path}'."
            f"{lock_hint}{details}"
        ) from exc

    if not output_pdf_path.is_file():
        stderr_text = _decode_output(completed.stderr)
        details = f"\nstderr браузера:\n{stderr_text}" if stderr_text else ""
        raise RuntimeError(
            f"Браузер {os.path.basename(browser_path)} завершился без ошибки, "
            f"но файл PDF '{output_pdf_path}' не был создан.{details}"
        )

    print(f"Успешно экспортировано в PDF: {output_pdf_path}")


def render_html_to_pdf(
    full_html: str,
    output_pdf_path: str | os.PathLike[str],
    *,
    has_mermaid: bool = False,
    browser_path: str | None = None,
    timeout: float = DEFAULT_RENDER_TIMEOUT_SECONDS,
    temp_html_path: str | os.PathLike[str] | None = None,
) -> str:
    """
    Сохраняет временный HTML в изолированную временную директорию (или указанный путь),
    печатает PDF через headless Chromium CLI и гарантированно очищает временные файлы.
    """
    if browser_path is None:
        browser_path = get_browser_path()
    if not browser_path:
        raise RuntimeError("Не найден браузер Edge или Chrome для генерации PDF.")

    output_pdf = Path(output_pdf_path).resolve()
    if _is_file_locked(output_pdf):
        raise PermissionError(
            f"Не удалось записать PDF '{output_pdf}': файл заблокирован "
            "(вероятно, открыт в другой программе, например в PDF-просмотрщике или браузере). "
            "Закройте файл и повторите попытку."
        )

    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    if temp_html_path is None:
        with tempfile.TemporaryDirectory(prefix="md_to_pdf_") as tmp_dir:
            html_file = Path(tmp_dir) / "document.html"
            html_file.write_text(full_html, encoding="utf-8")
            _run_browser_print(
                browser_path,
                html_file,
                output_pdf,
                has_mermaid=has_mermaid,
                timeout=timeout,
            )
    else:
        html_file = Path(temp_html_path).resolve()
        html_file.write_text(full_html, encoding="utf-8")
        try:
            _run_browser_print(
                browser_path,
                html_file,
                output_pdf,
                has_mermaid=has_mermaid,
                timeout=timeout,
            )
        finally:
            if html_file.exists():
                try:
                    html_file.unlink()
                except OSError:
                    pass

    return browser_path
