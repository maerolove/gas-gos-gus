# GRACE-MARKUP: v21.0
# MODULE: engines
# PURPOSE: Адаптеры локальных движков: PDF-текст, OCR, транскрибация.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: io, shutil, typing, pypdf, PIL, pytesseract, faster_whisper

"""Адаптеры локальных движков: PDF-текст, OCR, транскрибация.

Принцип: если движка нет — честный 501, а не тихая подмена.
"""
from __future__ import annotations

import io
import shutil
from typing import Optional


class EngineMissing(RuntimeError):
    pass


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()


def ocr_image(data: bytes) -> str:
    if shutil.which("tesseract") is None:
        raise EngineMissing("tesseract не установлен: OCR изображений недоступен (PDF-текст работает)")
    from PIL import Image
    import pytesseract

    img = Image.open(io.BytesIO(data))
    return pytesseract.image_to_string(img, lang="rus+eng").strip()


def transcribe(data: bytes, lang: str = "ru") -> str:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise EngineMissing(
            "faster-whisper не установлен: транскрибация недоступна. "
            "Установите faster-whisper + ffmpeg или подключите внешний движок."
        ) from exc
    model = WhisperModel("small", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(io.BytesIO(data), language=lang)
    return " ".join(seg.text.strip() for seg in segments).strip()


def detect_kind(filename: str, content_type: Optional[str]) -> str:
    name = (filename or "").lower()
    if name.endswith(".pdf") or (content_type or "") == "application/pdf":
        return "pdf"
    if name.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")):
        return "image"
    if name.endswith((".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac")):
        return "audio"
    return "text"
