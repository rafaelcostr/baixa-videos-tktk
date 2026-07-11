from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

_TESSERACT_CANDIDATES = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    Path(os.environ.get("TESSERACT_CMD", "")),
)


@lru_cache(maxsize=1)
def configure_tesseract() -> bool:
    """Aponta pytesseract para o binário do Tesseract (Windows WinGet/UB-Mannheim)."""
    try:
        import shutil

        import pytesseract
    except ImportError:
        return False

    which = shutil.which("tesseract")
    if which:
        pytesseract.pytesseract.tesseract_cmd = which
        return True

    for candidate in _TESSERACT_CANDIDATES:
        if candidate and candidate.exists():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            logger.info("Tesseract configurado: %s", candidate)
            return True

    logger.warning("Tesseract não encontrado — OCR de legendas/react limitado")
    return False
