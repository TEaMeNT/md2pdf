from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import tempfile
import urllib.error
import urllib.request

ASSETS_ENV_VAR = "MD2PDF_ASSETS_DIR"
DEFAULT_DOWNLOAD_TIMEOUT_SECONDS: float = 60.0


@dataclass(frozen=True)
class AssetSpec:
    """Описание внешнего JS-ассета с зафиксированной версией и SHA-256."""

    name: str
    version: str
    filename: str
    url: str
    sha256: str


ASSETS: dict[str, AssetSpec] = {
    "mathjax": AssetSpec(
        name="mathjax",
        version="3.2.2",
        filename="tex-svg.js",
        url="https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-svg.js",
        sha256="d4295dc33744836935c1399feece5159577b34c5c8ffb9f1c6324cd82e03a882",
    ),
    "mermaid": AssetSpec(
        name="mermaid",
        version="11.17.2",
        filename="mermaid.min.js",
        url="https://cdn.jsdelivr.net/npm/mermaid@11.17.2/dist/mermaid.min.js",
        sha256="581ed7d74bd9048d0e3a91363927d72ef22942d7722546b27f7cc29e35390eb8",
    ),
}


class AssetError(RuntimeError):
    """Базовая ошибка менеджера офлайн-ассетов."""


class AssetNotFoundError(AssetError):
    """Ассет отсутствует в локальном кеше при работе в офлайн-режиме."""


class AssetIntegrityError(AssetError):
    """Контрольная сумма SHA-256 ассета не совпадает с ожидаемой."""


def get_asset_spec(name: str) -> AssetSpec:
    """Возвращает спецификацию ассета по имени ('mathjax' или 'mermaid')."""
    if name not in ASSETS:
        known = ", ".join(sorted(ASSETS))
        raise ValueError(f"Неизвестный ассет '{name}'. Доступные: {known}.")
    return ASSETS[name]


def get_assets_dir(assets_dir: str | os.PathLike[str] | None = None) -> Path:
    """Возвращает директорию локального кеша ассетов."""
    if assets_dir is not None:
        return Path(assets_dir).expanduser().resolve()
    env_dir = os.environ.get(ASSETS_ENV_VAR, "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".cache" / "md2pdf" / "assets").resolve()


def get_asset_path(
    name: str,
    *,
    assets_dir: str | os.PathLike[str] | None = None,
) -> Path:
    """Возвращает ожидаемый путь к файлу ассета в локальном кеше."""
    spec = get_asset_spec(name)
    return get_assets_dir(assets_dir) / spec.name / spec.version / spec.filename


def compute_sha256(path: Path) -> str:
    """Вычисляет SHA-256 hex-дайджест локального файла."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_asset_valid(name: str, path: Path) -> bool:
    """Проверяет, что файл существует и его SHA-256 совпадает с эталонным."""
    spec = get_asset_spec(name)
    if not path.is_file():
        return False
    return compute_sha256(path) == spec.sha256


def _download_bytes(url: str, *, timeout: float) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "md_to_pdf/0.1"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def ensure_asset(
    name: str,
    *,
    offline: bool = False,
    assets_dir: str | os.PathLike[str] | None = None,
    force: bool = False,
    timeout: float = DEFAULT_DOWNLOAD_TIMEOUT_SECONDS,
) -> Path:
    """
    Гарантирует наличие валидного (проверенного по SHA-256) локального ассета.

    Если файл уже есть в кеше и контрольная сумма совпадает, сеть не используется.
    В режиме offline=True при отсутствии или повреждении файла выбрасывается исключение.
    """
    spec = get_asset_spec(name)
    target = get_asset_path(name, assets_dir=assets_dir)

    if not force and target.is_file():
        actual_hash = compute_sha256(target)
        if actual_hash == spec.sha256:
            return target
        if offline:
            raise AssetIntegrityError(
                f"Локальный ассет '{spec.name}@{spec.version}' повреждён ({target}): "
                f"ожидался SHA-256 {spec.sha256}, получен {actual_hash}. "
                f"Выполните `md2pdf --download-assets` при наличии сети."
            )

    if offline:
        raise AssetNotFoundError(
            f"Офлайн-ассет '{spec.name}@{spec.version}' не найден в локальном кеше: {target}. "
            f"Загрузите ассеты заранее командой `md2pdf --download-assets` "
            f"или укажите директорию кеша через переменную окружения {ASSETS_ENV_VAR}."
        )

    print(f"Загрузка ассета {spec.name}@{spec.version} -> {target} ...")
    try:
        data = _download_bytes(spec.url, timeout=timeout)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AssetError(
            f"Не удалось скачать ассет '{spec.name}@{spec.version}' по адресу {spec.url}: {exc}. "
            f"Проверьте подключение к сети или заранее поместите файл в {target}."
        ) from exc

    actual_hash = hashlib.sha256(data).hexdigest()
    if actual_hash != spec.sha256:
        raise AssetIntegrityError(
            f"Контрольная сумма скачанного ассета '{spec.name}@{spec.version}' не совпадает: "
            f"ожидался SHA-256 {spec.sha256}, получен {actual_hash}."
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target.parent,
            prefix=f".{spec.filename}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_file.write(data)
            tmp_path = Path(tmp_file.name)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise

    return target


def download_all_assets(
    *,
    assets_dir: str | os.PathLike[str] | None = None,
    force: bool = False,
    timeout: float = DEFAULT_DOWNLOAD_TIMEOUT_SECONDS,
) -> dict[str, Path]:
    """Скачивает и проверяет все зафиксированные офлайн-ассеты."""
    return {
        name: ensure_asset(
            name,
            offline=False,
            assets_dir=assets_dir,
            force=force,
            timeout=timeout,
        )
        for name in ASSETS
    }


def asset_to_file_uri(path: str | os.PathLike[str]) -> str:
    """Преобразует путь локального ассета в корректный file:/// URI."""
    return Path(path).resolve().as_uri()
