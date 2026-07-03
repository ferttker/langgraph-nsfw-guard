import base64
import io
from typing import Tuple

import httpx
from PIL import Image

from .config import settings

ALLOWED_FORMATS = {"JPEG", "JPG", "PNG", "GIF", "WEBP"}
MIME_MAP = {
    "JPEG": "image/jpeg",
    "JPG": "image/jpeg",
    "PNG": "image/png",
    "GIF": "image/gif",
    "WEBP": "image/webp",
}


class ImageError(ValueError):
    pass


def validate_and_encode(image_bytes: bytes) -> Tuple[str, str]:
    """Validate the image bytes, return (base64_str, mime_type).

    Raises ImageError for oversize / unsupported / corrupt inputs.
    """
    size_mb = len(image_bytes) / (1024 * 1024)
    if size_mb > settings.max_image_mb:
        raise ImageError(f"image too large: {size_mb:.2f}MB > {settings.max_image_mb}MB")

    try:
        img = Image.open(io.BytesIO(image_bytes))
        img.verify()
    except Exception as e:
        raise ImageError(f"invalid image: {e}") from e

    fmt = (img.format or "").upper()
    if fmt not in ALLOWED_FORMATS:
        raise ImageError(f"unsupported format: {fmt}")

    mime = MIME_MAP[fmt]
    b64 = base64.b64encode(image_bytes).decode("ascii")
    return b64, mime


async def fetch_url(url: str) -> bytes:
    async with httpx.AsyncClient(timeout=settings.http_timeout, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        content = resp.content
    if not content:
        raise ImageError("empty response body")
    return content
