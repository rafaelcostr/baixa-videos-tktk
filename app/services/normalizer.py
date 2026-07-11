from pathlib import Path

from app.services.ffmpeg_utils import probe_video, run_ffmpeg

# Alvos por orientação (não esmaga landscape dentro de 9:16).
PORTRAIT_WIDTH = 1080
PORTRAIT_HEIGHT = 1920
LANDSCAPE_WIDTH = 1920
LANDSCAPE_HEIGHT = 1080
# Compat: imagens e código legado usam o canvas vertical.
TARGET_WIDTH = PORTRAIT_WIDTH
TARGET_HEIGHT = PORTRAIT_HEIGHT
TARGET_FPS = 30
# Qualidade alta (menor = melhor; 18 ≈ visualmente transparente).
CRF = "18"


def _target_canvas(width: int | None, height: int | None) -> tuple[int, int]:
    if width and height and width >= height:
        return LANDSCAPE_WIDTH, LANDSCAPE_HEIGHT
    return PORTRAIT_WIDTH, PORTRAIT_HEIGHT


def normalize_video(
    input_path: Path,
    output_path: Path,
    *,
    strip_audio: bool = False,
) -> bool:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    meta = probe_video(input_path) or {}
    src_w = int(meta.get("width") or 0)
    src_h = int(meta.get("height") or 0)
    target_w, target_h = _target_canvas(src_w or None, src_h or None)

    # scale: encaixa no canvas sem cortar; pad: barras pretas se precisar.
    # force_original_aspect_ratio=decrease evita upscale absurdo em fontes minúsculas
    # mas mantém o máximo possível até o canvas alvo.
    vf = (
        f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
        f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:black,"
        "setsar=1,"
        f"fps={TARGET_FPS}"
    )

    args = [
        "-i",
        str(input_path),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        CRF,
        "-pix_fmt",
        "yuv420p",
    ]

    if strip_audio:
        args.extend(["-an"])
    else:
        args.extend(
            [
                "-c:a",
                "aac",
                "-b:a",
                "320k",
                "-ar",
                "48000",
            ]
        )

    args.extend(
        [
            "-movflags",
            "+faststart",
            "-map_metadata",
            "-1",
            str(output_path),
        ]
    )

    return run_ffmpeg(args, timeout=1800)


def get_normalized_metadata(path: Path) -> dict | None:
    meta = probe_video(path)
    if not meta:
        return None

    width = meta.get("width")
    height = meta.get("height")
    tw, th = _target_canvas(width, height)

    return {
        "width": width or tw,
        "height": height or th,
        "fps": meta.get("fps") or TARGET_FPS,
        "codec_video": "h264",
        "codec_audio": None if not meta.get("codec_audio") else meta.get("codec_audio"),
        "duration": meta.get("duration"),
    }
