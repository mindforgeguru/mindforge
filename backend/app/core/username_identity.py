"""Confusable-aware username identity for the uniqueness check.

Usernames were compared by exact code points, so ``IYER_MATHS`` could register
next to ``iyer_maths`` (case) and ``аarav8`` with a Cyrillic ``а`` next to
``aarav8`` (homoglyph) — two accounts with a human-identical handle, i.e.
impersonation (findings J-03 / K-21). ``confusable_skeleton`` reduces a username
to a canonical form so those collide and the second registration is refused.

Scope: this folds the *common* Latin-look-alike letters from Cyrillic and Greek
plus case and Unicode compatibility (NFKC) — enough to stop the realistic
impersonation vectors. It deliberately does NOT romanise whole scripts: a
Devanagari or Gujarati username keeps its own letters and does not collide with
a Latin one, so legitimate non-Latin handles still register. It is used only to
compare usernames for uniqueness, never to change what is stored or how login
looks a user up, so existing accounts are unaffected.
"""

import unicodedata

# Lower-case Latin look-alikes from other scripts. Keyed by the confusable
# code point, valued by the ASCII letter it imitates. Curated for low
# false-collision risk — only well-known, unambiguous look-alikes are mapped.
_CONFUSABLES = {
    # ── Cyrillic → Latin ──
    "а": "a",  # а
    "в": "b",  # в
    "е": "e",  # е
    "ё": "e",  # ё
    "к": "k",  # к
    "м": "m",  # м
    "н": "h",  # н
    "о": "o",  # о
    "р": "p",  # р
    "с": "c",  # с
    "у": "y",  # у
    "х": "x",  # х
    "і": "i",  # і
    "ј": "j",  # ј
    "ѕ": "s",  # ѕ
    "ԁ": "d",  # ԁ
    "һ": "h",  # һ
    "ӏ": "l",  # ӏ
    # ── Greek → Latin ──
    "α": "a",  # α
    "ε": "e",  # ε
    "ι": "i",  # ι
    "κ": "k",  # κ
    "ν": "v",  # ν
    "ο": "o",  # ο
    "ρ": "p",  # ρ
    "τ": "t",  # τ
    "χ": "x",  # χ
    "υ": "u",  # υ
    # ── other common look-alikes ──
    "ı": "i",  # ı dotless i
    "−": "-",  # − minus sign vs hyphen
}


# Draw nothing but aren't in Unicode's "format" category: combining grapheme
# joiner, Hangul fillers, variation selectors.
_BLANKS = {"\u034f", "\u115f", "\u1160", "\u3164", "\uffa0", "\u2800"}
# Zero-width non-joiner / joiner: some Indic spellings need them.
_JOINERS = {"\u200c", "\u200d"}


def is_invisible(ch: str) -> bool:
    """A character that shows nothing: zero-width, direction control, soft
    hyphen, control code, filler."""
    return (unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Cn")
            or ch in _BLANKS
            or "\ufe00" <= ch <= "\ufe0f" or "\U000e0100" <= ch <= "\U000e01ef")


def has_hidden_characters(text: str) -> bool:
    """Invisible characters that no name needs (Indic joiners excepted)."""
    return any(is_invisible(ch) and ch not in _JOINERS for ch in text)


def clean_username(username: str) -> str:
    """A new username, trimmed; ValueError when it can't be one.

    Spaces are refused because the sign-in box doesn't take them: an account
    created with one could never sign in.
    """
    name = username.strip()
    if len(name) < 3 or len(name) > 100:
        raise ValueError("Username must be 3–100 characters.")
    if any(ch.isspace() for ch in name):
        raise ValueError("Username can't contain spaces.")
    if has_hidden_characters(name):
        raise ValueError("Username contains hidden characters. Please type it again.")
    return name


def confusable_skeleton(username: str) -> str:
    """Canonical form of a username for uniqueness comparison.

    NFKC (folds full-width, compatibility and composed forms) → case-fold →
    map the common cross-script Latin look-alikes to ASCII → strip surrounding
    whitespace. Two usernames with the same skeleton are treated as the same
    handle for registration.
    """
    s = unicodedata.normalize("NFKC", username).strip().casefold()
    # Case-fold again after NFKC in case normalisation introduced upper-case.
    s = unicodedata.normalize("NFKC", s).casefold()
    # "iyer" + a zero-width space looks exactly like "iyer". Joiners go too:
    # this form is only compared, never stored.
    s = " ".join("".join(ch for ch in s if ch.isspace() or not is_invisible(ch)).split())
    return "".join(_CONFUSABLES.get(ch, ch) for ch in s)
