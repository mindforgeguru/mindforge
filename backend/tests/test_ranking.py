from app.core.ranking import competition_rank


def _rank(rows):
    return [(r, n) for r, (n, _s) in competition_rank(rows, score=lambda x: x[1], name=lambda x: x[0])]


def test_ties_share_a_rank_and_the_next_rank_skips():
    rows = [("zed", 100.0), ("amy", 100.0), ("bob", 90.0), ("Cat", 100.0), ("dan", 80.0)]
    assert _rank(rows) == [(1, "amy"), (1, "Cat"), (1, "zed"), (4, "bob"), (5, "dan")]


def test_order_does_not_depend_on_input_order():
    rows = [("b", 50.0), ("a", 50.0), ("c", 70.0)]
    assert _rank(rows) == _rank(list(reversed(rows))) == [(1, "c"), (2, "a"), (2, "b")]


def test_empty():
    assert _rank([]) == []
