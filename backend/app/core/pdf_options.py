"""MCQ option normalisation for PDFs (kept free of reportlab so it can be unit-tested)."""


def options_map(opts) -> dict:
    """MCQ options as {"A": text, ...}.

    The editor stores a dict, but a list (["x", "y"]) or a bare string also
    reached the PDF code, where `opts["A"]` raised TypeError and the offline
    question paper and answer key downloads both returned 500.
    """
    if isinstance(opts, dict):
        return opts
    if isinstance(opts, (list, tuple)):
        return {chr(65 + i): o for i, o in enumerate(opts[:26])}
    return {}
