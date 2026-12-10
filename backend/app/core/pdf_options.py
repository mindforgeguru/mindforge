"""MCQ option normalisation for PDFs (kept free of reportlab so it can be unit-tested)."""


def options_map(opts) -> dict:
    """MCQ options as {"A": text, ...}.

    The editor stores a dict, but a list (["x", "y"]) or a bare string also
    reached the PDF code, where `opts["A"]` raised TypeError and the offline
    question paper and answer key downloads both returned 500.
    """
    # Shared with the generator (core/mcq_key): also capitalises a-d keys,
    # which the PDF's A-D loop skipped, printing an MCQ with no options.
    from app.core.mcq_key import options_as_dict
    return options_as_dict(list(opts) if isinstance(opts, tuple) else opts) or {}
