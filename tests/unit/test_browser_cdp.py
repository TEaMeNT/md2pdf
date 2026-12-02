from __future__ import annotations

from collections import deque
import io
import json
from pathlib import Path
from pypdf import PdfReader, PdfWriter
import pytest

from md_to_pdf import cli
from md_to_pdf.pipeline.frontmatter import DocumentMetadata
from md_to_pdf.renderers import browser_cdp
from md_to_pdf.renderers.pdf_postprocess import (
    apply_pdf_metadata_bytes,
    build_pdf_metadata_dict,
)


def _make_sample_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    parent = writer.add_outline_item(title="Раздел 1", page_number=0)
    writer.add_outline_item(title="Подраздел 1.1", page_number=0, parent=parent)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_header_and_footer_templates():
    assert browser_cdp.build_header_template(None) == "<span></span>"
    assert browser_cdp.build_header_template("   ") == "<span></span>"

    header = browser_cdp.build_header_template('Отчёт <2026> & "тест"')
    assert "Отчёт &lt;2026&gt; &amp; &quot;тест&quot;" in header

    long_title = "Очень длинный заголовок документа " * 5
    truncated = browser_cdp.build_header_template(long_title)
    assert "…" in truncated

    footer = browser_cdp.build_footer_template()
    assert 'class="pageNumber"' in footer
    assert 'class="totalPages"' in footer


def test_apply_pdf_metadata_preserves_outline_and_sets_fields():
    raw_pdf = _make_sample_pdf_bytes()
    meta = DocumentMetadata(
        title="YAML Title",
        author="Иван Иванов",
        subject="Краткое описание",
        keywords=["rag", "mcp"],
    )

    updated = apply_pdf_metadata_bytes(
        raw_pdf,
        title="Итоговый заголовок",
        metadata=meta,
        producer="md_to_pdf (test)",
    )
    reader = PdfReader(io.BytesIO(updated))

    assert reader.metadata["/Title"] == "Итоговый заголовок"
    assert reader.metadata["/Author"] == "Иван Иванов"
    assert reader.metadata["/Subject"] == "Краткое описание"
    assert reader.metadata["/Keywords"] == "rag, mcp"
    assert reader.metadata["/Creator"] == "md_to_pdf"
    assert reader.metadata["/Producer"] == "md_to_pdf (test)"
    assert len(reader.outline) == 2
    assert reader.outline[0].title == "Раздел 1"
    assert reader.outline[1][0].title == "Подраздел 1.1"


def test_build_pdf_metadata_dict_falls_back_to_yaml_title():
    meta = DocumentMetadata(title="Из YAML")
    info = build_pdf_metadata_dict(metadata=meta)
    assert info["/Title"] == "Из YAML"


class _FakeWebSocket:
    """Минимальная заглушка синхронного WebSocket для юнит-теста протокола CDP."""

    def __init__(self, responses: list[dict]):
        self.sent: list[dict] = []
        self._incoming: deque[dict] = deque(responses)
        self.closed = False

    def send(self, text: str) -> None:
        self.sent.append(json.loads(text))

    def recv(self, timeout: float | None = None) -> str:
        if not self._incoming:
            raise TimeoutError("no more messages")
        return json.dumps(self._incoming.popleft())

    def close(self) -> None:
        self.closed = True


def test_cdp_session_buffers_events_and_fails_offline_fetch_requests():
    fake_ws = _FakeWebSocket(
        [
            # Внешний запрос перехвачен Fetch до прихода ответа на send()
            {
                "method": "Fetch.requestPaused",
                "sessionId": "S1",
                "params": {
                    "requestId": "req-1",
                    "request": {"url": "https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"},
                },
            },
            # Событие loadEventFired пришло раньше ответа на Page.navigate
            {
                "method": "Page.loadEventFired",
                "sessionId": "S1",
                "params": {"timestamp": 123.4},
            },
            # Ответ на команду id=1
            {"id": 1, "result": {"frameId": "F1"}},
        ]
    )

    session = browser_cdp.BrowserCDPSession(browser_path="msedge.exe")
    session._ws = fake_ws  # type: ignore[assignment]
    session._active_offline_session_id = "S1"
    blocked: list[str] = []
    session._active_blocked_urls = blocked

    res = session.send("Page.navigate", {"url": "file:///doc.html"}, session_id="S1", timeout=5.0)
    assert res == {"frameId": "F1"}
    assert blocked == ["https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"]
    # Проверяем, что была отправлена команда Fetch.failRequest
    fail_cmds = [m for m in fake_ws.sent if m["method"] == "Fetch.failRequest"]
    assert len(fail_cmds) == 1
    assert fail_cmds[0]["params"] == {"requestId": "req-1", "errorReason": "InternetDisconnected"}

    # Забуферизованное событие Page.loadEventFired немедленно возвращается из wait_for_event
    evt = session.wait_for_event("Page.loadEventFired", session_id="S1", timeout=1.0)
    assert evt == {"timestamp": 123.4}


def test_render_html_to_pdf_cdp_detects_locked_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    out_pdf = tmp_path / "locked.pdf"
    out_pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(browser_cdp, "_is_file_locked", lambda _p: True)

    with pytest.raises(PermissionError, match="файл заблокирован"):
        browser_cdp.render_html_to_pdf_cdp(
            "<html></html>",
            out_pdf,
            browser_path="msedge.exe",
        )


def test_cli_flags_and_download_assets_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    parser = cli.build_parser()
    args = parser.parse_args(
        [
            "doc.md",
            "out.pdf",
            "--renderer",
            "cli",
            "--offline",
            "--no-header-footer",
            "--header-title",
            "--assets-dir",
            str(tmp_path),
        ]
    )
    assert args.input_md == "doc.md"
    assert args.output_pdf == "out.pdf"
    assert args.renderer == "cli"
    assert args.offline is True
    assert args.no_header_footer is True
    assert args.header_title is True
    assert args.assets_dir == str(tmp_path)

    downloaded_called: list[str | None] = []
    monkeypatch.setattr(
        cli,
        "download_all_assets",
        lambda assets_dir=None: downloaded_called.append(assets_dir) or {"mathjax": tmp_path / "mj.js"},
    )
    monkeypatch.setattr(
        cli,
        "convert_md_to_pdf",
        lambda *a, **kw: pytest.fail("convert_md_to_pdf не должна вызываться при --download-assets"),
    )

    rc = cli.main(["--download-assets", "--assets-dir", str(tmp_path)])
    assert rc == 0
    assert downloaded_called == [str(tmp_path)]
