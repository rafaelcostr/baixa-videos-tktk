from __future__ import annotations

import logging
import re
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

REACT_PATTERNS = [
    r"\breact(?:ion|ing|s)?\b",
    r"\breagin?d[oa]\b",
    r"\brea[cç][aã]o\b",
    r"\bmy face\b",
    r"\bwatching\b",
    r"\bwatched\b",
    r"\bpov\b.+\breact",
    r"\breacting to\b",
    r"\breagindo a\b",
    r"\bface\s*cam\b",
    r"\bfacecam\b",
    r"\breaction video\b",
    r"\bexplains? the whole story\b",
    r"\bwhole storyline\b",
    r"\bstoryline\b",
    r"\bplayed backwards\b",
    r"\btrailer backwards\b",
    r"\bbackwards explains\b",
    r"\bi (can'?t|cannot) believe\b",
    r"\bmy reaction\b",
    r"\breact video\b",
    r"\blive react\b",
    r"\bstreamer react\b",
    r"\bheadset\b.+\b(gta|trailer|gameplay)\b",
    r"\b(gta|trailer).+\b(react|reaction|watching)\b",
]

_COMPILED = [re.compile(p, re.I) for p in REACT_PATTERNS]
_OCR_REACT = re.compile(
    r"\b(react(?:ion|ing|s)?|reagindo|rea[cç][aã]o|facecam|face\s*cam|watching)\b",
    re.I,
)

# Pessoa grande / split-screen (facecam em cima ou embaixo).
MIN_PERSON_AREA = 0.08
MIN_PERSON_AREA_ANYWHERE = 0.15
MIN_PERSON_AREA_HALF = 0.04
CENTER_X_MIN = 0.10
CENTER_X_MAX = 0.90


def text_looks_like_react(info: dict | None) -> bool:
    if not info:
        return False
    parts = [
        info.get("title"),
        info.get("description"),
        info.get("fulltitle"),
        " ".join(info.get("tags") or []) if isinstance(info.get("tags"), list) else info.get("tags"),
    ]
    blob = " ".join(str(p) for p in parts if p)
    if not blob:
        return False
    return any(pattern.search(blob) for pattern in _COMPILED)


def _ocr_frame_text(frame_path: Path) -> str:
    try:
        import pytesseract
        from PIL import Image

        from app.services.tesseract_utils import configure_tesseract

        if not configure_tesseract():
            return ""
        with Image.open(frame_path) as image:
            return (pytesseract.image_to_string(image, lang="eng+por") or "").strip()
    except Exception as exc:
        logger.debug("OCR react falhou: %s", exc)
        return ""


def _frame_has_react_ocr(frame_path: Path) -> bool:
    text = _ocr_frame_text(frame_path)
    return bool(text and _OCR_REACT.search(text))


def _split_screen_heuristic(frame_path: Path) -> bool:
    """Detecta corte horizontal forte no meio (layout típico de react)."""
    try:
        import statistics

        from PIL import Image, ImageFilter, ImageOps

        with Image.open(frame_path) as image:
            gray = ImageOps.grayscale(image.resize((240, 360)))
        edges = gray.filter(ImageFilter.FIND_EDGES)
        pixels = list(edges.getdata())
        w, h = edges.size
        row_scores: list[float] = []
        for y in range(h):
            row = pixels[y * w : (y + 1) * w]
            row_scores.append(sum(row) / max(1, len(row)))
        mid_start = int(h * 0.35)
        mid_end = int(h * 0.70)
        mid = row_scores[mid_start:mid_end]
        if not mid:
            return False
        peak = max(mid)
        baseline = statistics.median(row_scores) or 1.0
        # Linha de divisão bem mais forte que o resto do frame
        return peak >= baseline * 2.2 and peak >= 18.0
    except Exception as exc:
        logger.debug("Heurística split-screen falhou: %s", exc)
        return False


def _face_in_half(frame_path: Path) -> bool:
    """Fallback OpenCV Haar: rosto grande na metade de cima ou de baixo."""
    try:
        import cv2

        img = cv2.imread(str(frame_path))
        if img is None:
            return False
        h, w = img.shape[:2]
        if not h or not w:
            return False
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        cascade = cv2.CascadeClassifier(
            str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
        )
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(40, 40))
        frame_area = float(w * h)
        for x, y, fw, fh in faces:
            area = (fw * fh) / frame_area
            cy = (y + fh / 2.0) / h
            cx = (x + fw / 2.0) / w
            if area < 0.02:
                continue
            if CENTER_X_MIN <= cx <= CENTER_X_MAX and (cy <= 0.48 or cy >= 0.52):
                return True
            if area >= 0.05 and CENTER_X_MIN <= cx <= CENTER_X_MAX:
                return True
    except Exception as exc:
        logger.debug("Haar face react falhou: %s", exc)
    return False


def _person_looks_like_react(frame_path: Path) -> bool:
    from app.services.vision_analyzer import _get_yolo

    model = _get_yolo()
    if not model:
        return False

    try:
        from PIL import Image

        with Image.open(frame_path) as image:
            img_w, img_h = image.size
        if not img_w or not img_h:
            return False

        results = model(str(frame_path), verbose=False)
        frame_area = float(img_w * img_h)
        top_cutoff = img_h * 0.55
        bottom_cutoff = img_h * 0.45

        for result in results:
            names = result.names or {}
            for box in result.boxes:
                cls_id = int(box.cls[0])
                name = str(names.get(cls_id, "")).lower()
                if name not in {"person", "pessoa"}:
                    continue
                conf = float(box.conf[0]) if box.conf is not None else 0.0
                if conf < 0.30:
                    continue
                x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
                area = max(0.0, (x2 - x1) * (y2 - y1)) / frame_area
                width_ratio = (x2 - x1) / img_w
                cx = ((x1 + x2) / 2.0) / img_w
                cy = ((y1 + y2) / 2.0) / img_h
                centered = CENTER_X_MIN <= cx <= CENTER_X_MAX

                if area >= MIN_PERSON_AREA_ANYWHERE:
                    return True
                if area >= MIN_PERSON_AREA and centered:
                    return True
                if cy <= 0.48 and area >= MIN_PERSON_AREA_HALF and centered:
                    return True
                if cy >= 0.52 and area >= MIN_PERSON_AREA_HALF and centered:
                    return True
                if y2 <= top_cutoff and area >= MIN_PERSON_AREA_HALF and width_ratio >= 0.22:
                    return True
                if y1 >= bottom_cutoff and area >= MIN_PERSON_AREA_HALF and width_ratio >= 0.22:
                    return True
    except Exception as exc:
        logger.debug("Detecção de pessoa (react) falhou: %s", exc)
    return False


def _frame_looks_like_react(frame_path: Path) -> bool:
    if _frame_has_react_ocr(frame_path):
        return True
    person = _person_looks_like_react(frame_path)
    if person:
        return True
    face = _face_in_half(frame_path)
    if face:
        return True
    # Corte horizontal forte no meio + qualquer indício de pessoa/rosto já coberto acima;
    # se o split for bem marcado, ainda tenta OCR de novo na faixa central.
    if _split_screen_heuristic(frame_path):
        return _frame_has_react_ocr(frame_path) or person or face
    return False


def frames_have_foreground_person(video_path: Path, *, frames: int = 4) -> bool:
    """Extrai frames e detecta react (OCR, YOLO, face, split-screen)."""
    if not video_path or not video_path.exists():
        return False

    from app.services.ffmpeg_utils import run_ffmpeg

    with tempfile.TemporaryDirectory() as tmp:
        pattern = str(Path(tmp) / "react_%03d.jpg")
        ok = run_ffmpeg(
            [
                "-i",
                str(video_path),
                "-vf",
                "fps=1,scale=480:-1",
                "-frames:v",
                str(max(3, frames)),
                pattern,
            ],
            timeout=60,
        )
        if not ok:
            single = Path(tmp) / "react_mid.jpg"
            ok = run_ffmpeg(
                [
                    "-ss",
                    "2",
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "3",
                    str(single),
                ],
                timeout=45,
            )
            if not ok:
                return False

        frame_files = sorted(Path(tmp).glob("react_*.jpg"))
        if not frame_files:
            return False

        hits = sum(1 for frame in frame_files if _frame_looks_like_react(frame))
        return hits >= 1


def should_skip_react_video(
    *,
    info: dict | None,
    file_path: Path | None,
    check_vision: bool = True,
) -> bool:
    """True = descartar (parece react / pessoa na frente / split-screen cima ou baixo)."""
    if text_looks_like_react(info):
        logger.info(
            "React detectado por texto: %s",
            (info or {}).get("title") or (info or {}).get("fulltitle"),
        )
        return True
    if check_vision and file_path is not None:
        if frames_have_foreground_person(file_path):
            logger.info(
                "React detectado por visão/OCR (pessoa em cima/embaixo ou overlay): %s",
                file_path.name,
            )
            return True
        # Arquivo de imagem (teste) ou frame único
        if file_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            if _frame_looks_like_react(file_path):
                logger.info("React detectado em frame estático: %s", file_path.name)
                return True
    return False
