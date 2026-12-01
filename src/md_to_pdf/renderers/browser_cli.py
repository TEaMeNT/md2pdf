import os
import subprocess


def get_browser_path():
    """Находит установленный Chromium-браузер (Edge или Chrome) в Windows."""
    paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for p in paths:
        if os.path.isfile(p):
            return p
    return None


def render_html_to_pdf(
    full_html: str,
    temp_html_path: str,
    output_pdf_path: str,
    *,
    has_mermaid: bool,
    browser_path: str | None = None,
) -> str:
    """Сохраняет временный HTML, печатает PDF через Chromium CLI и удаляет временный файл."""
    if browser_path is None:
        browser_path = get_browser_path()
    if not browser_path:
        raise RuntimeError("Не найден браузер Edge или Chrome для генерации PDF.")

    with open(temp_html_path, 'w', encoding='utf-8') as f:
        f.write(full_html)

    print(f"Временный HTML сохранен. Запуск рендерера: {os.path.basename(browser_path)}...")

    file_url = f"file:///{temp_html_path.replace(os.sep, '/')}"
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
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Успешно экспортировано в PDF: {output_pdf_path}")
    finally:
        if os.path.exists(temp_html_path):
            try:
                os.remove(temp_html_path)
            except Exception:
                pass

    return browser_path
