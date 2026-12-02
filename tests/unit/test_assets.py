from __future__ import annotations

import hashlib
from pathlib import Path
import pytest

from md_to_pdf import assets


def _make_spec(name: str, payload: bytes) -> assets.AssetSpec:
    return assets.AssetSpec(
        name=name,
        version="1.0.0",
        filename=f"{name}.js",
        url=f"https://example.test/{name}.js",
        sha256=hashlib.sha256(payload).hexdigest(),
    )


def test_get_assets_dir_priority(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    env_dir = tmp_path / "env_cache"
    explicit_dir = tmp_path / "explicit_cache"

    monkeypatch.setenv(assets.ASSETS_ENV_VAR, str(env_dir))
    assert assets.get_assets_dir() == env_dir.resolve()
    assert assets.get_assets_dir(explicit_dir) == explicit_dir.resolve()

    monkeypatch.delenv(assets.ASSETS_ENV_VAR, raising=False)
    default_dir = assets.get_assets_dir()
    assert default_dir.name == "assets"
    assert default_dir.parent.name == "md2pdf"


def test_ensure_asset_downloads_verifies_and_uses_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    payload = b"console.log('mathjax-ok');"
    spec = _make_spec("mathjax", payload)
    monkeypatch.setitem(assets.ASSETS, "mathjax", spec)

    calls: list[str] = []

    def fake_download(url: str, *, timeout: float) -> bytes:
        calls.append(url)
        return payload

    monkeypatch.setattr(assets, "_download_bytes", fake_download)

    path1 = assets.ensure_asset("mathjax", assets_dir=tmp_path)
    assert path1.is_file()
    assert path1.read_bytes() == payload
    assert calls == [spec.url]

    # Повторный вызов (включая строгий offline=True) берёт из кеша без обращения к сети
    path2 = assets.ensure_asset("mathjax", offline=True, assets_dir=tmp_path)
    assert path2 == path1
    assert calls == [spec.url]


def test_ensure_asset_offline_missing_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    spec = _make_spec("mermaid", b"mermaid")
    monkeypatch.setitem(assets.ASSETS, "mermaid", spec)

    with pytest.raises(assets.AssetNotFoundError, match="--download-assets"):
        assets.ensure_asset("mermaid", offline=True, assets_dir=tmp_path)


def test_ensure_asset_offline_corrupted_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    spec = _make_spec("mathjax", b"valid-data")
    monkeypatch.setitem(assets.ASSETS, "mathjax", spec)

    target = assets.get_asset_path("mathjax", assets_dir=tmp_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"corrupted-data")

    with pytest.raises(assets.AssetIntegrityError, match="повреждён"):
        assets.ensure_asset("mathjax", offline=True, assets_dir=tmp_path)


def test_ensure_asset_rejects_bad_download_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    spec = _make_spec("mathjax", b"expected-bytes")
    monkeypatch.setitem(assets.ASSETS, "mathjax", spec)
    monkeypatch.setattr(assets, "_download_bytes", lambda url, timeout: b"tampered-bytes")

    with pytest.raises(assets.AssetIntegrityError, match="Контрольная сумма"):
        assets.ensure_asset("mathjax", assets_dir=tmp_path)

    assert not assets.get_asset_path("mathjax", assets_dir=tmp_path).exists()


def test_ensure_asset_heals_corrupted_cache_when_online(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    payload = b"clean-bytes"
    spec = _make_spec("mermaid", payload)
    monkeypatch.setitem(assets.ASSETS, "mermaid", spec)

    target = assets.get_asset_path("mermaid", assets_dir=tmp_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"broken-bytes")

    monkeypatch.setattr(assets, "_download_bytes", lambda url, timeout: payload)

    healed = assets.ensure_asset("mermaid", offline=False, assets_dir=tmp_path)
    assert healed.read_bytes() == payload


def test_download_all_assets_and_unknown_asset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    mj_payload = b"mj"
    mm_payload = b"mm"
    monkeypatch.setitem(assets.ASSETS, "mathjax", _make_spec("mathjax", mj_payload))
    monkeypatch.setitem(assets.ASSETS, "mermaid", _make_spec("mermaid", mm_payload))
    monkeypatch.setattr(
        assets,
        "_download_bytes",
        lambda url, timeout: mj_payload if "mathjax" in url else mm_payload,
    )

    result = assets.download_all_assets(assets_dir=tmp_path)
    assert set(result.keys()) == {"mathjax", "mermaid"}
    assert result["mathjax"].read_bytes() == mj_payload
    assert result["mermaid"].read_bytes() == mm_payload

    with pytest.raises(ValueError, match="Неизвестный ассет"):
        assets.get_asset_spec("unknown_lib")
