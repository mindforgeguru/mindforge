"""Sideways profile photos, and naming the bad file in a batch (2026-12-18)."""
import asyncio
import io

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image

from app.core.upload_utils import validate_and_strip_exif


def _photo(fmt, size=(800, 600), tag=6, mode="RGB"):
    img = Image.new(mode, size, "white")
    img.paste("red", (0, 0, size[0] // 2, size[1]))
    exif = Image.Exif()
    exif[0x0112] = tag
    buf = io.BytesIO()
    img.save(buf, fmt, exif=exif)
    return buf.getvalue()


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_a_sideways_photo_is_stored_upright_without_its_tag(fmt):
    out = Image.open(io.BytesIO(validate_and_strip_exif(_photo(fmt), "p")[0]))
    assert out.size == (600, 800) and not dict(out.getexif())
    rgb = out.convert("RGB")
    assert rgb.getpixel((300, 50))[1] < 60 and rgb.getpixel((300, 750))[1] > 200


def test_a_camera_photo_is_shrunk_and_a_small_one_is_not():
    big = Image.open(io.BytesIO(validate_and_strip_exif(_photo("JPEG", (4032, 3024)), "p")[0]))
    assert big.size == (1536, 2048)
    small = Image.open(io.BytesIO(validate_and_strip_exif(_photo("PNG", (300, 200), 1), "p")[0]))
    assert small.size == (300, 200)


def test_a_see_through_palette_logo_keeps_its_transparency():
    img = Image.new("P", (3000, 1000), 0)
    buf = io.BytesIO()
    img.save(buf, "PNG", transparency=0)
    out = Image.open(io.BytesIO(validate_and_strip_exif(buf.getvalue(), "p")[0]))
    assert out.size[0] == 2048 and out.convert("RGBA").getpixel((5, 5))[3] == 0


def _upload(names):
    from app.routers.database_router import upload_old_test_paper
    files = [UploadFile(io.BytesIO(b"not a pdf"), filename=n) for n in names]
    with pytest.raises(HTTPException) as e:
        asyncio.run(upload_old_test_paper(files=files, background_tasks=None,
                                          db=None, current_user=None))
    return e.value


def test_a_batch_names_the_refused_files():
    one = _upload(["a.pdf"])
    assert "a.pdf" not in one.detail and one.status_code == 415
    many = _upload([f"paper{i}.pdf" for i in range(5)]).detail
    assert many.startswith("Nothing was uploaded.")
    assert "“paper0.pdf”" in many and "“paper3.pdf”" not in many
    assert "2 more files" in many
