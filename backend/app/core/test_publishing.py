"""
A published test must have at least one question (J-05).

Students open a published test straight away; an empty paper auto-submits for
0. The publish toggle refused an empty test, but the question editor let the
owner save an empty list on a test that was already published, which left it
live with 0 questions, 0 marks and a 0-minute limit. Both paths now ask this.
"""

from typing import Any, Optional, Sequence

EMPTY_ON_PUBLISH = (
    "This test has no questions. Add at least one question before publishing."
)
EMPTY_WHILE_PUBLISHED = (
    "A published test needs at least one question. "
    "Unpublish it first if you want to remove them all."
)


def empty_paper_error(
    *, published: bool, questions: Optional[Sequence[Any]], publishing: bool = False
) -> Optional[str]:
    """The refusal message, or None when the change is fine."""
    if not published or questions:
        return None
    return EMPTY_ON_PUBLISH if publishing else EMPTY_WHILE_PUBLISHED
