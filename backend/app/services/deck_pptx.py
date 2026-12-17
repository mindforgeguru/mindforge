"""A chapter deck as a PowerPoint file, in the slides skill's look and animation.

The lecture-video-to-slides skill sets the look ("fresh classroom look"):
Rubik headings, Nunito Sans body, JetBrains Mono code; ink #1B2A41 on paper
#FBF8F1, tint #EAF1FB boxes, blue #2F6FDE, yellow #F2B134, code #1E2738,
output green #E3F2E8/#154D31; sizes 96/60/40/30/26 px on a 1920x1080 slide
(half that in points on PowerPoint's 13.33 in slide).

And the animation: Fly In, From Bottom, 0.5 s, On Click, one click per box,
the box's text coming with it; the label and title already showing; the
cover and closing slides still. The timing XML is the skill's own
scripts/add_flyin.py effect (presetID 2, subtype 4).

Boxes are split exactly as the app's Present mode splits them (each line,
and each fenced block, is one box), so a click in PowerPoint reveals what a
tap in the app reveals.
"""
import io
import math
import re
from typing import Iterable, List, Optional

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from app.core.paper_files import slugify

INK = RGBColor(0x1B, 0x2A, 0x41)
PAPER = RGBColor(0xFB, 0xF8, 0xF1)
TINT = RGBColor(0xEA, 0xF1, 0xFB)
BLUE = RGBColor(0x2F, 0x6F, 0xDE)
YELLOW = RGBColor(0xF2, 0xB1, 0x34)
CODE_BG = RGBColor(0x1E, 0x27, 0x38)
CODE_TEXT = RGBColor(0xE6, 0xED, 0xF7)
OUT_BG = RGBColor(0xE3, 0xF2, 0xE8)
OUT_TEXT = RGBColor(0x15, 0x4D, 0x31)
ANSWER_BG = RGBColor(0xFD, 0xF3, 0xDC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

HEAD, BODY, MONO = "Rubik", "Nunito Sans", "JetBrains Mono"

W, H = Emu(12192000), Emu(6858000)  # PowerPoint 16:9, 13.33 x 7.5 in
MARGIN = Inches(0.6)
BODY_TOP = Inches(1.75)
BODY_BOTTOM = Inches(7.05)
GAP = Inches(0.14)
PAD = Inches(0.14)
# 96/60/40/30/26 px on 1920 px wide = 48/30/20/15/13 pt on 960 pt wide.
SIZES = (20, 18, 16, 15, 14, 13, 12)


def deck_file_name(grade, chapter: str) -> str:
    """"grade-8_cubes-and-cube-roots_presentation.pptx" (the skill's 3b)."""
    name = slugify(chapter, any_script=True)[:80].rstrip("-") or "chapter"
    prefix = f"grade-{grade}_" if grade else ""
    return f"{prefix}{name}_presentation.pptx"


# ── Boxes: the app's _slideBlocks, in Python ────────────────────────────────

_CONTROL = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")


def clean(text: str) -> str:
    """Text as a slide can show it: PowerPoint's soft line break (\\v) and
    form feed become spaces, other control characters go (python-pptx
    otherwise writes them as visible "_x000B_")."""
    return _CONTROL.sub("", (text or "").replace("\v", " ").replace("\f", " "))


def _is_table_row(line: str) -> bool:
    return len(line) > 1 and line.startswith("|") and line.endswith("|")


def _table_text(rows: List[str]) -> str:
    """A markdown table as aligned columns (the skill's compact result
    table); the |---| rule under the header is dropped."""
    cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
    cells = [r for r in cells if not all(re.fullmatch(r":?-+:?", c) for c in r if c)]
    if not cells:
        return ""
    n = max(len(r) for r in cells)
    cells = [r + [""] * (n - len(r)) for r in cells]
    widths = [max(len(r[k]) for r in cells) for k in range(n)]
    return "\n".join("   ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip()
                     for r in cells)


def slide_blocks(markdown: str) -> List[dict]:
    blocks: List[dict] = []
    lines = clean(markdown).strip().split("\n")
    i = 0
    while i < len(lines):
        t = lines[i].rstrip().strip()
        if t.startswith("```"):
            kind = "output" if t[3:].strip().lower() == "output" else "code"
            body = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i].rstrip())
                i += 1
            i += 1
            if any(b.strip() for b in body):
                blocks.append({"kind": kind, "text": "\n".join(body)})
            continue
        if _is_table_row(t):
            rows = []
            while i < len(lines) and _is_table_row(lines[i].strip()):
                rows.append(lines[i].strip())
                i += 1
            table = _table_text(rows)
            if table:
                blocks.append({"kind": "table", "text": table})
            continue
        i += 1
        if not t:
            continue
        text = t
        if text.startswith(("- ", "* ")):
            text = text[2:]
        elif text.startswith("#"):
            text = re.sub(r"^#+\s*", "", text)
        kind = "answer" if re.match(r"^(\*\*)?answer\b", text, re.I) else "point"
        blocks.append({"kind": kind, "text": text})
    return blocks


_INLINE = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`|(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])")


def _runs(text: str) -> Iterable[tuple]:
    """(text, bold, italic, mono) pieces of one line's markdown emphasis."""
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            yield text[pos:m.start()], False, False, False
        if m.group(1) is not None:
            yield m.group(1), True, False, False
        elif m.group(2) is not None:
            yield m.group(2), False, False, True
        else:
            yield m.group(3), False, True, False
        pos = m.end()
    if pos < len(text):
        yield text[pos:], False, False, False


def _plain(text: str) -> str:
    return "".join(r[0] for r in _runs(text))


# ── Layout ──────────────────────────────────────────────────────────────────

def _lines_needed(block: dict, width_in: float, pt: float) -> int:
    mono = block["kind"] in ("code", "output", "table")
    per_char = pt * (0.6 if mono else 0.46) / 72  # inches per character
    per_line = max(8, int(width_in / per_char))
    text = block["text"] if mono else _plain(block["text"])
    return sum(max(1, math.ceil(len(line) / per_line)) for line in text.split("\n"))


def _box_height(block: dict, width: int, pt: float) -> int:
    inner = (width - 2 * PAD) / 914400
    lines = _lines_needed(block, inner, pt)
    return int(Pt(pt * 1.25) * lines + 2 * PAD)


def _column_fit(blocks: List[dict], width: int, pt: int):
    mono_pt = max(11, pt - 2)
    heights = [_box_height(b, width, mono_pt if b["kind"] in ("code", "output", "table") else pt)
               for b in blocks]
    return heights, sum(heights) + GAP * max(len(heights) - 1, 0)


def _is_tall(block: dict) -> bool:
    return block["kind"] in ("code", "output", "table") and block["text"].count("\n") >= 5


def layout(blocks: List[dict]) -> tuple:
    """(pt, [(left, top, width, height)] per block, in the blocks' order).

    One column, at the largest size that fits. When a tall working ladder
    would make the slide's text smaller, the ladder goes in a column on the
    right and the rest stays on the left (the click order doesn't change).
    The skill never shrinks below 12 pt, so a crowded slide may run long."""
    room = BODY_BOTTOM - BODY_TOP
    full = W - 2 * MARGIN

    def stack(items, left, width, heights):
        out, top = {}, BODY_TOP
        for (i, _), h in zip(items, heights):
            out[i] = (left, top, width, h)
            top += h + GAP
        return out

    single = None
    for pt in SIZES:
        heights, total = _column_fit(blocks, full, pt)
        if total <= room:
            single = (pt, heights)
            break
    tall = [(i, b) for i, b in enumerate(blocks) if _is_tall(b)]
    rest = [(i, b) for i, b in enumerate(blocks) if not _is_tall(b)]
    # Pieces of one long program stay in reading order, one column.
    if tall and rest and not any(b.get("part") for b in blocks):
        right_w = int(full * 0.4)
        left_w = full - right_w - Inches(0.3)
        for pt in SIZES:
            if single is not None and pt <= single[0]:
                break  # one column is as big: keep it
            lh, lt = _column_fit([b for _, b in rest], left_w, pt)
            rh, rt = _column_fit([b for _, b in tall], right_w, pt)
            if lt <= room and rt <= room:
                pos = stack(rest, MARGIN, left_w, lh)
                pos.update(stack(tall, MARGIN + left_w + Inches(0.3), right_w, rh))
                return pt, [pos[i] for i in range(len(blocks))]
    if single is None:
        single = (SIZES[-1], _column_fit(blocks, full, SIZES[-1])[0])
    pt, heights = single
    pos = stack(list(enumerate(blocks)), MARGIN, full, heights)
    return pt, [pos[i] for i in range(len(blocks))]


# ── Drawing ─────────────────────────────────────────────────────────────────

def _set_font(font, name: str) -> None:
    """A fixed-pitch hint on the code font, so a computer without JetBrains
    Mono falls back to a monospace font and the working stays aligned."""
    font.name = name
    if name == MONO:
        latin = font._rPr.find(
            "{http://schemas.openxmlformats.org/drawingml/2006/main}latin")
        latin.set("pitchFamily", "49")
        latin.set("charset", "0")


def _fill(shape, color) -> None:
    shape.fill.solid()
    shape.fill.fore_color.rgb = color


def _background(slide, color) -> None:
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = color


def _text(slide, left, top, width, height, text, *, font, pt, color,
          bold=False, align=PP_ALIGN.LEFT, caps=False):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    first = True
    for line in text.split("\n"):
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = align
        for piece, b, it, mono in _runs(line.upper() if caps else line):
            r = p.add_run()
            r.text = piece
            f = r.font
            _set_font(f, MONO if mono else font)
            f.size = Pt(pt)
            f.bold = bold or b
            f.italic = it
            f.color.rgb = color
    return box


def _box(slide, block: dict, left, top, width, height, pt) -> object:
    kind = block["kind"]
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.adjustments[0] = 0.08 if height > Inches(1) else 0.18
    shape.shadow.inherit = False
    bg, fg, font = {
        "code": (CODE_BG, CODE_TEXT, MONO),
        "output": (OUT_BG, OUT_TEXT, MONO),
        "table": (WHITE, INK, MONO),
        "answer": (ANSWER_BG, INK, BODY),
    }.get(kind, (TINT, INK, BODY))
    _fill(shape, bg)
    if kind == "answer":
        shape.line.color.rgb = YELLOW
        shape.line.width = Pt(2)
    elif kind == "table":
        shape.line.color.rgb = INK
        shape.line.width = Pt(1)
    else:
        shape.line.fill.background()
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = PAD
    mono = kind in ("code", "output", "table")
    size = max(11, pt - 2) if mono else pt
    for n, line in enumerate(block["text"].split("\n")):
        p = tf.paragraphs[0] if n == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        # A table's first row is its header: bold.
        pieces = ([(line, kind == "table" and n == 0, False, True)] if mono
                  else list(_runs(line)))
        for piece, b, it, m in pieces:
            r = p.add_run()
            r.text = piece if piece else " "
            f = r.font
            _set_font(f, MONO if (m or mono) else font)
            f.size = Pt(size)
            f.bold = b
            f.italic = it
            f.color.rgb = fg
    return shape


# ── Fly In (the skill's add_flyin.py effect) ─────────────────────────────────

_P = "http://schemas.openxmlformats.org/presentationml/2006/main"


def _effect(i: int, spid: int, node: str) -> str:
    return (
        f'<p:par><p:cTn id="{i}" presetID="2" presetClass="entr" presetSubtype="4" fill="hold" grpId="0" nodeType="{node}">'
        f'<p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
        f'<p:set><p:cBhvr><p:cTn id="{i+1}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>'
        f'<p:anim calcmode="lin" valueType="num"><p:cBhvr additive="base"><p:cTn id="{i+2}" dur="500" fill="hold"/><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>ppt_x</p:attrName></p:attrNameLst></p:cBhvr><p:tavLst><p:tav tm="0"><p:val><p:strVal val="#ppt_x"/></p:val></p:tav><p:tav tm="100000"><p:val><p:strVal val="#ppt_x"/></p:val></p:tav></p:tavLst></p:anim>'
        f'<p:anim calcmode="lin" valueType="num"><p:cBhvr additive="base"><p:cTn id="{i+3}" dur="500" fill="hold"/><p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>ppt_y</p:attrName></p:attrNameLst></p:cBhvr><p:tavLst><p:tav tm="0"><p:val><p:strVal val="1+#ppt_h/2"/></p:val></p:tav><p:tav tm="100000"><p:val><p:strVal val="#ppt_y"/></p:val></p:tav></p:tavLst></p:anim>'
        f'</p:childTnLst></p:cTn></p:par>')


def fly_in_timing(shape_ids: List[int]) -> Optional[str]:
    """One click per box, in order; None when there is nothing to animate."""
    if not shape_ids:
        return None
    clicks, ctn = [], 3
    for spid in shape_ids:
        clicks.append(
            f'<p:par><p:cTn id="{ctn}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst><p:childTnLst>'
            f'<p:par><p:cTn id="{ctn+1}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            f'{_effect(ctn + 2, spid, "clickEffect")}'
            f'</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>')
        ctn += 6
    bld = "".join(f'<p:bldP spid="{s}" grpId="0" animBg="1"/>' for s in shape_ids)
    return (
        f'<p:timing xmlns:p="{_P}"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst>'
        '<p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst>'
        + "".join(clicks) +
        '</p:childTnLst></p:cTn><p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
        '<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst></p:seq>'
        f'</p:childTnLst></p:cTn></p:par></p:tnLst><p:bldLst>{bld}</p:bldLst></p:timing>')


def _add_timing(slide, shape_ids: List[int]) -> None:
    xml = fly_in_timing(shape_ids)
    if not xml:
        return
    sld = slide._element
    ext = sld.find(f"{{{_P}}}extLst")
    timing = etree.fromstring(xml)
    if ext is not None:
        ext.addprevious(timing)
    else:
        sld.append(timing)


# ── The deck ────────────────────────────────────────────────────────────────

def _end_slide(prs, slide_data: dict, label: str, school: Optional[str]) -> None:
    """Cover or closing slide: dark, still (no animation)."""
    s = prs.slides.add_slide(prs.slide_layouts[6])
    _background(s, INK)
    band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, MARGIN, Inches(2.35), Inches(1.4), Inches(0.12))
    _fill(band, YELLOW)
    band.line.fill.background()
    _text(s, MARGIN, Inches(1.5), W - 2 * MARGIN, Inches(0.6), label,
          font=BODY, pt=13, color=YELLOW, bold=True, caps=True)
    _text(s, MARGIN, Inches(2.65), W - 2 * MARGIN, Inches(1.9), clean(slide_data.get("title") or ""),
          font=HEAD, pt=48, color=WHITE, bold=True)
    lines = [_plain(b["text"]) for b in slide_blocks(slide_data.get("body_md") or "")
             if b["kind"] not in ("code", "output")]
    if lines:
        _text(s, MARGIN, Inches(4.6), W - 2 * MARGIN, Inches(2.0), "\n".join(lines[:5]),
              font=BODY, pt=20, color=TINT)
    if school:
        _text(s, MARGIN, Inches(6.75), W - 2 * MARGIN, Inches(0.4), school,
              font=BODY, pt=13, color=TINT)
    _notes(s, slide_data)


def _notes(slide, slide_data: dict) -> None:
    notes = clean(slide_data.get("speaker_notes") or "").strip()
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


MIN_PT = 14


def title_pt(title: str) -> int:
    """30 pt (the skill's 60 px); a long title steps down so it stays in
    its two lines above the boxes."""
    n = len(title)
    return 30 if n <= 120 else 24 if n <= 150 else 20 if n <= 180 else 16
CHUNK_LINES = 18


def _fits(blocks: List[dict], min_pt: int = MIN_PT) -> bool:
    if not blocks:
        return True
    pt, places = layout(blocks)
    return pt >= min_pt and max(t + h for _, t, _, h in places) <= BODY_BOTTOM


def _split_block(block: dict) -> List[dict]:
    """A program, output or table too long for one slide, in slide-sized
    pieces (a table repeats its header)."""
    if block["kind"] not in ("code", "output", "table"):
        return [block]
    lines = block["text"].split("\n")
    if len(lines) <= CHUNK_LINES:
        return [block]
    head, body = ([lines[0]], lines[1:]) if block["kind"] == "table" else ([], lines)
    step = CHUNK_LINES - len(head)
    return [dict(block, text="\n".join(head + body[k:k + step]), part=True)
            for k in range(0, len(body), step)]


def pages(blocks: List[dict]) -> List[List[dict]]:
    """The skill: one idea per slide, split rather than shrink. A slide that
    won't fit at 14 pt continues on the next slide, boxes kept in order."""
    if _fits(blocks):
        return [blocks]
    pieces = [p for b in blocks for p in _split_block(b)]
    out: List[List[dict]] = [[]]
    for piece in pieces:
        if out[-1] and not _fits(out[-1] + [piece]):
            out.append([])
        out[-1].append(piece)
    # Spread the boxes evenly over that many slides when they fit, so one
    # slide isn't crowded and the last nearly empty (same text size).
    k = len(out)
    sizes = [len(pieces) // k + (1 if j < len(pieces) % k else 0) for j in range(k)]
    even, start = [], 0
    for n in sizes:
        even.append(pieces[start:start + n])
        start += n
    if all(page and _fits(page) for page in even):
        return even
    return out


def _content_slide(prs, slide_data: dict, label: str) -> None:
    title = clean(slide_data.get("title") or "")
    parts = pages(slide_blocks(slide_data.get("body_md") or ""))
    for n, blocks in enumerate(parts):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        _background(s, PAPER)
        _text(s, MARGIN, Inches(0.4), W - 2 * MARGIN, Inches(0.35), label,
              font=BODY, pt=13, color=BLUE, bold=True, caps=True)
        heading = title if n == 0 else f"{title} (continued)"
        _text(s, MARGIN, Inches(0.75), W - 2 * MARGIN, Inches(0.9), heading,
              font=HEAD, pt=title_pt(heading), color=INK, bold=True)
        pt, places = layout(blocks)
        ids = []
        for block, (left, top, width, h) in zip(blocks, places):
            ids.append(_box(s, block, left, top, width, h, pt).shape_id)
        _add_timing(s, ids)
        if n == 0:
            _notes(s, slide_data)


def build_deck_pptx(slides: List[dict], *, grade, subject: str, chapter: str,
                    school_name: Optional[str] = None) -> bytes:
    """slides: [{title, body_md, speaker_notes}] in order."""
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    # Document properties allow 255 characters; a chapter name may be 300.
    prs.core_properties.title = clean(chapter)[:255]
    prs.core_properties.subject = clean(f"{subject} · Grade {grade}")[:255]
    label = clean(" · ".join(
        x for x in (subject, f"Grade {grade}" if grade else "", chapter) if x))
    last = len(slides) - 1
    for n, data in enumerate(slides):
        if n == 0 or (n == last and last > 0):
            _end_slide(prs, data, label, school_name)
        else:
            _content_slide(prs, data, label)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()
