"""A deck that lists a slide missing from the file opened fine and then raised
KeyError while its slides were read: the upload route returned a 500 in place
of the 422 "Could not open the PowerPoint file"."""
import io
import zipfile

import pytest
from pptx import Presentation

from app.services.pptx_service import parse_pptx


def _deck() -> bytes:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Cells"
    slide.placeholders[1].text = "nucleus\nmembrane"
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


def _without(data: bytes, member: str) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as dst:
        for info in src.infolist():
            if info.filename != member:
                dst.writestr(info, src.read(info.filename))
    return out.getvalue()


def test_intact_deck_still_parses():
    assert parse_pptx(_deck())[0]["title"] == "Cells"


def test_deck_missing_a_slide_part_is_a_clean_error():
    broken = _without(_deck(), "ppt/slides/slide1.xml")
    with pytest.raises(ValueError, match="Could not open the PowerPoint file"):
        parse_pptx(broken)
