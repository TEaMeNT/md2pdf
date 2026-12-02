from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import pytest

from md_to_pdf import cli, config
from md_to_pdf.converter import ConversionResult, RenderedDocument
from md_to_pdf.pipeline.frontmatter import DocumentMetadata, parse_yaml_frontmatter
from md_to_pdf.renderers import browser_cli


# ---------------------------------------------------------------------------
# config.py: find_config_file, load_toml_config, YAML pdf:, precedence
# ---------------------------------------------------------------------------


def test_find_config_file_priority_and_missing_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    fake_home = tmp_path / "home"
    home_cfg = fake_home / ".config" / "md2pdf" / "config.toml"
    home_cfg.parent.mkdir(parents=True)
    home_cfg.write_text('theme = "dark"\n', encoding="utf-8")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    doc_dir = tmp_path / "docs"
    doc_dir.mkdir()

    # 1. Только домашний конфиг
    assert config.find_config_file(doc_dir=doc_dir, cwd=cwd_dir) == home_cfg.resolve()

    # 2. cwd/md2pdf.toml перекрывает домашний
    cwd_cfg = cwd_dir / "md2pdf.toml"
    cwd_cfg.write_text('theme = "compact"\n', encoding="utf-8")
    assert config.find_config_file(doc_dir=doc_dir, cwd=cwd_dir) == cwd_cfg.resolve()

    # 3. doc_dir/md2pdf.toml перекрывает cwd
    doc_cfg = doc_dir / "md2pdf.toml"
    doc_cfg.write_text('theme = "academic"\n', encoding="utf-8")
    assert config.find_config_file(doc_dir=doc_dir, cwd=cwd_dir) == doc_cfg.resolve()

    # 4. Явный --config перекрывает всё
    explicit = tmp_path / "custom.toml"
    explicit.write_text('theme = "github"\n', encoding="utf-8")
    assert (
        config.find_config_file(
            doc_dir=doc_dir,
            cwd=cwd_dir,
            explicit_config=explicit,
        )
        == explicit.resolve()
    )

    # 5. Отсутствующий explicit_config вызывает FileNotFoundError
    with pytest.raises(FileNotFoundError):
        config.find_config_file(
            doc_dir=doc_dir,
            cwd=cwd_dir,
            explicit_config=tmp_path / "missing.toml",
        )


def test_load_toml_config_sections_and_relative_paths(tmp_path: Path):
    cfg_dir = tmp_path / "project"
    cfg_dir.mkdir()
    toml_file = cfg_dir / "md2pdf.toml"
    toml_file.write_text(
        """
theme = "academic"
css = "styles/print.css"
offline = true

[md2pdf]
renderer = "cli"
keep_html = true

[pdf]
no_header_footer = true
header_title = true
assets_dir = "vendor/assets"
strict = true

[page]
size = "letter"
landscape = true
margins = "15mm 18mm"

[obsidian]
vault_root = "../vault"
embed_notes = true
toc = true
frontmatter-header = true
""",
        encoding="utf-8",
    )

    loaded = config.load_toml_config(toml_file)

    assert loaded["theme"] == "academic"
    assert loaded["renderer"] == "cli"
    assert loaded["offline"] is True
    assert loaded["keep_html"] is True
    assert loaded["display_header_footer"] is False
    assert loaded["header_title"] is True
    assert loaded["strict"] is True
    assert loaded["page_size"] == "letter"
    assert loaded["landscape"] is True
    assert loaded["margin"] == "15mm 18mm"
    assert loaded["embed_notes"] is True
    assert loaded["auto_toc"] is True
    assert loaded["show_frontmatter_header"] is True

    assert loaded["custom_css_path"] == (cfg_dir / "styles" / "print.css").resolve()
    assert loaded["assets_dir"] == (cfg_dir / "vendor" / "assets").resolve()
    assert loaded["vault_root"] == (cfg_dir.parent / "vault").resolve()


def test_extract_frontmatter_pdf_overrides_and_aliases(tmp_path: Path):
    doc_dir = tmp_path / "notes"
    doc_dir.mkdir()
    md = """---
title: Test Note
pdf:
  theme: compact
  page-size: a5
  orientation: landscape
  margins: 10mm 12mm
  css: custom.css
  toc: true
  frontmatter-header: true
  no_header_footer: true
  vault-root: ../vault
  embed-notes: true
  html-only: true
---
# Heading
"""
    metadata, _ = parse_yaml_frontmatter(md)
    overrides = config.extract_frontmatter_pdf_overrides(metadata.raw, doc_dir=doc_dir)

    assert overrides["theme"] == "compact"
    assert overrides["page_size"] == "a5"
    assert overrides["landscape"] is True
    assert overrides["margin"] == "10mm 12mm"
    assert overrides["custom_css_path"] == (doc_dir / "custom.css").resolve()
    assert overrides["auto_toc"] is True
    assert overrides["show_frontmatter_header"] is True
    assert overrides["display_header_footer"] is False
    assert overrides["vault_root"] == (doc_dir.parent / "vault").resolve()
    assert overrides["embed_notes"] is True
    assert overrides["html_only"] is True


def test_resolve_conversion_config_precedence_and_css_concat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    doc_dir = tmp_path / "docs"
    doc_dir.mkdir()
    doc_path = doc_dir / "guide.md"
    doc_path.write_text("# Guide\n", encoding="utf-8")

    toml_css = doc_dir / "toml.css"
    toml_css.write_text("h1 { color: green; }", encoding="utf-8")
    yaml_css = doc_dir / "yaml.css"
    yaml_css.write_text("body { font-size: 11pt; }", encoding="utf-8")

    (doc_dir / "md2pdf.toml").write_text(
        """
theme = "academic"
renderer = "cli"
css = "toml.css"
custom_css = "p { line-height: 1.5; }"
margin = "25mm"
offline = false
[page]
size = "A4"
""",
        encoding="utf-8",
    )

    frontmatter_raw = {
        "pdf": {
            "theme": "compact",
            "page-size": "letter",
            "css": "yaml.css",
            "toc": True,
        }
    }

    cli_overrides = {
        "theme": "DARK",
        "offline": True,
        "margin": None,  # None не должен затирать TOML margin
        "renderer": None,
    }

    resolved = config.resolve_conversion_config(
        cli_overrides=cli_overrides,
        frontmatter_raw=frontmatter_raw,
        doc_path=doc_path,
        cwd=tmp_path,
    )

    # CLI > YAML > TOML > defaults
    assert resolved.theme == "dark"
    assert resolved.offline is True
    assert resolved.page_size == "Letter"  # YAML перекрыл TOML и нормализовался
    assert resolved.auto_toc is True  # из YAML
    assert resolved.renderer == "cli"  # из TOML (CLI передал None)
    assert resolved.margin == "25mm"  # из TOML (CLI передал None)
    assert resolved.custom_css_path == yaml_css.resolve()
    assert "body { font-size: 11pt; }" in (resolved.custom_css or "")
    assert "p { line-height: 1.5; }" in (resolved.custom_css or "")


def test_resolve_conversion_config_validation_errors(tmp_path: Path):
    with pytest.raises(ValueError, match="рендерер"):
        config.resolve_conversion_config(cli_overrides={"renderer": "wkhtml"}, cwd=tmp_path)

    with pytest.raises(ValueError, match="тема"):
        config.resolve_conversion_config(cli_overrides={"theme": "neon"}, cwd=tmp_path)

    with pytest.raises(ValueError, match="размер страницы"):
        config.resolve_conversion_config(cli_overrides={"page_size": "Tabloid"}, cwd=tmp_path)

    with pytest.raises(FileNotFoundError, match="CSS"):
        config.resolve_conversion_config(
            cli_overrides={"custom_css_path": tmp_path / "nope.css"},
            cwd=tmp_path,
        )


# ---------------------------------------------------------------------------
# browser_cli.py: cross-platform get_browser_path()
# ---------------------------------------------------------------------------


def test_get_browser_path_env_var_file_and_which(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    fake_bin = tmp_path / "my-chromium"
    fake_bin.write_text("", encoding="utf-8")

    # 1. MD2PDF_BROWSER указывает на реальный файл
    monkeypatch.setenv(browser_cli.BROWSER_ENV_VAR, str(fake_bin))
    monkeypatch.setattr(browser_cli.shutil, "which", lambda name: None)
    assert browser_cli.get_browser_path() == str(fake_bin)

    # 2. MD2PDF_BROWSER указывает на команду в PATH
    monkeypatch.setenv(browser_cli.BROWSER_ENV_VAR, "custom-chrome")
    monkeypatch.setattr(
        browser_cli.shutil,
        "which",
        lambda name: "/usr/local/bin/custom-chrome" if name == "custom-chrome" else None,
    )
    assert browser_cli.get_browser_path() == "/usr/local/bin/custom-chrome"


def test_get_browser_path_which_and_platform_paths(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(browser_cli.BROWSER_ENV_VAR, raising=False)

    # 1. Поиск через shutil.which
    monkeypatch.setattr(
        browser_cli.shutil,
        "which",
        lambda name: "/usr/bin/chromium" if name == "chromium" else None,
    )
    assert browser_cli.get_browser_path() == "/usr/bin/chromium"

    # 2. Fallback на стандартные пути для win32, darwin, linux
    monkeypatch.setattr(browser_cli.shutil, "which", lambda name: None)

    monkeypatch.setattr(browser_cli.sys, "platform", "win32")
    win_edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    monkeypatch.setattr(browser_cli.os.path, "isfile", lambda p: p == win_edge)
    assert browser_cli.get_browser_path() == win_edge

    monkeypatch.setattr(browser_cli.sys, "platform", "darwin")
    mac_chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    monkeypatch.setattr(browser_cli.os.path, "isfile", lambda p: p == mac_chrome)
    assert browser_cli.get_browser_path() == mac_chrome

    monkeypatch.setattr(browser_cli.sys, "platform", "linux")
    linux_chrome = "/usr/bin/google-chrome"
    monkeypatch.setattr(browser_cli.os.path, "isfile", lambda p: p == linux_chrome)
    assert browser_cli.get_browser_path() == linux_chrome

    monkeypatch.setattr(browser_cli.os.path, "isfile", lambda p: False)
    assert browser_cli.get_browser_path() is None


# ---------------------------------------------------------------------------
# cli.py: parser, overrides, single-file compat, batch, watch, html/keep/strict
# ---------------------------------------------------------------------------


def test_cli_parser_all_flags_and_omitted_defaults(tmp_path: Path):
    parser = cli.build_parser()

    # Когда флаги не переданы, config-overridable опции имеют значение None
    empty_args = parser.parse_args([])
    assert empty_args.input_md == "theory 5.md"
    assert empty_args.output_pdf is None
    assert cli.build_cli_overrides(empty_args) == {}

    # Когда все флаги переданы
    args = parser.parse_args(
        [
            "note.md",
            "--renderer",
            "cli",
            "--offline",
            "--no-header-footer",
            "--header-title",
            "--assets-dir",
            str(tmp_path / "assets"),
            "--theme",
            "dark",
            "--css",
            str(tmp_path / "style.css"),
            "--page-size",
            "letter",
            "--landscape",
            "--margin",
            "12mm",
            "--toc",
            "--frontmatter-header",
            "--vault-root",
            str(tmp_path / "vault"),
            "--embed-notes",
            "--keep-html",
            "--html-only",
            "--strict",
            "--config",
            str(tmp_path / "cfg.toml"),
            "-r",
            "--out-dir",
            str(tmp_path / "out"),
            "-w",
            "--watch-interval",
            "0.25",
        ]
    )
    overrides = cli.build_cli_overrides(args)
    assert overrides["renderer"] == "cli"
    assert overrides["offline"] is True
    assert overrides["display_header_footer"] is False
    assert overrides["header_title"] is True
    assert overrides["assets_dir"] == tmp_path / "assets"
    assert overrides["theme"] == "dark"
    assert overrides["custom_css_path"] == tmp_path / "style.css"
    assert overrides["page_size"] == "Letter"
    assert overrides["landscape"] is True
    assert overrides["margin"] == "12mm"
    assert overrides["auto_toc"] is True
    assert overrides["show_frontmatter_header"] is True
    assert overrides["vault_root"] == tmp_path / "vault"
    assert overrides["embed_notes"] is True
    assert overrides["keep_html"] is True
    assert overrides["html_only"] is True
    assert overrides["strict"] is True
    assert args.recursive is True
    assert args.watch is True
    assert args.watch_interval == 0.25


def test_cli_single_file_backward_compat_and_keep_html(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    md_file = tmp_path / "theory 5.md"
    md_file.write_text("# Title\nBody", encoding="utf-8")
    out_pdf = tmp_path / "custom.pdf"

    calls: list[tuple[Path, Path, object, object]] = []

    def fake_convert(md_path, output_pdf_path, *, config=None, cdp_session=None):
        calls.append((Path(md_path), Path(output_pdf_path), config, cdp_session))
        out_file = Path(output_pdf_path)
        out_file.write_bytes(b"%PDF-1.4")
        html_content = "<html><body>kept</body></html>"
        if config is not None and config.keep_html:
            out_file.with_suffix(".html").write_text(html_content, encoding="utf-8")
        return ConversionResult(
            input_path=Path(md_path),
            output_path=out_file,
            browser_path="msedge.exe",
            has_mermaid=False,
            html=html_content,
        )

    monkeypatch.setattr(cli, "convert_md_to_pdf", fake_convert)

    rc = cli.main([str(md_file), str(out_pdf), "--keep-html"])
    assert rc == 0
    assert len(calls) == 1
    assert calls[0][0] == md_file.resolve()
    assert calls[0][1] == out_pdf.resolve()
    assert calls[0][2].keep_html is True
    assert calls[0][3] is None
    assert out_pdf.with_suffix(".html").read_text(encoding="utf-8") == "<html><body>kept</body></html>"

    # Проверка запуска без позиционных аргументов (по умолчанию theory 5.md)
    monkeypatch.chdir(tmp_path)
    calls.clear()
    rc_default = cli.main([])
    assert rc_default == 0
    assert len(calls) == 1
    assert calls[0][0] == md_file.resolve()
    assert calls[0][1] == md_file.with_suffix(".pdf").resolve()


def test_cli_batch_directory_recursive_glob_out_dir_and_shared_cdp_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    docs_dir = tmp_path / "docs"
    sub_dir = docs_dir / "nested"
    sub_dir.mkdir(parents=True)
    f1 = docs_dir / "a.md"
    f2 = sub_dir / "b.md"
    f1.write_text("---\npdf:\n  theme: compact\n---\n# A", encoding="utf-8")
    f2.write_text("# B", encoding="utf-8")

    # Без --recursive должен найти только docs/a.md
    non_rec = cli.collect_input_files([str(docs_dir)], recursive=False)
    assert [p for p, _ in non_rec] == [f1.resolve()]

    # С --recursive находит оба файла и сохраняет base_dir = docs_dir
    rec = cli.collect_input_files([str(docs_dir)], recursive=True)
    assert [p for p, _ in rec] == [f1.resolve(), f2.resolve()]
    assert all(base == docs_dir.resolve() for _, base in rec)

    # Glob-паттерн
    globbed = cli.collect_input_files([str(docs_dir / "**" / "*.md")])
    assert [p for p, _ in globbed] == [f1.resolve(), f2.resolve()]

    out_dir = tmp_path / "dist"
    sessions_created: list[object] = []

    class FakeCDPSession:
        def __init__(self):
            self.closed = False
            sessions_created.append(self)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            self.closed = True

    seen_calls: list[tuple[Path, Path, str, object]] = []

    def fake_convert(md_path, output_pdf_path, *, config=None, cdp_session=None):
        seen_calls.append((Path(md_path), Path(output_pdf_path), config.theme, cdp_session))
        return ConversionResult(
            input_path=Path(md_path),
            output_path=Path(output_pdf_path),
            browser_path="msedge.exe",
            has_mermaid=False,
        )

    monkeypatch.setattr(cli, "BrowserCDPSession", FakeCDPSession)
    monkeypatch.setattr(cli, "convert_md_to_pdf", fake_convert)

    rc = cli.main([str(docs_dir), "--recursive", "--out-dir", str(out_dir)])
    captured = capsys.readouterr()
    assert rc == 0
    assert "обработано файлов: 2" in captured.out
    assert "с предупреждениями: 0" in captured.out
    assert len(sessions_created) == 1
    session = sessions_created[0]
    assert session.closed is True

    assert len(seen_calls) == 2
    assert seen_calls[0] == (f1.resolve(), (out_dir / "a.pdf").resolve(), "compact", session)
    assert seen_calls[1] == (f2.resolve(), (out_dir / "nested" / "b.pdf").resolve(), "github", session)


def test_cli_html_only_skips_browser(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    md_file = tmp_path / "doc.md"
    md_file.write_text("# Hello", encoding="utf-8")

    monkeypatch.setattr(
        cli,
        "BrowserCDPSession",
        lambda *a, **kw: pytest.fail("BrowserCDPSession не должна создаваться в режиме --html-only"),
    )
    monkeypatch.setattr(
        cli,
        "convert_md_to_pdf",
        lambda *a, **kw: pytest.fail("convert_md_to_pdf не должна вызываться в режиме --html-only"),
    )

    rendered_configs: list[object] = []

    def fake_render(path, *, config=None):
        rendered_configs.append(config)
        return RenderedDocument(
            html="<html><body><h1>Hello</h1></body></html>",
            has_mermaid=False,
            has_math=False,
            title="Hello",
            metadata=DocumentMetadata(),
            warnings=[],
        )

    monkeypatch.setattr(cli, "render_markdown_document", fake_render)

    rc = cli.main([str(md_file), "--html-only"])
    assert rc == 0
    assert len(rendered_configs) == 1
    assert rendered_configs[0].html_only is True
    assert md_file.with_suffix(".html").read_text(encoding="utf-8") == (
        "<html><body><h1>Hello</h1></body></html>"
    )


def test_cli_strict_returns_nonzero_and_reports_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    md_a = tmp_path / "a.md"
    md_b = tmp_path / "b.md"
    md_a.write_text("# A", encoding="utf-8")
    md_b.write_text("# B", encoding="utf-8")

    def fake_render(path, *, config=None):
        warnings = ["Предупреждение: картинка missing.png не найдена"] if Path(path) == md_a.resolve() else []
        return RenderedDocument(
            html="<html></html>",
            has_mermaid=False,
            has_math=False,
            title="Doc",
            warnings=warnings,
        )

    monkeypatch.setattr(cli, "render_markdown_document", fake_render)

    rc = cli.main([str(md_a), str(md_b), "--html-only", "--strict"])
    captured = capsys.readouterr()

    assert rc == 2
    assert "missing.png" in captured.err
    assert "обработано файлов: 2" in captured.out
    assert "с предупреждениями: 1" in captured.out


def test_cli_watch_polls_reuses_session_handles_errors_and_interrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    md_file = tmp_path / "watch_me.md"
    css_file = tmp_path / "watch.css"
    css_file.write_text("body { color: black; }", encoding="utf-8")
    md_file.write_text("# v1", encoding="utf-8")

    sessions: list[object] = []

    class FakeCDPSession:
        def __init__(self):
            self.closed = False
            sessions.append(self)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            self.closed = True

    attempts = {"count": 0}
    seen_sessions: list[object] = []

    def fake_convert(md_path, output_pdf_path, *, config=None, cdp_session=None):
        attempts["count"] += 1
        seen_sessions.append(cdp_session)
        if attempts["count"] == 2:
            raise RuntimeError("transient error")
        return ConversionResult(
            input_path=Path(md_path),
            output_path=Path(output_pdf_path),
            browser_path="msedge.exe",
            has_mermaid=False,
        )

    sleep_calls = {"n": 0}

    def fake_sleep(interval: float) -> None:
        sleep_calls["n"] += 1
        if sleep_calls["n"] == 1:
            # Изменение md-файла запускает 2-ю попытку (падает с transient error, не роняя цикл)
            md_file.write_text("# v2 updated content", encoding="utf-8")
        elif sleep_calls["n"] == 2:
            # Изменение CSS-файла запускает 3-ю попытку (успешную)
            css_file.write_text("body { color: navy; font-size: 12pt; }", encoding="utf-8")
        else:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "BrowserCDPSession", FakeCDPSession)
    monkeypatch.setattr(cli, "convert_md_to_pdf", fake_convert)
    monkeypatch.setattr(cli.time, "sleep", fake_sleep)

    rc = cli.main([str(md_file), "--css", str(css_file), "--watch", "--watch-interval", "0.1"])
    captured = capsys.readouterr()

    assert rc == 0
    assert attempts["count"] == 3
    assert len(sessions) == 1
    assert sessions[0].closed is True
    assert all(s is sessions[0] for s in seen_sessions)
    assert "transient error" in captured.err
