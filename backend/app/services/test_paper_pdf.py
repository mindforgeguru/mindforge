"""Offline question paper and answer key, laid out by the question-paper skill.

The rules followed (numbers are the skill's):
  - The school's own name heads both PDFs and is a faint diagonal watermark
    on every page; its logo sits bottom-right on every page (Rules 7, 9).
  - Compact header: name, one subtitle line, ONE row of Time | Date | Max
    Marks, then Name / Roll No. (Rule 2c).
  - No answer lines or blank space: students write on a separate answer
    sheet (Rule 2).
  - Each question's marks sit on its own line, right-aligned as [N]; MCQ
    options go on one line, or two lines of two when long (Rules 2c, 5b).
  - Choice sections say "Attempt any k out of n questions." and count only
    k questions towards the totals (Rule 1, core/paper_choices).
  - As few pages as possible: when the last page holds only a few lines the
    paper is rebuilt tighter, up to twice (Rule 2c).
  - The answer key has the same header, "ANSWER KEY — NOT FOR STUDENTS" in
    red, the same order, "Q1. c) answer" for MCQs and bullet points for
    written answers (Rule 6).
Questions and MCQ options are shuffled when the test is generated
(core/paper_shuffle), so both PDFs are built from the same order.
"""
import io
import logging
import re
from typing import Any, Callable, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    HRFlowable, KeepTogether, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from app.core.paper_choices import attempt_count
from app.core.paper_marks import paper_total
from app.core.pdf_options import options_map
from app.core.school_time import school_today

logger = logging.getLogger(__name__)

# Tightening levels for the page-count check: (font size, leading, gap
# between questions in cm, left/right margin cm, top/bottom margin cm).
_LEVELS = [
    (11.0, 14.0, 0.12, 2.2, 1.8),
    (10.5, 13.5, 0.08, 2.0, 1.6),
    (10.0, 12.8, 0.05, 1.8, 1.5),
]
# A last page with less text than this is "a few lines" worth squeezing up.
_SHORT_LAST_PAGE = 400


_POWER = re.compile(r"(?<=[\w)])\^(?:\(([-\u2212+]?\d+)\)|([-\u2212+]?\d+))(?![\d.])")
_RAISED = str.maketrans("0123456789-\u2212+", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁻⁺")


def raise_powers(value: Any) -> str:
    """"10^5" and "m s^-2" printed as 10⁵ and m s⁻²."""
    return _POWER.sub(lambda m: (m.group(1) or m.group(2)).translate(_RAISED),
                      "" if value is None else str(value))


def _fmt(value: Any) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(v)) if v.is_integer() else str(round(v, 2))


def _marks_each(qs: List[Dict[str, Any]], q_type: str) -> str:
    if q_type == "match_following":
        return "1 mark per pair"
    values = {_fmt(q.get("marks", 1)) for q in qs}
    if len(values) == 1:
        v = values.pop()
        return f"{v} mark each" if v == "1" else f"{v} marks each"
    return "marks as shown"


class _Kit:
    """Fonts, escaping and styles shared with pdf_service."""

    def __init__(self, P: Callable, safe: Callable, font: str, bold: str,
                 italic: str, level: int):
        self.P, self.safe = P, lambda value: safe(raise_powers(value))
        self.font, self.bold, self.italic = font, bold, italic
        size, leading, gap, lr, tb = _LEVELS[level]
        self.gap, self.lr, self.tb = gap, lr, tb
        self.width = A4[0] - 2 * lr * cm
        self.title = ParagraphStyle("qp_title", fontName=bold, fontSize=17,
                                    leading=21, alignment=TA_CENTER)
        self.sub = ParagraphStyle("qp_sub", fontName=font, fontSize=10.5,
                                  leading=13, alignment=TA_CENTER)
        self.meta = ParagraphStyle("qp_meta", fontName=font, fontSize=10, leading=12)
        self.meta_c = ParagraphStyle("qp_meta_c", parent=self.meta, alignment=TA_CENTER)
        self.meta_r = ParagraphStyle("qp_meta_r", parent=self.meta, alignment=TA_RIGHT)
        self.instr = ParagraphStyle("qp_instr", fontName=italic, fontSize=9.5,
                                    leading=12, textColor=colors.HexColor("#333333"))
        self.section = ParagraphStyle("qp_sec", fontName=bold, fontSize=size + 0.5,
                                      leading=leading, spaceBefore=8, spaceAfter=2)
        self.note = ParagraphStyle("qp_note", fontName=italic, fontSize=size - 1.5,
                                   leading=leading - 2, spaceAfter=3,
                                   textColor=colors.HexColor("#444444"))
        self.q = ParagraphStyle("qp_q", fontName=font, fontSize=size, leading=leading)
        self.q_marks = ParagraphStyle("qp_qm", parent=self.q, alignment=TA_RIGHT,
                                      fontName=bold)
        self.opt = ParagraphStyle("qp_opt", fontName=font, fontSize=size,
                                  leading=leading, leftIndent=18)
        self.ans = ParagraphStyle("qp_ans", fontName=font, fontSize=size,
                                  leading=leading, leftIndent=18,
                                  textColor=colors.HexColor("#1B5E20"))
        self.point = ParagraphStyle("qp_pt", parent=self.ans, leftIndent=30,
                                    firstLineIndent=-10)
        self.red = ParagraphStyle("qp_red", fontName=bold, fontSize=13, leading=16,
                                  alignment=TA_CENTER, textColor=colors.red,
                                  spaceAfter=4)
        self.tag = ParagraphStyle("qp_tag", fontName=font, fontSize=7.5, leading=9,
                                  textColor=colors.HexColor("#888888"))

    def text(self, value: Any) -> str:
        """Escaped text with its line breaks kept (long answers' sub-parts)."""
        return "<br/>".join(self.safe(line) for line in str(value or "").split("\n"))

    def sp(self, h_cm: float):
        return Spacer(1, h_cm * cm)


def _page_decorations(name: str, logo: Optional[bytes], font: str):
    """Watermark (school name, faint, diagonal) and the logo bottom-right."""
    logo_reader = None
    if logo:
        try:
            from PIL import Image as PILImage
            with PILImage.open(io.BytesIO(logo)) as img:
                img = img.convert("RGBA") if img.mode in ("P", "LA") else img
                img.thumbnail((300, 300))
                small = io.BytesIO()
                if img.mode == "RGBA":
                    img.save(small, format="PNG", optimize=True)
                else:
                    img.convert("RGB").save(small, format="JPEG", quality=85)
            logo_reader = ImageReader(io.BytesIO(small.getvalue()))
        except Exception:  # noqa: BLE001 — a bad logo must not sink the paper
            logger.warning("School logo could not be drawn on a test paper; skipped.")

    # The watermark is drawn straight on the canvas, which can't shape Hindi
    # or Gujarati (Paragraph text can); such a name would print as boxes, so
    # it is left off and the header still carries the name.
    indic = any("\u0900" <= ch <= "\u0AFF" for ch in name)

    def draw(canvas, doc):
        if indic:
            _logo(canvas, doc)
            return
        canvas.saveState()
        # Long names get a smaller font so the diagonal fits the page.
        size = max(12, min(26, int(900 / max(len(name), 1))))
        canvas.setFont(font, size)
        canvas.setFillColor(colors.Color(0.5, 0.5, 0.5, alpha=0.10))
        canvas.translate(A4[0] / 2, A4[1] / 2)
        canvas.rotate(45)
        canvas.drawCentredString(0, 0, name)
        canvas.restoreState()
        _logo(canvas, doc)

    def _logo(canvas, doc):
        if logo_reader is not None:
            iw, ih = logo_reader.getSize()
            w = 2.2 * cm
            h = w * ih / iw
            canvas.drawImage(logo_reader, A4[0] - doc.rightMargin - w, 0.6 * cm,
                             width=w, height=h, preserveAspectRatio=True, mask="auto")

    return draw


def _header(k: _Kit, name: str, title: str, grade: int, subject: str,
            total: float, minutes: int, key: bool) -> list:
    story = [k.P(k.safe(name), k.title)]
    sub_bits = [title] + ([subject] if subject else []) + ([f"Grade {grade}"] if grade else [])
    story.append(k.P(k.safe("  ·  ".join(b for b in sub_bits if b)), k.sub))
    if key:
        story.append(k.P("ANSWER KEY — NOT FOR STUDENTS", k.red))
    row = [
        k.P("" if key else (f"<b>Time:</b> {minutes} minutes" if minutes
                            else "<b>Time:</b> ______"), k.meta),
        k.P(f"<b>Date:</b> {school_today().strftime('%d %B %Y')}", k.meta_c),
        k.P(f"<b>Max Marks:</b> {_fmt(total)}", k.meta_r),
    ]
    t = Table([row], colWidths=[k.width / 3] * 3)
    t.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(t)
    if not key:
        story.append(k.P("<b>Name:</b> ____________________________________ "
                         "&nbsp;&nbsp; <b>Roll No.:</b> __________", k.meta))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.black,
                            spaceBefore=4, spaceAfter=4))
    return story


# Taller than this, a question can't sit in a table row: rows never split
# across pages, so a page-long question (a comprehension passage) failed the
# whole paper with a LayoutError.
_ROW_MAX_HEIGHT = 500  # points; an A4 page's frame is about 750


def _question_row(k: _Kit, number: int, text: str, marks: Any, extra: str = ""):
    para = k.P(f"<b>Q{number}.</b> {text}{extra}", k.q)
    if para.wrap(k.width - 1.4 * cm, 10 ** 6)[1] > _ROW_MAX_HEIGHT:
        # A plain paragraph splits across pages; the marks end it.
        return k.P(f"<b>Q{number}.</b> {text}{extra} &nbsp;<b>[{_fmt(marks)}]</b>", k.q)
    t = Table([[para, k.P(f"[{_fmt(marks)}]", k.q_marks)]],
              colWidths=[k.width - 1.4 * cm, 1.4 * cm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 1)]))
    return t


def _option_lines(k: _Kit, options: Dict[str, str]) -> list:
    """All options on one line when short, else rows of two (Rule 2c.4)."""
    items = [(key.lower(), str(options[key])) for key in sorted(options)]
    labelled = [f"{lab}) {k.safe(txt)}" for lab, txt in items]
    plain_len = sum(len(txt) + 4 for _, txt in items)
    if all(len(txt) <= 30 for _, txt in items) and plain_len <= 78:
        # Counting letters isn't measuring: wide ones wrapped, splitting an
        # option over two lines (a real paper, QA 2026-12-18).
        line = k.P(" &nbsp;&nbsp;&nbsp;&nbsp; ".join(labelled), k.opt)
        if line.wrap(k.width, 10 ** 6)[1] <= k.opt.leading * 1.5:
            return [line]
    rows = [labelled[i:i + 2] for i in range(0, len(labelled), 2)]
    rows = [r + [""] * (2 - len(r)) for r in rows]
    t = Table([[k.P(c, k.opt) if c else "" for c in r] for r in rows],
              colWidths=[k.width / 2] * 2)
    t.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return [t]


def _match_table(k: _Kit, q: Dict[str, Any]):
    col_a, col_b = q.get("column_a") or [], q.get("column_b") or []
    n = max(len(col_a), len(col_b))
    data = [[k.P("<b>Column A</b>", k.opt), k.P("<b>Column B</b>", k.opt)]]
    for i in range(n):
        data.append([
            k.P(f"({chr(65 + i)}) {k.safe(col_a[i])}", k.opt) if i < len(col_a) else "",
            k.P(f"({i + 1}) {k.safe(col_b[i])}", k.opt) if i < len(col_b) else "",
        ])
    t = Table(data, colWidths=[k.width / 2 - 0.3 * cm] * 2)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                           ("TOPPADDING", (0, 0), (-1, -1), 2),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def _answer_points(answer: str) -> List[str]:
    """A written answer as its points: its lines, or "1. … 2. …" split up."""
    lines = [ln.strip() for ln in str(answer or "").split("\n") if ln.strip()]
    if len(lines) == 1:
        lines = [p.strip() for p in re.split(r"\s+(?=(?:\d+[.)]|\([a-z]\))\s)", lines[0])
                 if p.strip()]
    return lines


def _sections(questions: List[Dict[str, Any]], labels: Dict[str, str],
              group: Callable, heading: Callable):
    """(heading, q_type, questions) for each section in paper order."""
    grouped = group(questions)
    index = 0
    for q_type, label in labels.items():
        qs = grouped.get(q_type, [])
        if qs:
            yield heading(index, label), q_type, qs
            index += 1


def _build(story_fn: Callable[[_Kit], list], decorate, kit_args: tuple) -> bytes:
    """Build at each tightening level until the last page isn't a few lines."""
    pdf = b""
    for level in range(len(_LEVELS)):
        k = _Kit(*kit_args, level=level)
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4,
                                leftMargin=k.lr * cm, rightMargin=k.lr * cm,
                                topMargin=k.tb * cm, bottomMargin=k.tb * cm)
        doc.build(story_fn(k), onFirstPage=decorate, onLaterPages=decorate)
        pdf = buf.getvalue()
        try:
            import fitz  # PyMuPDF
            with fitz.open(stream=pdf, filetype="pdf") as d:
                if d.page_count < 2 or len(d[-1].get_text().strip()) >= _SHORT_LAST_PAGE:
                    return pdf
        except Exception:  # noqa: BLE001 — the check is a nicety
            return pdf
    return pdf


def _keep_heading_with_first(story: list, start: int) -> None:
    """A section's heading (and its "Attempt …" line) moves to the next page
    with its first question instead of being left alone at the bottom of a
    page (found 2026-12-17: 16 of 60 test layouts)."""
    # Flattened: a KeepTogether reports a huge height to force its split, so
    # one nested inside another always broke the page (every section started
    # a new page; 696's 2-page paper became 7).
    flat = []
    for item in story[start:]:
        flat.extend(item._content if isinstance(item, KeepTogether) else [item])
    story[start:] = [KeepTogether(flat)]


def build_question_paper(questions: List[Dict[str, Any]], title: str, *, grade: int,
                         subject: str, minutes: int, school: Optional[Dict[str, Any]],
                         choices: Optional[Dict[str, Any]], labels: Dict[str, str],
                         group: Callable, heading: Callable, kit_args: tuple) -> bytes:
    name = (school or {}).get("name") or "MIND FORGE"
    total = paper_total(questions, offline=True, choices=choices)

    def story(k: _Kit) -> list:
        s = _header(k, name, title, grade, subject, total, minutes, key=False)
        # "Answer all" must not contradict a section's "attempt any".
        has_choice = any(attempt_count(t, len(qs), choices) < len(qs)
                         for _, t, qs in _sections(questions, labels, group, heading))
        s.append(k.P("<b>General Instructions:</b> Answer all questions"
                     + (", except where a section says how many to attempt."
                        if has_choice else ".")
                     + " The marks for each question are shown in [ ]. Write all "
                     "answers on the separate answer sheet.", k.instr))
        number = 1
        for head, q_type, qs in _sections(questions, labels, group, heading):
            attempt = attempt_count(q_type, len(qs), choices)
            sec_total = paper_total(qs, offline=True, choices=choices)
            start = len(s)
            s.append(k.P(f"{k.safe(head)} ({_marks_each(qs, q_type)}) "
                         f"<font size='-1'>[{_fmt(sec_total)}]</font>", k.section))
            s.append(k.P("Attempt all questions." if attempt == len(qs) else
                         f"Attempt any {attempt} out of {len(qs)} questions.", k.note))
            for i, q in enumerate(qs):
                block = [_question_row(k, number, k.text(q.get("question")), q.get("marks", 1))]
                if q_type == "mcq" and q.get("options"):
                    block += _option_lines(k, options_map(q["options"]))
                elif q_type == "match_following":
                    block += [k.sp(0.08), _match_table(k, q)]
                block.append(k.sp(k.gap))
                s.append(KeepTogether(block))
                if i == 0:
                    _keep_heading_with_first(s, start)
                number += 1
        s.append(k.sp(0.2))
        s.append(k.P("— End of Question Paper —", k.sub))
        return s

    return _build(story, _page_decorations(name, (school or {}).get("logo"), kit_args[3]),
                  kit_args)


def build_answer_key(questions: List[Dict[str, Any]], title: str, *, grade: int,
                     subject: str, school: Optional[Dict[str, Any]],
                     choices: Optional[Dict[str, Any]], labels: Dict[str, str],
                     group: Callable, heading: Callable, source_tag: Callable,
                     kit_args: tuple) -> bytes:
    name = (school or {}).get("name") or "MIND FORGE"
    total = paper_total(questions, offline=True, choices=choices)

    def story(k: _Kit) -> list:
        s = _header(k, name, title, grade, subject, total, 0, key=True)
        number = 1
        for head, q_type, qs in _sections(questions, labels, group, heading):
            attempt = attempt_count(q_type, len(qs), choices)
            note = "" if attempt == len(qs) else f" — attempt any {attempt} of {len(qs)}"
            start = len(s)
            s.append(k.P(f"{k.safe(head)}{note}", k.section))
            for i, q in enumerate(qs):
                answer = str(q.get("answer") or "")
                tag = source_tag(q)
                if q_type == "mcq":
                    opts = options_map(q.get("options") or {})
                    letter = answer.strip().upper()
                    right = opts.get(letter, "")
                    s.append(k.P(f"<b>Q{number}.</b> &nbsp;{letter.lower()}) "
                                 f"{k.safe(right)}{tag}", k.q))
                elif q_type in ("true_false", "fill_blank", "vsa", "match_following"):
                    line = f"<b>Q{number}.</b> &nbsp;{k.safe(answer)}"
                    if q.get("explanation"):
                        line += f" — <i>{k.safe(q['explanation'])}</i>"
                    s.append(k.P(line + tag, k.q))
                else:
                    block = [_question_row(k, number, k.text(q.get("question")),
                                           q.get("marks", 1), tag)]
                    for point in _answer_points(answer) or ["Refer to the textbook."]:
                        # "(a) …" heads a sub-part; "1. …" is a point.
                        part = re.match(r"^(\([a-z]\))\s*(.*)$", point)
                        if part:
                            block.append(k.P(f"<b>{k.safe(part.group(1))}</b>", k.ans))
                            point = part.group(2)
                            if not point:
                                continue
                        point = re.sub(r"^\d+[.)]\s*", "", point)
                        block.append(k.P(f"•&nbsp; {k.safe(point)}", k.point))
                    s.append(KeepTogether(block))
                if i == 0:
                    _keep_heading_with_first(s, start)
                s.append(k.sp(k.gap))
                number += 1
        return s

    return _build(story, _page_decorations(name, (school or {}).get("logo"), kit_args[3]),
                  kit_args)
