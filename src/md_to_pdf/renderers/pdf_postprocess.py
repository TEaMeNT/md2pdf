from __future__ import annotations

import io
import os
from pathlib import Path
import tempfile

from pypdf import PdfReader, PdfWriter

from md_to_pdf.pipeline.frontmatter import DocumentMetadata


def build_pdf_metadata_dict(
    *,
    title: str | None = None,
    metadata: DocumentMetadata | None = None,
    creator: str = "md_to_pdf",
    producer: str = "md_to_pdf (Chromium CDP)",
) -> dict[str, str]:
    """Формирует словарь стандартных PDF Info-метаданных (/Title, /Author, /Subject, /Keywords)."""
    info: dict[str, str] = {}

    effective_title = (title or "").strip()
    if not effective_title and metadata and metadata.title:
        effective_title = metadata.title.strip()
    if effective_title:
        info["/Title"] = effective_title

    if metadata is not None:
        if metadata.author:
            info["/Author"] = metadata.author.strip()
        if metadata.subject:
            info["/Subject"] = metadata.subject.strip()
        if metadata.keywords:
            info["/Keywords"] = ", ".join(metadata.keywords)

    if creator:
        info["/Creator"] = creator
    if producer:
        info["/Producer"] = producer

    return info


def apply_pdf_metadata_bytes(
    pdf_bytes: bytes,
    *,
    title: str | None = None,
    metadata: DocumentMetadata | None = None,
    creator: str = "md_to_pdf",
    producer: str = "md_to_pdf (Chromium CDP)",
) -> bytes:
    """
    Записывает PDF-метаданные в бинарное содержимое PDF, сохраняя страницы,
    внутренние ссылки-аннотации и дерево закладок (Outline).
    """
    info = build_pdf_metadata_dict(
        title=title,
        metadata=metadata,
        creator=creator,
        producer=producer,
    )
    if not info:
        return pdf_bytes

    reader = PdfReader(io.BytesIO(pdf_bytes))
    writer = PdfWriter(clone_from=reader)
    writer.add_metadata(info)

    out_buf = io.BytesIO()
    writer.write(out_buf)
    return out_buf.getvalue()


def apply_pdf_metadata_file(
    pdf_path: str | os.PathLike[str],
    *,
    title: str | None = None,
    metadata: DocumentMetadata | None = None,
    creator: str = "md_to_pdf",
    producer: str = "md_to_pdf (Chromium)",
) -> None:
    """Атомарно обновляет метаданные существующего PDF-файла на диске."""
    target = Path(pdf_path).resolve()
    raw_bytes = target.read_bytes()
    updated_bytes = apply_pdf_metadata_bytes(
        raw_bytes,
        title=title,
        metadata=metadata,
        creator=creator,
        producer=producer,
    )

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_file.write(updated_bytes)
            tmp_path = Path(tmp_file.name)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
