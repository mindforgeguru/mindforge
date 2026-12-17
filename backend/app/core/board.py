"""The exam board a school follows, as the AI prompts name it.

Each school picks ICSE, CBSE, or types its own board (e.g. "Maharashtra State
Board", "IB"); tests and slides are written for it. Empty or unusable input
falls back to ICSE, the app's original board.

A typed board goes into AI prompts, so it is kept to a short name made of
letters, digits, spaces and a little punctuation: room for any real board
name, none for an instruction to the AI.
"""
import re
import unicodedata
from typing import Optional

BOARDS = ("ICSE", "CBSE")
DEFAULT_BOARD = "ICSE"
MAX_BOARD_LENGTH = 60

_ALLOWED = re.compile(r"^[\w .,&()/'-]+$")


class BoardError(ValueError):
    pass


def clean_board(board: Optional[str]) -> str:
    """An admin's board choice, tidied, or BoardError with the reason."""
    b = " ".join(unicodedata.normalize("NFKC", board or "").split())
    if not b:
        raise BoardError("Enter the board's name.")
    if b.upper() in BOARDS:
        return b.upper()
    if len(b) < 2 or len(b) > MAX_BOARD_LENGTH:
        raise BoardError(f"Board name must be 2–{MAX_BOARD_LENGTH} characters.")
    if not _ALLOWED.match(b) or not any(ch.isalpha() for ch in b):
        raise BoardError("Board name can use letters, numbers, spaces and . , & ( ) / ' - only.")
    return b


def normalize_board(board: Optional[str]) -> str:
    try:
        return clean_board(board)
    except BoardError:
        return DEFAULT_BOARD


def board_name(board: Optional[str]) -> str:
    """The board as a prompt names it: "ICSE", "CBSE" or the typed name."""
    return normalize_board(board)


def board_source(board: Optional[str]) -> str:
    """Where the board's content comes from, for prompts that must fall back
    on the textbook when the uploaded source is silent."""
    b = normalize_board(board)
    if b == "CBSE":
        return "the NCERT textbook and the current CBSE syllabus"
    if b == "ICSE":
        return "the current ICSE (CISCE) syllabus and its standard textbooks"
    return f"the current {b} syllabus and its prescribed textbooks"
