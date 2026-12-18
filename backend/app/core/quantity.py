"""Comparing numbers, powers of ten and units however they're typed.

One-word and fill-in answers were compared as words (QA 2026-12-18). Against a
key of "9.8 m s⁻²", "9.8 m/s²" scored 0, while "105" was right for "10⁵" and
"6.67x10^11" for "6.67 × 10⁻¹¹", because a raised digit became a plain one.

`same_quantity` reads both sides as a value and a unit. It says True or False
only when it can read both; None leaves the answer to the word rules.
"""
import re
import unicodedata
from typing import Dict, List, NamedTuple, Optional, Tuple

_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_SUP_RUN = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+")
_MINUS = str.maketrans({c: "-" for c in "−–‒﹣－"})
_GROUPED = re.compile(r"(?<![\d,.])\d{1,3}(?:,\d{2})*(?:,\d{3})+(?![\d]|,\d)")
_LEAD = re.compile(r"^(?:(?:about|approximately|approx\.?|nearly|is|are)\s+|[=~≈]\s*)+")
_NUM = r"(?:\d+(?:\.\d+)?|\.\d+)"
_VALUE = re.compile(
    rf"^(?P<sign>[-+]?)\s*(?:"
    rf"(?P<ten>10)\s*\^\s*\(?(?P<p1>[-+]?\d+)\)?"
    rf"|(?P<w>\d+)\s+(?P<wn>\d+)\s*/\s*(?P<wd>\d+)"
    rf"|(?P<n>\d+)\s*/\s*(?P<d>\d+)"
    rf"|(?P<m>{_NUM})(?:\s*[x*×·]\s*10\s*\^\s*\(?(?P<p2>[-+]?\d+)\)?"
    rf"|e(?P<p3>[-+]?\d+)(?![a-z])|\s*[x*×]\s*(?P<f>{_NUM}))?"
    rf")(?![\d.,^])")
_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_WORDS.update({"hundred": "100", "one hundred": "100", "thousand": "1000", "one thousand": "1000"})
_WORD_NUM = re.compile(r"^(" + "|".join(sorted(_WORDS, key=len, reverse=True)) + r")(?=$|\s+[a-z])")
# "one-sixth", "three fourths", "half"
_PARTS = {**_WORDS, "half": "2", "halves": "2", "quarter": "4", "quarters": "4"}
for _i, _w in enumerate("third fourth fifth sixth seventh eighth ninth tenth".split(), 3):
    _PARTS[_w] = _PARTS[_w + "s"] = str(_i)
_FRACTION_WORDS = re.compile(
    r"^(?:(one|two|three|four|five|six|seven|eight|nine)[\s-]+)?("
    + "|".join(w for w in _PARTS if w not in _WORDS) + r")$")
_HOURS_MIN = re.compile(r"^(\d{1,3})\s*(?:h|hrs?|hours?)\s*(?:and\s*)?(\d{1,2})\s*(?:m|mins?|minutes?)$")

# symbol -> (multiplier, {base: power})
_BASE = {
    "m": (1, "m"), "km": (1e3, "m"), "cm": (1e-2, "m"), "mm": (1e-3, "m"),
    "nm": (1e-9, "m"), "kg": (1, "kg"), "g": (1e-3, "kg"), "mg": (1e-6, "kg"),
    "s": (1, "s"), "ms": (1e-3, "s"), "min": (60, "s"), "h": (3600, "s"),
    "n": (1, "n"), "kn": (1e3, "n"), "dyne": (1e-5, "n"), "kgf": (9.8, "kgf"),
    "gf": (9.8e-3, "kgf"), "j": (1, "j"), "kj": (1e3, "j"), "cal": (1, "cal"),
    "kcal": (1e3, "cal"), "erg": (1e-7, "j"), "ev": (1, "ev"),
    "w": (1, "w"), "kw": (1e3, "w"), "v": (1, "v"), "mv": (1e-3, "v"),
    "kv": (1e3, "v"), "a": (1, "a"), "ma": (1e-3, "a"), "c": (1, "c"),
    "ohm": (1, "ohm"), "siemens": (1, "siemens"), "hz": (1, "hz"),
    "khz": (1e3, "hz"), "pa": (1, "pa"), "kpa": (1e3, "pa"), "k": (1, "k"),
    "degc": (1, "degc"), "mol": (1, "mol"), "l": (1, "l"), "ml": (1e-3, "l"),
    "t": (1, "t"), "wb": (1, "wb"), "f": (1, "f"), "cd": (1, "cd"),
    "dioptre": (1, "dioptre"), "percent": (1, "percent"), "deg": (1, "deg"),
    "rupee": (1, "rupee"), "dollar": (1, "dollar"), "paise": (0.01, "rupee"),
    "day": (86400, "s"), "week": (604800, "s"), "month": (1, "month"),
    "year": (12, "month"), "å": (1e-10, "m"), "kl": (1e3, "l"),
    "um": (1e-6, "m"), "pm": (1e-12, "m"), "mev": (1e6, "ev"), "kev": (1e3, "ev"),
    "mhz": (1e6, "hz"), "ghz": (1e9, "hz"), "mpa": (1e6, "pa"), "gpa": (1e9, "pa"),
    "rad": (1, "rad"), "rpm": (1, "rpm"), "db": (1, "db"), "amu": (1, "amu"),
    "atm": (1, "atm"), "bar": (1, "bar"), "mmw": (1e6, "w"), "mmj": (1e6, "j"), "kohm": (1e3, "ohm"), "mohm": (1e6, "ohm"),
}
# μC, nF, mT... "pa" stays pascal. "u" is how μ is typed on a phone.
for _p, _x in {"m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12}.items():
    for _u in ("c", "f", "v", "a", "w", "j", "s", "t", "g"):
        _BASE.setdefault(_p + _u, (_x * _BASE[_u][0], _BASE[_u][1]))
_NAMES = {
    "metre": "m", "meter": "m", "kilometre": "km", "kilometer": "km",
    "centimetre": "cm", "centimeter": "cm", "millimetre": "mm",
    "millimeter": "mm", "gram": "g", "gm": "g", "kilogram": "kg",
    "milligram": "mg", "second": "s", "sec": "s", "minute": "min",
    "hour": "h", "hr": "h", "newton": "n", "joule": "j", "kilojoule": "kj",
    "calorie": "cal", "watt": "w", "kilowatt": "kw", "volt": "v",
    "ampere": "a", "amp": "a", "milliampere": "ma", "coulomb": "c",
    "ω": "ohm", "siemen": "siemens", "hertz": "hz", "pascal": "pa",
    "kelvin": "k", "celsius": "degc", "mole": "mol", "litre": "l",
    "liter": "l", "tesla": "t", "weber": "wb", "farad": "f", "candela": "cd",
    "diopter": "dioptre", "degree": "deg", "angstrom": "å", "yr": "year",
    "yrs": "year", "rs": "rupee", "inr": "rupee", "hrs": "h", "mins": "min",
}
for _p, _x in {"milli": "m", "micro": "u", "nano": "n", "pico": "p", "mega": "m",
               "giga": "g", "kilo": "k"}.items():
    for _u, _y in list(_NAMES.items()):
        if _x + _y in _BASE and (_p != "mega" or _y in ("hz", "pa", "ohm", "ev")):
            _NAMES.setdefault(_p + _u, _x + _y)
    for _u in ("ohm", "volt", "farad"):
        if _x + (_NAMES.get(_u) or _u) in _BASE and _p != "milli":
            _NAMES.setdefault(_p + _u, _x + (_NAMES.get(_u) or _u))
_TOKEN = re.compile(r"\s*(/|\bper\b|[a-zωå]+)\s*(?:\^\s*\(?([-+]?\d)\)?|(-?[1-4])(?![\d.]))?")


class Quantity(NamedTuple):
    value: Optional[float]        # None for a bare unit ("m/s²")
    places: Optional[int]         # decimals written; None when exact (1/6)
    step: float                   # size of the last written digit
    units: List[Tuple[float, Dict[str, int]]]   # every reading; [] = no unit


def clean(text) -> str:
    # "1½" turned into "11/2", which is 5.5.
    s = re.sub(r"(?<=\d)(?=[¼½¾⅓⅔⅕-⅞])", " ", str(text or "").replace("º", "°"))
    s = _SUP_RUN.sub(lambda m: "^" + m.group().translate(_SUP), s)
    s = unicodedata.normalize("NFKC", s).translate(_MINUS).lower()
    s = s.replace("\u2044", "/").replace("%", " percent").replace("÷", "/")
    s = re.sub(r"(?<=\d)\s*a\s?°", " å", s)
    s = re.sub(r"(°|\bdegrees?)\s*(c\b|celsius)", " degc", s).replace("°", " deg")
    s = re.sub(r"\brs\.\s*(?=\d)", "rs ", s)
    s = re.sub(r"/\s*\(([a-z\s.]+)\)", r"/\1", s)     # J/(kg K)
    s = _GROUPED.sub(lambda m: m.group().replace(",", ""), s)
    s = _LEAD.sub("", s.strip()).rstrip(". ")
    s = re.sub(r"^(?:in\s+)?(?:the\s+)?(?:year\s+)?(\d{3,4})(?:\s*(?:ad|ce))?$", r"\1", s)
    s = re.sub(r"\b(?:minus|negative)\s+(?=[\d.])", "-", s)
    s = re.sub(r"^(\d)([-+])$", r"\2\1", s)          # a valency, "2+"
    s = _FRACTION_WORDS.sub(lambda m: f"{_PARTS[m.group(1) or 'one']}/{_PARTS[m.group(2)]}", s)
    # Money: "Rs. 500", "INR 500" and "500/-" are ₹500.
    s = re.sub(r"^(?:rs\b\.?|inr\b|₹)\s*(?=-?[\d.])(.*)$", r"\1 rupee", s)
    s = re.sub(r"^\$\s*(?=[\d.])(.*)$", r"\1 dollar", s)
    s = re.sub(r"(?<=\d)\s*/-", "", s)
    s = re.sub(r"(?<=\d)\s*(lakh|lac|crore)s?\b",
               lambda m: "*10^7" if m.group(1) == "crore" else "*10^5", s)
    s = re.sub(r"\b(?:sq\.?|square)\s+([a-z]+)", r"\1^2", s)
    s = re.sub(r"\b(?:cu\.?|cubic)\s+([a-z]+)", r"\1^3", s)
    s = re.sub(r"\bcc\b|(?<=\d)cc\b", " cm^3", s)
    s = re.sub(r"(?:\bkmph|\bkph|(?<=\d)kmph|(?<=\d)kph)\b", " km/h", s)
    s = re.sub(r"\bper cent\b", "percent", s)
    s = _HOURS_MIN.sub(lambda m: f"{int(m.group(1)) * 60 + int(m.group(2))} min", s)
    return _WORD_NUM.sub(lambda m: _WORDS[m.group(1)], s)


def _symbol(word: str) -> Optional[str]:
    if word in _BASE:
        return word
    if word in _NAMES:
        return _NAMES[word]
    if len(word) > 3 and word.endswith("s"):
        return _NAMES.get(word[:-1]) or (word[:-1] if word[:-1] in _BASE else None)
    return None


def _readings(word: str) -> List[List[str]]:
    """["ms"] and ["m", "s"] for "ms": people leave the space out."""
    out = [[_symbol(word)]] if _symbol(word) else []
    if word in ("mw", "mj"):
        out.append(["m" + word])      # MW and mW look alike once lower-cased
    if word == "c":
        out.append(["degc"])      # "25 C" for "25 °C"
    if len(word) <= 5:
        out += [[word[:i], word[i:]] for i in range(1, len(word))
                if word[:i] in _BASE and word[i:] in _BASE]
    return out


def _units(text: str) -> Optional[List[Tuple[float, Dict[str, int]]]]:
    text = re.sub(r"μ\s*(?=[a-zω])", "u", text)
    text = re.sub(r"(?<![a-z])([kmu])\s?ω", r"\1ohm", text)
    text = re.sub(r"\b(micro|mega|kilo|milli|nano|pico)\s+(?=[a-z])", r"\1", text)
    text = re.sub(r"(?<=[a-z])\s*[-.·*]\s*(?=[a-z])", " ", text.strip())
    if not text:
        return []
    found: List[Tuple[float, Dict[str, int]]] = [(1.0, {})]
    pos, sign, after_slash = 0, 1, False
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            return None
        pos = m.end()
        word, power = m.group(1), m.group(2) or m.group(3)
        if word in ("/", "per"):
            if after_slash or power or pos >= len(text):
                return None
            sign, after_slash = -1, True
            continue
        after_slash = False
        readings = _readings(word)
        if not readings:
            return None
        new = []
        for mult, dims in found:
            for symbols in readings:
                mu, di = mult, dict(dims)
                for i, sym in enumerate(symbols):
                    p = sign * (int(power) if power and i == len(symbols) - 1 else 1)
                    factor, base = _BASE[sym]
                    mu *= factor ** p
                    di[base] = di.get(base, 0) + p
                new.append((mu, {k: v for k, v in di.items() if v}))
        found = new[:64]
    found = [f for f in found if f[1]]
    return found or None      # "km/kilometre" cancels out: not a unit


def read(text) -> Optional[Quantity]:
    s = clean(text)
    if not s or len(s) > 60:
        return None
    m = _VALUE.match(s)
    if not m:
        units = _units(s)
        return Quantity(None, None, 0, units) if units else None
    units = _units(s[m.end():])
    if units is None:
        return None
    sign = -1 if m.group("sign") == "-" else 1
    if m.group("w"):
        whole, n, d = (int(m.group(g)) for g in ("w", "wn", "wd"))
        if n >= d:
            return None
        return Quantity(sign * (whole + n / d), None, 0, units)
    if m.group("n"):
        if int(m.group("d")) == 0:
            return None
        return Quantity(sign * int(m.group("n")) / int(m.group("d")), None, 0, units)
    if m.group("ten"):
        num, power = "1", int(m.group("p1"))
    else:
        num, power = m.group("m"), int(m.group("p2") or m.group("p3") or 0)
    if abs(power) > 99 or len(num) > 25:
        return None
    places = len(num.split(".")[1]) if "." in num else 0
    value = sign * float(num) * 10.0 ** power * float(m.group("f") or 1)
    return Quantity(value, places, 10.0 ** (power - places), units)


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-6 * max(abs(a), abs(b))


def _same_value(s: Quantity, k: Quantity, ms: float, mk: float) -> bool:
    a, b = s.value * ms, k.value * mk
    if _close(a, b):
        return True
    # 9.81 for a key of 9.8, and 0.17 for 1/6. A rougher answer (10) isn't.
    if k.places and s.places is not None and s.step * ms <= k.step * mk * 1.000001:
        return abs(a - b) <= 0.5 * k.step * mk * 1.000001
    if k.places is None and (s.places or 0) >= 2:
        return abs(a - b) <= 0.5 * s.step * ms * 1.000001
    return False


# One bare word is only a unit by its own name: split into letters, "Al" and
# "La" were the same. These are the units usually written closed up.
_CLOSED_UP = {"ns", "nm", "kgm", "wh", "kwh"}


def _is_word(text) -> bool:
    w = clean(text)
    if w in ("na", "pt", "pm", "us", "ps"):
        return True               # sodium, not nanoamperes
    return w.isalpha() and _symbol(w) is None and w not in _CLOSED_UP


def same_quantity(student, key) -> Optional[bool]:
    """True/False when both can be read as a number and/or a unit, else None.

    A unit left out is accepted, as it is for numerical questions; a wrong
    one isn't."""
    k = None if _is_word(key) else read(key)
    if k is None:
        # "x^2" for "x²": the same once raised digits are written one way.
        a, b = (clean(t).replace(" ", "") for t in (student, key))
        return True if a and a == b else None
    s = read(student)
    if s is None:
        # "1,5" and "1 5" aren't 1.5, though as words they look the same.
        bare = re.fullmatch(r"[\d.,\s]+", str(student or ""))
        return False if bare and k.value is not None else None
    if (k.value is None) != (s.value is None):
        return False
    if k.value is None:
        return any(_close(ms, mk) and ds == dk
                   for ms, ds in s.units for mk, dk in k.units)
    if not k.units or not s.units:
        if _same_value(s, k, 1, 1):
            return True
        # 75% for 3/4, and 0.25 for 25%.
        pc = {"percent": 1}
        return (any(d == pc for _, d in s.units) and _same_value(s, k, 0.01, 1)
                or any(d == pc for _, d in k.units) and _same_value(s, k, 1, 0.01))
    return any(ds == dk and _same_value(s, k, ms, mk)
               for ms, ds in s.units for mk, dk in k.units)


def has_power_of_ten(text) -> bool:
    return bool(re.search(r"10\s*\^|\d\s*e[-+]?\d", clean(text)))
