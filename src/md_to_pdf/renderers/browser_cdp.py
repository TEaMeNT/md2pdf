from __future__ import annotations

import base64
from collections import deque
from contextlib import ExitStack
from dataclasses import dataclass, field
import html as html_lib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Any

from websockets.sync.client import ClientConnection, connect as ws_connect

from md_to_pdf.pipeline.frontmatter import DocumentMetadata
from md_to_pdf.styles import DEFAULT_THEME, get_theme_header_footer_colors
from md_to_pdf.renderers.browser_cli import (
    DEFAULT_RENDER_TIMEOUT_SECONDS,
    _is_file_locked,
    get_browser_path,
    path_to_file_uri,
)
from md_to_pdf.renderers.pdf_postprocess import apply_pdf_metadata_bytes

_DEVTOOLS_WS_RE = re.compile(r"DevTools listening on (ws://\S+)")
_DEFAULT_STARTUP_TIMEOUT_SECONDS: float = 30.0
_MAX_HEADER_TITLE_CHARS: int = 85


class CDPError(RuntimeError):
    """Ошибка протокола Chrome DevTools Protocol."""


@dataclass
class PdfRenderOptions:
    """Настройки печати PDF через Chromium CDP (Page.printToPDF)."""

    display_header_footer: bool = True
    header_title: str | None = None
    generate_document_outline: bool = True
    generate_tagged_pdf: bool = True
    offline: bool = False
    timeout: float = DEFAULT_RENDER_TIMEOUT_SECONDS
    title: str | None = None
    metadata: DocumentMetadata | None = None
    theme: str = DEFAULT_THEME


@dataclass
class CDPRenderReport:
    """Диагностическая информация о завершённом CDP-рендере."""

    pdf_bytes: bytes
    ready_payload: dict[str, Any] = field(default_factory=dict)
    blocked_network_urls: list[str] = field(default_factory=list)


def _truncate_header_title(title: str, max_chars: int = _MAX_HEADER_TITLE_CHARS) -> str:
    clean = re.sub(r"\s+", " ", title).strip()
    if len(clean) <= max_chars:
        return clean
    return clean[: max_chars - 1].rstrip() + "…"


def build_header_template(
    header_title: str | None = None,
    *,
    theme: str = DEFAULT_THEME,
) -> str:
    """
    Формирует HTML-шаблон верхнего колонтитула для Page.printToPDF.
    Если header_title не задан, возвращает пустой ненулевой маркер, чтобы Chromium
    не подставлял служебные дату/URL по умолчанию.
    """
    if not header_title or not header_title.strip():
        return "<span></span>"
    header_color, _ = get_theme_header_footer_colors(theme)
    escaped = html_lib.escape(_truncate_header_title(header_title))
    return (
        '<div style="width:100%; font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\','
        f"Helvetica,Arial,sans-serif; font-size:8pt; color:{header_color}; "
        'padding:0 15mm; box-sizing:border-box; display:flex; justify-content:flex-start; '
        'align-items:center; overflow:hidden; white-space:nowrap; text-overflow:ellipsis;">'
        f"<span>{escaped}</span>"
        "</div>"
    )


def build_footer_template(*, theme: str = DEFAULT_THEME) -> str:
    """Формирует минималистичный HTML-шаблон нижнего колонтитула «X / Y»."""
    _, footer_color = get_theme_header_footer_colors(theme)
    return (
        '<div style="width:100%; font-family:-apple-system,BlinkMacSystemFont,\'Segoe UI\','
        f"Helvetica,Arial,sans-serif; font-size:8.5pt; color:{footer_color}; "
        'padding:0 15mm; box-sizing:border-box; display:flex; justify-content:flex-end; '
        'align-items:center;">'
        '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span>'
        "</div>"
    )


class BrowserCDPSession:
    """
    Управляет жизненным циклом одного headless Chromium-процесса и WebSocket-соединением CDP.
    Поддерживает переиспользование браузера для пакетной конвертации нескольких документов.
    """

    def __init__(
        self,
        browser_path: str | None = None,
        *,
        startup_timeout: float = _DEFAULT_STARTUP_TIMEOUT_SECONDS,
    ) -> None:
        resolved = browser_path or get_browser_path()
        if not resolved:
            raise RuntimeError("Не найден браузер Edge или Chrome для генерации PDF.")
        self.browser_path: str = resolved
        self.startup_timeout: float = startup_timeout

        self._profile_dir: Path | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self._ws_stack: ExitStack | None = None
        self._ws: ClientConnection | None = None
        self._stderr_lines: deque[str] = deque(maxlen=200)
        self._stderr_thread: threading.Thread | None = None
        self._ws_url: str | None = None
        self._ws_ready = threading.Event()

        self._msg_id: int = 0
        self._buffered_events: deque[dict[str, Any]] = deque()
        self._active_offline_session_id: str | None = None
        self._active_blocked_urls: list[str] = []

    def __enter__(self) -> BrowserCDPSession:
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    @property
    def is_running(self) -> bool:
        return self._ws is not None and self._proc is not None and self._proc.poll() is None

    def _read_stderr_loop(self, stream) -> None:
        try:
            for raw_line in iter(stream.readline, b""):
                line = raw_line.decode("utf-8", errors="replace").rstrip()
                if not line:
                    continue
                self._stderr_lines.append(line)
                if self._ws_url is None:
                    match = _DEVTOOLS_WS_RE.search(line)
                    if match:
                        self._ws_url = match.group(1)
                        self._ws_ready.set()
        except Exception:
            pass
        finally:
            self._ws_ready.set()

    def _format_stderr(self) -> str:
        if not self._stderr_lines:
            return ""
        return "\nstderr браузера:\n" + "\n".join(self._stderr_lines)

    def start(self) -> None:
        """Запускает headless Chromium и подключается к его browser-level CDP WebSocket."""
        if self.is_running:
            return

        self._profile_dir = Path(tempfile.mkdtemp(prefix="md_to_pdf_cdp_profile_"))
        cmd = [
            self.browser_path,
            "--headless=new",
            "--disable-gpu",
            "--remote-debugging-port=0",
            "--allow-file-access-from-files",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-sync",
            "--metrics-recording-only",
            f"--user-data-dir={self._profile_dir}",
            "about:blank",
        ]

        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            assert self._proc.stderr is not None
            self._stderr_thread = threading.Thread(
                target=self._read_stderr_loop,
                args=(self._proc.stderr,),
                daemon=True,
            )
            self._stderr_thread.start()

            self._ws_ready.wait(timeout=self.startup_timeout)
            if not self._ws_url:
                rc = self._proc.poll()
                status_info = f" (код возврата {rc})" if rc is not None else ""
                raise CDPError(
                    f"Не удалось запустить CDP-сессию браузера "
                    f"{os.path.basename(self.browser_path)}{status_info} "
                    f"за {self.startup_timeout} с.{self._format_stderr()}"
                )

            self._ws_stack = ExitStack()
            self._ws = self._ws_stack.enter_context(
                ws_connect(
                    self._ws_url,
                    max_size=None,
                    open_timeout=min(self.startup_timeout, 30.0),
                    close_timeout=5.0,
                )
            )
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        """Закрывает CDP-соединение, завершает процесс браузера и удаляет временный профиль."""
        if self._ws is not None:
            try:
                self._send_raw("Browser.close", {}, session_id=None)
            except Exception:
                pass
            if self._ws_stack is not None:
                try:
                    self._ws_stack.close()
                except Exception:
                    pass
                self._ws_stack = None
            else:
                try:
                    self._ws.close()
                except Exception:
                    pass
            self._ws = None

        if self._proc is not None:
            try:
                self._proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait(timeout=5.0)
            except Exception:
                pass
            finally:
                if self._proc.stderr is not None:
                    try:
                        self._proc.stderr.close()
                    except Exception:
                        pass
            self._proc = None

        if self._profile_dir is not None:
            shutil.rmtree(self._profile_dir, ignore_errors=True)
            self._profile_dir = None

        self._ws_url = None
        self._ws_ready.clear()
        self._buffered_events.clear()

    def _send_raw(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        session_id: str | None = None,
    ) -> int:
        if self._ws is None:
            raise CDPError("CDP-соединение не открыто.")
        self._msg_id += 1
        msg_id = self._msg_id
        payload: dict[str, Any] = {
            "id": msg_id,
            "method": method,
            "params": params or {},
        }
        if session_id is not None:
            payload["sessionId"] = session_id
        self._ws.send(json.dumps(payload))
        return msg_id

    def _handle_event(self, event: dict[str, Any]) -> None:
        method = event.get("method")
        session_id = event.get("sessionId")
        if (
            method == "Fetch.requestPaused"
            and self._active_offline_session_id is not None
            and session_id == self._active_offline_session_id
        ):
            params = event.get("params", {})
            request_id = params.get("requestId")
            url = params.get("request", {}).get("url", "")
            if url:
                self._active_blocked_urls.append(url)
            if request_id:
                try:
                    self._send_raw(
                        "Fetch.failRequest",
                        {"requestId": request_id, "errorReason": "InternetDisconnected"},
                        session_id=session_id,
                    )
                except Exception:
                    pass
            return

        self._buffered_events.append(event)

    def send(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        session_id: str | None = None,
        timeout: float = DEFAULT_RENDER_TIMEOUT_SECONDS,
    ) -> dict[str, Any]:
        """Отправляет CDP-команду и синхронно ждёт ответа по её id."""
        if self._ws is None:
            raise CDPError("CDP-соединение не открыто.")

        msg_id = self._send_raw(method, params, session_id=session_id)
        deadline = time.monotonic() + timeout

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CDPError(
                    f"Превышен таймаут ({timeout} с) ожидания ответа CDP на '{method}'."
                    f"{self._format_stderr()}"
                )
            try:
                raw_msg = self._ws.recv(timeout=remaining)
            except TimeoutError as exc:
                raise CDPError(
                    f"Превышен таймаут ({timeout} с) ожидания ответа CDP на '{method}'."
                    f"{self._format_stderr()}"
                ) from exc

            data = json.loads(raw_msg)
            if data.get("id") == msg_id:
                if "error" in data:
                    err = data["error"]
                    raise CDPError(
                        f"Ошибка CDP при вызове '{method}': "
                        f"{err.get('message', err)} (code={err.get('code')})"
                    )
                return data.get("result", {})

            if "method" in data:
                self._handle_event(data)

    def wait_for_event(
        self,
        method: str,
        *,
        session_id: str,
        timeout: float = DEFAULT_RENDER_TIMEOUT_SECONDS,
    ) -> dict[str, Any]:
        """Ожидает прихода CDP-события method в заданной target-сессии."""
        if self._ws is None:
            raise CDPError("CDP-соединение не открыто.")

        # Сначала проверяем события, уже пришедшие во время предыдущих send()
        for idx, event in enumerate(self._buffered_events):
            if event.get("method") == method and event.get("sessionId") == session_id:
                del self._buffered_events[idx]
                return event.get("params", {})

        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CDPError(
                    f"Превышен таймаут ({timeout} с) ожидания события CDP '{method}'."
                    f"{self._format_stderr()}"
                )
            try:
                raw_msg = self._ws.recv(timeout=remaining)
            except TimeoutError as exc:
                raise CDPError(
                    f"Превышен таймаут ({timeout} с) ожидания события CDP '{method}'."
                    f"{self._format_stderr()}"
                ) from exc

            data = json.loads(raw_msg)
            if "method" not in data:
                continue
            if data.get("method") == method and data.get("sessionId") == session_id:
                return data.get("params", {})
            self._handle_event(data)

    def render_html_to_pdf_report(
        self,
        full_html: str,
        options: PdfRenderOptions | None = None,
    ) -> CDPRenderReport:
        """
        Рендерит автономный HTML в PDF внутри отдельной вкладки текущей CDP-сессии,
        дожидаясь детерминированного хука window.__MD2PDF_READY__.
        """
        if not self.is_running:
            self.start()

        opts = options or PdfRenderOptions()
        deadline = time.monotonic() + opts.timeout

        def remaining_timeout() -> float:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise CDPError(
                    f"Превышен общий таймаут ({opts.timeout} с) генерации PDF через CDP."
                )
            return rem

        with tempfile.TemporaryDirectory(prefix="md_to_pdf_cdp_") as tmp_dir:
            html_file = Path(tmp_dir) / "document.html"
            html_file.write_text(full_html, encoding="utf-8")
            file_uri = path_to_file_uri(html_file)

            created = self.send(
                "Target.createTarget",
                {"url": "about:blank"},
                timeout=remaining_timeout(),
            )
            target_id = created["targetId"]

            session_id: str | None = None
            blocked_urls: list[str] = []
            try:
                attached = self.send(
                    "Target.attachToTarget",
                    {"targetId": target_id, "flatten": True},
                    timeout=remaining_timeout(),
                )
                session_id = attached["sessionId"]

                # Очищаем буфер событий от прошлых вкладок
                self._buffered_events.clear()

                self.send("Page.enable", session_id=session_id, timeout=remaining_timeout())
                self.send("Runtime.enable", session_id=session_id, timeout=remaining_timeout())
                self.send("Network.enable", session_id=session_id, timeout=remaining_timeout())

                if opts.offline:
                    self._active_offline_session_id = session_id
                    self._active_blocked_urls = blocked_urls
                    self.send(
                        "Network.emulateNetworkConditions",
                        {
                            "offline": True,
                            "latency": 0,
                            "downloadThroughput": 0,
                            "uploadThroughput": 0,
                        },
                        session_id=session_id,
                        timeout=remaining_timeout(),
                    )
                    self.send(
                        "Fetch.enable",
                        {
                            "patterns": [
                                {"urlPattern": "http://*"},
                                {"urlPattern": "https://*"},
                            ]
                        },
                        session_id=session_id,
                        timeout=remaining_timeout(),
                    )

                self.send(
                    "Page.navigate",
                    {"url": file_uri},
                    session_id=session_id,
                    timeout=remaining_timeout(),
                )
                self.wait_for_event(
                    "Page.loadEventFired",
                    session_id=session_id,
                    timeout=remaining_timeout(),
                )

                eval_res = self.send(
                    "Runtime.evaluate",
                    {
                        "expression": (
                            "Promise.resolve(window.__MD2PDF_READY__ || { ready: true })"
                        ),
                        "awaitPromise": True,
                        "returnByValue": True,
                    },
                    session_id=session_id,
                    timeout=remaining_timeout(),
                )
                if "exceptionDetails" in eval_res:
                    exc_text = eval_res["exceptionDetails"].get("text", "JavaScript error")
                    exc_obj = eval_res["exceptionDetails"].get("exception", {})
                    exc_desc = exc_obj.get("description") or exc_text
                    raise CDPError(
                        f"Ошибка при ожидании готовности документа (window.__MD2PDF_READY__): "
                        f"{exc_desc}"
                    )
                ready_payload = eval_res.get("result", {}).get("value")
                if not isinstance(ready_payload, dict):
                    ready_payload = {"value": ready_payload}

                print_params: dict[str, Any] = {
                    "printBackground": True,
                    "preferCSSPageSize": True,
                    "displayHeaderFooter": opts.display_header_footer,
                    "generateDocumentOutline": opts.generate_document_outline,
                    "generateTaggedPDF": opts.generate_tagged_pdf,
                }
                if opts.display_header_footer:
                    print_params["headerTemplate"] = build_header_template(
                        opts.header_title,
                        theme=opts.theme,
                    )
                    print_params["footerTemplate"] = build_footer_template(theme=opts.theme)

                pdf_res = self.send(
                    "Page.printToPDF",
                    print_params,
                    session_id=session_id,
                    timeout=remaining_timeout(),
                )
                pdf_bytes = base64.b64decode(pdf_res["data"])

                if opts.title or opts.metadata is not None:
                    pdf_bytes = apply_pdf_metadata_bytes(
                        pdf_bytes,
                        title=opts.title,
                        metadata=opts.metadata,
                        producer="md_to_pdf (Chromium CDP)",
                    )

                return CDPRenderReport(
                    pdf_bytes=pdf_bytes,
                    ready_payload=ready_payload,
                    blocked_network_urls=list(blocked_urls),
                )
            finally:
                self._active_offline_session_id = None
                self._active_blocked_urls = []
                try:
                    self.send(
                        "Target.closeTarget",
                        {"targetId": target_id},
                        timeout=5.0,
                    )
                except Exception:
                    pass

    def render_html_to_pdf_bytes(
        self,
        full_html: str,
        options: PdfRenderOptions | None = None,
    ) -> bytes:
        """Удобная обёртка, возвращающая только байты готового PDF."""
        return self.render_html_to_pdf_report(full_html, options=options).pdf_bytes


def render_html_to_pdf_cdp(
    full_html: str,
    output_pdf_path: str | os.PathLike[str],
    *,
    browser_path: str | None = None,
    options: PdfRenderOptions | None = None,
    session: BrowserCDPSession | None = None,
) -> tuple[str, CDPRenderReport]:
    """
    Рендерит HTML в PDF через Chromium CDP и атомарно записывает результат на диск.
    При передаче существующей BrowserCDPSession переиспользует уже запущенный браузер.
    """
    output_pdf = Path(output_pdf_path).resolve()
    if _is_file_locked(output_pdf):
        raise PermissionError(
            f"Не удалось записать PDF '{output_pdf}': файл заблокирован "
            "(вероятно, открыт в другой программе, например в PDF-просмотрщике или браузере). "
            "Закройте файл и повторите попытку."
        )

    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    if session is not None:
        used_browser = session.browser_path
        print(f"Запуск CDP-рендерера (сессия): {os.path.basename(used_browser)}...")
        report = session.render_html_to_pdf_report(full_html, options=options)
    else:
        with BrowserCDPSession(browser_path=browser_path) as own_session:
            used_browser = own_session.browser_path
            print(f"Запуск CDP-рендерера: {os.path.basename(used_browser)}...")
            report = own_session.render_html_to_pdf_report(full_html, options=options)

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=output_pdf.parent,
            prefix=f".{output_pdf.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_file.write(report.pdf_bytes)
            tmp_path = Path(tmp_file.name)
        os.replace(tmp_path, output_pdf)
    except PermissionError as exc:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise PermissionError(
            f"Не удалось записать PDF '{output_pdf}': файл заблокирован "
            "(вероятно, открыт в другой программе). Закройте файл и повторите попытку."
        ) from exc
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise

    print(f"Успешно экспортировано в PDF (CDP): {output_pdf}")
    return used_browser, report
