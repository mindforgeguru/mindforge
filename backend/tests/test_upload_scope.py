from app.routers.database_router import _stored_filename


def test_long_filename_keeps_its_extension_within_255():
    name = "y" * 400 + ".pdf"
    out = _stored_filename(name)
    assert len(out) == 255 and out.endswith(".pdf")


def test_short_and_missing_names():
    assert _stored_filename("ch1.pdf") == "ch1.pdf"
    assert _stored_filename(None) == "unknown"
    assert len(_stored_filename("z" * 300)) == 255
