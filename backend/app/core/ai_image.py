"""Make a teacher's photo fit what Claude accepts, just before it is sent.

Claude refuses an image over 8,000 pixels on a side or about 10 MB encoded,
and gets no metadata, so the "this way up" tag phones write is lost. Photos
were sent untouched: one from a 48-megapixel phone (8,064 pixels wide) failed
the whole generation, and an upright page could arrive on its side (QA
2026-12-18). Done when sending, so photos already in the library are covered.
"""
import io

from PIL import Image, ImageOps

# Claude scales anything longer than 2,576 pixels down itself, and 3,000 is the
# limit it sets on requests with many images, so nothing readable is lost.
MAX_SIDE = 3000
# 10 MB once base64-encoded is about 7.5 MB of file; stay clear of it.
MAX_IMAGE_BYTES = 7 * 1024 * 1024
_ORIENTATION_TAG = 0x0112


def fit_image_for_claude(raw: bytes, ext: str) -> tuple[bytes, str]:
    """(bytes, ext) ready to send: upright and within the limits. An image
    that is already fine is returned exactly as it was."""
    with Image.open(io.BytesIO(raw)) as img:
        turned = img.getexif().get(_ORIENTATION_TAG, 1) not in (0, 1)
        if not turned and max(img.size) <= MAX_SIDE and len(raw) <= MAX_IMAGE_BYTES:
            return raw, ext
        # JPEGs decode straight to a smaller size, so a 50 MP photo doesn't
        # need its full bitmap in memory. Never below MAX_SIDE.
        if max(img.size) > MAX_SIDE:
            scale = MAX_SIDE / max(img.size)
            img.draft("RGB", (round(img.width * scale), round(img.height * scale)))
        out = ImageOps.exif_transpose(img)
        out.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
        if out.mode != "RGB":
            # Onto white: a see-through page would otherwise turn black.
            rgba = out.convert("RGBA")
            out = Image.new("RGB", rgba.size, "white")
            out.paste(rgba, mask=rgba.getchannel("A"))
        buf = io.BytesIO()
        out.save(buf, format="JPEG", quality=90)
        return buf.getvalue(), "jpg"
