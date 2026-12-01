from pathlib import Path
import subprocess
import pytest

from md_to_pdf.renderers import browser_cli


def test_path_to_file_uri_encodes_special_characters(tmp_path: Path):
    special_dir = tmp_path / "dir #1 %20 test"
    special_dir.mkdir()
    html_file = special_dir / "файл #2.html"
    html_file.write_text("<p>ok</p>", encoding="utf-8")

    uri = browser_cli.path_to_file_uri(html_file)

    assert uri.startswith("file:///")
    assert "%23" in uri
    assert "%25" in uri
    assert "%20" in uri
    assert "#" not in uri
    assert " " not in uri


def test_render_html_to_pdf_uses_temp_dir_and_file_uri(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    out_dir = tmp_path / "out #1"
    out_dir.mkdir()
    out_pdf = out_dir / "result.pdf"
    captured: dict = {}

    def fake_run(cmd, *, check, stdout, stderr, timeout):
        captured["cmd"] = cmd
        captured["timeout"] = timeout
        # Временный HTML лежит в системной TemporaryDirectory, а не рядом с целевым PDF
        file_url = cmd[-1]
        assert file_url.startswith("file:///")
        assert str(out_dir).replace("\\", "/") not in file_url
        out_pdf.write_bytes(b"%PDF-1.4 fake")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(browser_cli.subprocess, "run", fake_run)

    browser = browser_cli.render_html_to_pdf(
        "<html><body>ok</body></html>",
        out_pdf,
        has_mermaid=False,
        browser_path="msedge.exe",
        timeout=45.0,
    )

    assert browser == "msedge.exe"
    assert captured["timeout"] == 45.0
    assert list(out_dir.glob("*_temp_export.html")) == []


def test_render_html_to_pdf_raises_diagnostic_error_with_stderr_and_lock_hint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    out_pdf = tmp_path / "locked.pdf"

    def fake_run(cmd, *, check, stdout, stderr, timeout):
        raise subprocess.CalledProcessError(
            returncode=1,
            cmd=cmd,
            output=b"",
            stderr=b"ERROR: Failed to save PDF: Permission denied",
        )

    monkeypatch.setattr(browser_cli.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError) as exc_info:
        browser_cli.render_html_to_pdf(
            "<html></html>",
            out_pdf,
            has_mermaid=False,
            browser_path="msedge.exe",
        )

    msg = str(exc_info.value)
    assert "Permission denied" in msg
    assert "открыт в другой программе" in msg


def test_render_html_to_pdf_raises_on_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    out_pdf = tmp_path / "slow.pdf"

    def fake_run(cmd, *, check, stdout, stderr, timeout):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout, stderr=b"hung renderer")

    monkeypatch.setattr(browser_cli.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError) as exc_info:
        browser_cli.render_html_to_pdf(
            "<html></html>",
            out_pdf,
            has_mermaid=False,
            browser_path="msedge.exe",
            timeout=5.0,
        )

    msg = str(exc_info.value)
    assert "таймаут" in msg.lower()
    assert "hung renderer" in msg


def test_render_html_to_pdf_detects_prelocked_target_pdf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    out_pdf = tmp_path / "open_in_viewer.pdf"
    out_pdf.write_bytes(b"%PDF-1.4")

    monkeypatch.setattr(browser_cli, "_is_file_locked", lambda _p: True)

    with pytest.raises(PermissionError, match="файл заблокирован"):
        browser_cli.render_html_to_pdf(
            "<html></html>",
            out_pdf,
            has_mermaid=False,
            browser_path="msedge.exe",
        )
