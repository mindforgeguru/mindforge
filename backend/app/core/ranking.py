"""Competition ranking ("1, 2, 2, 4") for leaderboards.

Students on the same score share a rank, and are listed by name within it.
Ranking by list position gave equal scores different ranks, and the order
among them came from however the database happened to group the rows, so a
student could move between refreshes without anything changing.
"""
from typing import Callable, Hashable, Iterable, List, Tuple, TypeVar

T = TypeVar("T")


def competition_rank(
    items: Iterable[T],
    score: Callable[[T], float],
    name: Callable[[T], str],
) -> List[Tuple[int, T]]:
    """Return (rank, item) pairs, best score first, ties by name (case-insensitive)."""
    ordered = sorted(items, key=lambda it: (-score(it), name(it).lower(), name(it)))
    out: List[Tuple[int, T]] = []
    prev = None
    rank = 0
    for pos, it in enumerate(ordered, start=1):
        s = score(it)
        if s != prev:
            rank, prev = pos, s
        out.append((rank, it))
    return out
