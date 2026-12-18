"""Write-route sweep, QA 2026-12-18: photos Claude refuses, and values that
were stored or crashed."""
import inspect
import io

import pytest
from fastapi import HTTPException
from PIL import Image
from pydantic import ValidationError

from app.core.ai_image import MAX_IMAGE_BYTES, MAX_SIDE, fit_image_for_claude
from app.core.upload_utils import validate_document

IMAGES = {"pdf", "png", "jpg", "webp"}


def _bytes(img, fmt="JPEG", **kw):
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    return buf.getvalue()


def _open(raw):
    img = Image.open(io.BytesIO(raw))
    img.load()
    return img


def test_a_48_megapixel_photo_is_shrunk():
    raw = _bytes(Image.new("RGB", (8064, 6048), "white"))
    assert validate_document(raw, "p.jpg", IMAGES) == "jpg"
    out, ext = fit_image_for_claude(raw, "jpg")
    assert ext == "jpg" and _open(out).size == (MAX_SIDE, 2250)


def test_a_photo_tagged_sideways_is_turned_upright():
    img = Image.new("RGB", (800, 600), "white")
    img.paste("red", (0, 0, 400, 600))  # red on the left as stored
    exif = Image.Exif()
    exif[0x0112] = 6  # turn 90 degrees clockwise to view
    out, _ = fit_image_for_claude(_bytes(img, exif=exif), "jpg")
    got = _open(out)
    assert got.size == (600, 800)
    assert got.getpixel((300, 50))[1] < 60 and got.getpixel((300, 750))[1] > 200
    assert got.getexif().get(0x0112, 1) == 1


def test_an_image_already_fine_is_sent_untouched():
    raw = _bytes(Image.new("RGB", (1200, 900), "white"), "PNG")
    assert fit_image_for_claude(raw, "png") == (raw, "png")


def test_a_heavy_image_is_made_lighter():
    raw = _bytes(Image.effect_noise((2900, 2900), 90).convert("RGB"), "PNG")
    assert len(raw) > MAX_IMAGE_BYTES
    out, ext = fit_image_for_claude(raw, "png")
    assert ext == "jpg" and len(out) < MAX_IMAGE_BYTES


def test_a_see_through_page_becomes_white_not_black():
    out, _ = fit_image_for_claude(
        _bytes(Image.new("RGBA", (4000, 10), (0, 0, 0, 0)), "PNG"), "png")
    assert min(_open(out).getpixel((5, 2))) > 240


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_a_cut_off_photo_is_refused(fmt):
    raw = _bytes(Image.effect_noise((900, 700), 60).convert("RGB"), fmt)
    with pytest.raises(HTTPException) as e:
        validate_document(raw[:len(raw) // 2], "p", IMAGES)
    assert e.value.status_code == 422 and "damaged" in e.value.detail


def test_every_claude_upload_goes_through_the_fit():
    from app.services import ai_service
    src = inspect.getsource(ai_service._upload_file_to_claude)
    assert src.index("fit_image_for_claude") < src.index("files.upload")


def test_generate_refuses_bad_type_and_subject_before_the_limit():
    from app.routers import teacher
    src = inspect.getsource(teacher.generate_test)
    limit = src.index("rate_limit(")
    assert src.index("Choose an online or an offline test.") < limit
    assert src.index("checked_subject(subject)") < limit


@pytest.mark.parametrize("value", [0, 1.5, "09:00Z", "09:00+05:30"])
def test_a_class_time_with_a_timezone_is_refused(value):
    from app.core.school_time import school_today
    from app.schemas.timetable import TimetableSlotCreate
    base = dict(grade=9, slot_date=school_today(), period_number=1)
    TimetableSlotCreate(**base, start_time="09:00", end_time="09:40:00")
    with pytest.raises(ValidationError):
        TimetableSlotCreate(**base, start_time=value)


@pytest.mark.parametrize("label", ["abc", "2026", "2026-30", "2026-02-30"])
def test_a_fee_needs_a_real_school_year(label):
    from app.schemas.fees import FeeStructureCreate
    for good in ("2026-27", "2099-00"):
        FeeStructureCreate(academic_year=good, grade=9)
    with pytest.raises(ValidationError):
        FeeStructureCreate(academic_year=label, grade=9)


def test_a_slide_title_of_invisible_characters_is_refused():
    from app.schemas.presentation import FromChapterRequest, PresentationSlidePatch
    with pytest.raises(ValidationError):
        PresentationSlidePatch(title="\u202e\x00")
    assert FromChapterRequest(
        chapter_document_id=1, chapter_name_override="\x00").chapter_name_override == ""
