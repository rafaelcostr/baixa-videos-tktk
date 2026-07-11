from pathlib import Path

from PIL import Image

from app.services.normalizer import TARGET_HEIGHT, TARGET_WIDTH

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}


def normalize_image(input_path: Path, output_path: Path) -> bool:
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(input_path) as image:
            rgb = image.convert("RGB")
            rgb.thumbnail((TARGET_WIDTH, TARGET_HEIGHT), Image.Resampling.LANCZOS)

            canvas = Image.new("RGB", (TARGET_WIDTH, TARGET_HEIGHT), (0, 0, 0))
            offset_x = (TARGET_WIDTH - rgb.width) // 2
            offset_y = (TARGET_HEIGHT - rgb.height) // 2
            canvas.paste(rgb, (offset_x, offset_y))
            canvas.save(output_path, format="JPEG", quality=92)
        return True
    except Exception:
        return False


def get_image_metadata(path: Path) -> dict | None:
    try:
        with Image.open(path) as image:
            width, height = image.size
            return {
                "width": width,
                "height": height,
                "fps": None,
                "codec_video": "jpeg",
                "codec_audio": None,
                "duration": None,
            }
    except Exception:
        return None
