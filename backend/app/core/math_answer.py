"""Comparing maths answers: equations, coordinates, surds, ratios, charges.

As words, every sign is a space, so "x < 5" was right for "x > 5", "x = 5" for
"x = -5" and "(2, -3)" for "(2, 3)", while "y = 3, x = 2" was wrong in a blank
whose key said "x = 2, y = 3" (QA 2026-12-18).

`same_math` says True when both sides are the same maths written another way
(order of a sum or product, "root 2" for √2, the "x =" left out), False when
they're definitely different, and None when it can't read either one or when
the values are equal but the form isn't: x² + 5x + 6 is no answer to "factorise
x² + 5x + 6", and only a teacher can tell.
"""
import math
import re
from typing import List, Optional

from app.core.quantity import clean, read, same_quantity

_FUNCS = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "log": math.log10,
    "ln": math.log, "sqrt": math.sqrt,
    "cosec": lambda v: 1 / math.sin(v), "sec": lambda v: 1 / math.cos(v),
    "cot": lambda v: 1 / math.tan(v),
}
_TOKEN = re.compile(r"\s*(\d+(?:\.\d+)?|\.\d+|[^\W\d_]+|[-+*/^()√])")
_REL = re.compile(r"(<=|>=|=<|=>|≤|≥|<|>|=)")
_FLIP = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "=": "="}
_SIGNS = re.compile(r"[-+*/^()√=<>≤≥:π\d]")
_RATIO = re.compile(r"\d+(?:\.\d+)?(?:\s*:\s*\d+(?:\.\d+)?)+")
_CHARGED = re.compile(r"([a-z][a-z0-9()\[\]]*?)(\d*)([-+])")
_SHORT_WORDS = set("in ad bc ce of to at am pm by it is as on no ph or".split())
_COUNTED = re.compile(r"[\d.]+\s+[a-z]{2,}")      # "300 bps": a thing, not algebra
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
          r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?")
_DATES = [re.compile(p) for p in (
    rf"(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?{_MONTH.replace('(', '(?P<m>', 1)}(?:[\s,]*(?P<y>\d{{4}}))?",
    rf"{_MONTH.replace('(', '(?P<m>', 1)}\s*(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?:[\s,]+(?P<y>\d{{4}}))?",
    rf"{_MONTH.replace('(', '(?P<m>', 1)}[\s,]*(?P<y>\d{{4}})",
    r"(?P<d>\d{1,2})[-/.](?P<m>\d{1,2})[-/.](?P<y>\d{4})",
)]


class _Unreadable(Exception):
    pass


def _prepare(text) -> str:
    s = clean(text)
    s = re.sub(r"\s+(squared|cubed)\b", lambda m: "^2" if m.group(1) == "squared" else "^3", s)
    s = re.sub(r"\b(?:square\s+root|root\^2|sqrt|root)(?:\s+of)?\b|\bsqrt(?=\d)|\broot(?=\d)", "√", s)
    s = s.replace("[", "(").replace("]", ")").replace("×", "*").replace("·", "*")
    s = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", s)
    s = re.sub(r"\bpi\b|(?<=\d)pi\b", "π", s)
    return re.sub(r"\bis\b(?=\s*[-\d√(])", "=", s)


def _tokens(s: str) -> List[str]:
    out, pos = [], 0
    s = s.strip()
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            raise _Unreadable
        word = m.group(1)
        if word[0].isalpha():
            name = next((f for f in sorted(_FUNCS, key=len, reverse=True)
                         if word.startswith(f)), None)
            if name:
                out.append(name)
                word = word[len(name):]
            if word == "deg":
                word = ""
            elif (len(word) > 3 or word in _SHORT_WORDS
                  or len(word) == 3 and word != "abc" and set(word) & set("aeiou")):
                raise _Unreadable          # an ordinary word, not letters multiplied
            # "x2" is x² to one person and 2x to another; "H2O" is neither.
            if word and s[m.end():m.end() + 1].isdigit():
                raise _Unreadable
            out += list(word)
        else:
            out.append(word)
        pos = m.end()
    return out


class _Parser:
    """tokens -> nested tuples, sums and products sorted so order is ignored."""

    def __init__(self, tokens):
        self.t, self.i = tokens, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def take(self):
        tok = self.peek()
        if tok is None:
            raise _Unreadable
        self.i += 1
        return tok

    def parse(self):
        node = self.sum()
        if self.peek() is not None:
            raise _Unreadable
        return node

    def sum(self):
        terms = [self.product()]
        while self.peek() in ("+", "-"):
            neg = self.take() == "-"
            term = self.product()
            terms.append(_product([("n", -1.0), term]) if neg else term)
        return _flat("+", terms)

    def product(self):
        factors = [self.unary()]
        while (tok := self.peek()) is not None and tok not in ("+", "-", ")"):
            if tok in ("*", "/"):
                self.take()
                f = self.unary()
                factors.append(("^", f, ("n", -1.0)) if tok == "/" else f)
            elif tok == "^":
                raise _Unreadable
            elif tok[0] in ".0123456789" and self.t[self.i - 1][0] in ".0123456789":
                raise _Unreadable          # "2 8 1" is a list, not 16
            else:
                factors.append(self.power())
        return _product(factors)

    def unary(self):
        if self.peek() in ("+", "-"):
            neg = self.take() == "-"
            node = self.unary()
            return _product([("n", -1.0), node]) if neg else node
        return self.power()

    def power(self):
        base = self.atom()
        if self.peek() == "^":
            self.take()
            sign = -1.0 if self.peek() == "-" else 1.0
            if self.peek() in ("+", "-"):
                self.take()
            exp = self.atom()
            base = ("^", base, _product([("n", sign), exp]) if sign < 0 else exp)
        return base

    def atom(self):
        tok = self.take()
        if tok == "(":
            node = self.sum()
            if self.take() != ")":
                raise _Unreadable
            return node
        if tok in _FUNCS or tok == "√":
            exp = None
            if self.peek() == "^":          # sin²θ
                self.take()
                exp = self.atom()
            node = ("f", "sqrt" if tok == "√" else tok, self.power())
            return ("^", node, exp) if exp else node
        if tok[0].isdigit() or tok[0] == ".":
            return ("n", float(tok))
        if tok.isalpha():
            return ("v", tok)
        raise _Unreadable


def _flat(op, parts):
    flat = []
    for p in parts:
        flat += p[1:] if p[0] == op else [p]
    return flat[0] if len(flat) == 1 else (op, *sorted(flat, key=repr))


def _product(factors):
    """Plain numbers in a product are multiplied out: -(2x) is (-2)x."""
    flat = []
    for f in factors:
        flat += f[1:] if f[0] == "*" else [f]
    number = math.prod(f[1] for f in flat if f[0] == "n")
    rest = [f for f in flat if f[0] != "n"]
    if number != 1 or not rest:
        rest.append(("n", number))
    return _flat("*", rest)


def _letters(node) -> set:
    if node[0] == "v":
        return {node[1]} - {"π"}
    return set().union(*[_letters(n) for n in node[1:] if isinstance(n, tuple)], set())


def _value(node, at) -> float:
    kind = node[0]
    if kind == "n":
        return node[1]
    if kind == "v":
        return math.pi if node[1] == "π" else at[node[1]]
    if kind == "f":
        return _FUNCS[node[1]](_value(node[2], at))
    if kind == "^":
        v = _value(node[1], at) ** _value(node[2], at)
        if isinstance(v, complex):
            raise ValueError
        return v
    vals = [_value(n, at) for n in node[1:]]
    return math.fsum(vals) if kind == "+" else math.prod(vals)


def _expression(text: str):
    try:
        return _Parser(_tokens(text)).parse()
    except (_Unreadable, RecursionError, OverflowError):
        return None


def _same_expression(student: str, key: str) -> Optional[bool]:
    verdict = same_quantity(student, key)
    if verdict is not None:
        return verdict
    if _COUNTED.fullmatch(student) or _COUNTED.fullmatch(key):
        return None
    a, b = _expression(student), _expression(key)
    if a is None or b is None:
        return None
    if a == b:
        return True
    if _letters(a) and not _letters(b):
        return None               # "1857 AD", "pH 7.4": a number with words
    names = sorted(_letters(a) | _letters(b))
    try:
        for seed in (0.37, 1.13, 2.71):
            at = {n: seed + 0.618 * i for i, n in enumerate(names)}
            x, y = _value(a, at), _value(b, at)
            # Near enough to be a rounding (1.41 for √2): not ours to call wrong.
            if abs(x - y) > 0.005 * max(abs(x), abs(y)):
                return False
    except (ValueError, OverflowError, ZeroDivisionError, KeyError, TypeError):
        return None
    return None


def _relation(text: str):
    """("x", "=", "5"), or (None, None, text) without a sign."""
    parts = _REL.split(text)
    if len(parts) == 1:
        return None, None, text.strip()
    if len(parts) != 3 or not parts[0].strip() or not parts[2].strip():
        return None
    op = {"≤": "<=", "≥": ">=", "=<": "<=", "=>": ">="}.get(parts[1], parts[1])
    return parts[0].strip(), op, parts[2].strip()


def _is_letter(text: str) -> bool:
    """x, or a short name such as SI or KE."""
    return len(text) <= 3 and text.isalpha() and text not in _FUNCS


def _same_item(student: str, key: str) -> Optional[bool]:
    s, k = _relation(student), _relation(key)
    if s is None or k is None:
        return None
    if k[1] is None:
        # "x = 7" for a key of "7".
        if s[1] is None or (s[1] == "=" and _is_letter(s[0])):
            return _same_expression(s[2], k[2])
        return None
    if s[1] is None:
        # "5" for "x = 5", "20" for "5 × 4 = 20".
        left = _expression(k[0])
        result_only = _is_letter(k[0]) or left is not None and not _letters(left)
        return _same_expression(s[2], k[2]) if k[1] == "=" and result_only else None
    for left, op, right in (s, (s[2], _FLIP[s[1]], s[0])):
        if _same_expression(left, k[0]) is True:
            same = _same_expression(right, k[2])
            if op != k[1]:
                return False if same is not None else None
            return same
        if (op == k[1] and _same_expression(right, k[2]) is True
                and _same_expression(left, k[0]) is False):
            return False
    # "y = 5" for "x = 5". F = ma turned round as a = F/m is left alone.
    if _is_letter(s[0]) and _is_letter(k[0]):
        nodes = [_expression(t) for t in (s[2], k[2])]
        if all(n is not None and not _letters(n) for n in nodes):
            return False
    return None


def _items(text: str):
    """(items, ordered): "(2, 3)" is ordered, "2, 3" and "{2, 3}" aren't."""
    text, ordered = text.strip(), False
    if len(text) > 1 and (text[0], text[-1]) in (("(", ")"), ("{", "}")) and "," in text \
            and not re.search(r"[(){}]", text[1:-1]):
        ordered = text[0] == "("
        text = text[1:-1]
    out, depth, start = [], 0, 0
    for m in re.finditer(r"[(){}]|[,;]|\band\b|\bor\b", text):
        if m.group() in "({":
            depth += 1
        elif m.group() in ")}":
            depth -= 1
        elif depth == 0:
            out.append(text[start:m.start()])
            start = m.end()
    out.append(text[start:])
    return [o.strip() for o in out if o.strip()], ordered


def _is_maths(item: str) -> bool:
    rel = _relation(item)
    if rel is None or not _SIGNS.search(item):
        return False
    return all(t is None or read(t) is not None or _expression(t) is not None
               for t in (rel[0], rel[2]))


def _named(items) -> Optional[dict]:
    rels = [_relation(i) for i in items]
    if any(r is None or r[1] != "=" or not _is_letter(r[0]) for r in rels):
        return None
    names = {r[0]: r[2] for r in rels}
    return names if len(names) == len(rels) else None


def _all(verdicts) -> Optional[bool]:
    verdicts = list(verdicts)
    return False if False in verdicts else None if None in verdicts else True


def _same_list(student: str, key: str) -> Optional[bool]:
    ks, ordered = _items(key)
    ss, _ = _items(student)
    if not ks or not ss or not all(map(_is_maths, ks)) or not all(map(_is_maths, ss)):
        return None
    if len(ks) != len(ss):
        return False
    if len(ks) == 1:
        return _same_item(ss[0], ks[0])
    k_names, s_names = _named(ks), _named(ss)
    if k_names and s_names:
        if set(k_names) != set(s_names):
            return False
        return _all(_same_expression(s_names[n], k_names[n]) for n in k_names)
    if ordered or k_names:
        return _all(_same_item(s, k) for s, k in zip(ss, ks))
    left = list(ss)
    for k in ks:
        hit = next((s for s in left if _same_item(s, k) is True), None)
        if hit is None:
            return None if any(_same_item(s, k) is None for s in left) else False
        left.remove(hit)
    return True


def _same_charge(student: str, key: str) -> Optional[bool]:
    """Na⁺ is neither Na nor Na⁻, and blood group A+ isn't A-."""
    def plain(text):
        return re.sub(r"([-+])(\d)$", r"\2\1", re.sub(r"[\s^]", "", clean(text)))
    k = _CHARGED.fullmatch(plain(key))
    if k is None:
        return None
    s = plain(student)
    if s == k.group():
        return True
    body = k.group(1) + k.group(2)
    return False if s.rstrip("+-") in (body, k.group(1)) else None


def _date(text):
    for pattern in _DATES:
        m = pattern.fullmatch(text)
        if m:
            g = m.groupdict()
            month = g["m"]
            return (int(g["d"]) if g.get("d") else None,
                    int(month) if month.isdigit() else _MONTHS.index(month[:3]) + 1,
                    int(g["y"]) if g.get("y") else None)
    return None


def _same_date(student: str, key: str) -> Optional[bool]:
    """"15 Aug 1947", "August 15, 1947" and "15/08/1947" are one date."""
    s, k = (_date(re.sub(r"^(?:on|in)\s+(?:the\s+)?", "", clean(t))) for t in (student, key))
    if s is None or k is None:
        return None
    if any(a is not None and b is not None and a != b for a, b in zip(s, k)):
        return False
    # The year or day left out: as before, the word rules decide.
    return None if any(a is None and b is not None for a, b in zip(s, k)) else True


def same_math(student, key) -> Optional[bool]:
    if len(str(student or "")) > 120 or len(str(key or "")) > 120:
        return None
    date = _same_date(student, key)
    if date is not None:
        return date
    charge = _same_charge(student, key)
    if charge is not None:
        return charge
    s, k = _prepare(student), _prepare(key)
    if _RATIO.fullmatch(k):
        if re.fullmatch(r"\d{1,2}\.\d{2}", s) and s.replace(".", ":") == k:
            return True           # a time, "15.30"
        s = re.sub(r"\s+to\s+|/", ":", s)
        if not _RATIO.fullmatch(s):
            return None
        return [float(n) for n in s.split(":")] == [float(n) for n in k.split(":")]
    return _same_list(s, k)


def is_root_list(key) -> bool:
    """"x = 2 or x = 3" is two roots, not two ways to write one answer."""
    rels = [_relation(i) for i in _items(_prepare(key))[0]]
    return (len(rels) > 1 and all(r and r[1] == "=" and _is_letter(r[0]) for r in rels)
            and len({r[0] for r in rels}) == 1
            and all(_same_expression(rels[0][2], r[2]) is False for r in rels[1:]))
