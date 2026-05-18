from __future__ import annotations

from io import BytesIO


def extract_pdf_text(pdf_bytes: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("pypdf not installed") from exc

    reader = PdfReader(BytesIO(pdf_bytes))
    texts: list[str] = []
    for page in reader.pages[:20]:
        try:
            texts.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n".join(texts).strip()
