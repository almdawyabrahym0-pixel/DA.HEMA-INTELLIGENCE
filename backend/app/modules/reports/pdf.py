"""A small PDF writer, written here because the project ships no PDF library.

It produces a real PDF file: a catalogue, pages, a base-14 font (Helvetica, so
nothing has to be embedded), uncompressed content streams, a cross-reference
table and a trailer with the byte offsets the format requires. It is not a
typesetting engine; it draws text lines at coordinates, wraps words to a width
and starts a new page when the page is full.

Arabic is the exception to "nothing has to be embedded": no base-14 font has an
Arabic glyph, so a report named in Arabic printed question marks. The bundled
Noto Sans Arabic is embedded in the file when a line needs it, shaped and drawn
right to left by ``arabic`` and read out of the file by ``truetype``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.modules.reports import arabic
from app.modules.reports import truetype

ARABIC_FONT_PATH = Path(__file__).resolve().parent / "fonts" / "NotoSansArabic-Regular.ttf"


@lru_cache(maxsize=1)
def arabic_font() -> "truetype.TrueTypeFont":
    """The bundled Arabic font, read once per process."""

    return truetype.load(ARABIC_FONT_PATH.read_bytes(), name="NotoSansArabic")

PAGE_WIDTH = 595.0  # A4 at 72 dpi
PAGE_HEIGHT = 842.0
MARGIN = 54.0
LINE_GAP = 1.45
# Helvetica average glyph width is a little under half the point size; using 0.5
# makes the wrap conservative, which is the safe direction.
CHAR_WIDTH = 0.5

# Helvetica's own widths for ASCII (the standard AFM table), in 1000-unit text
# space. The old estimate of half an em per character is close for letters and
# wrong for digits, which made a line of mixed Arabic and numbers overlap.
_HELVETICA_WIDTH_LIST = (
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278,  # 32-46
    278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584,  # 47-61
    584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667,     # 62-74
    556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611,  # 75-89
    278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222,  # 90-104
    222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500,  # 105-119
    500, 500, 334, 260, 334, 584,                                               # 120-126
)
HELVETICA_WIDTHS: dict[str, int] = {
    chr(32 + index): width for index, width in enumerate(_HELVETICA_WIDTH_LIST)
}
if len(HELVETICA_WIDTHS) != 95:  # a shifted table would misplace every line
    raise RuntimeError("The Helvetica width table must cover ASCII 32 to 126.")


def _latin_width(text: str, size: float) -> float:
    """How wide a run of Latin text is, in points."""

    total = 0
    for character in text:
        total += HELVETICA_WIDTHS.get(character, 556)
    return total / 1000.0 * size


def _escape(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace("(", r"\(")
        .replace(")", r"\)")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _latin(text: str) -> str:
    """Keep the characters the base-14 fonts can draw, and mark the rest."""

    out = []
    for character in text:
        try:
            character.encode("cp1252")
            out.append(character)
        except UnicodeEncodeError:
            out.append("?")
    return "".join(out)


def wrap(text: str, size: float, width: float) -> list[str]:
    """Split ``text`` into lines that fit ``width`` points at ``size``."""

    words = text.split() if arabic.has_arabic(text) else _latin(text).split()
    if not words:
        return [""]

    def measured(candidate: str) -> float:
        # Arabic glyphs are about half an em; Latin text uses Helvetica's own
        # widths. Only the break point depends on this, so close is enough.
        arabic_part = sum(1 for character in candidate if arabic.is_arabic(character))
        latin_part = "".join(character for character in candidate if not arabic.is_arabic(character))
        return arabic_part * size * CHAR_WIDTH + _latin_width(latin_part, size)

    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if measured(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            while len(word) > 1 and measured(word) > width:  # a single long token
                cut = max(1, int(len(word) * width / max(measured(word), 1)))
                lines.append(word[:cut])
                word = word[cut:]
            current = word
    if current:
        lines.append(current)
    return lines


@dataclass
class Page:
    commands: list[str] = field(default_factory=list)


class PdfDocument:
    def __init__(self, labels: dict[str, str] | None = None) -> None:
        self.labels = labels or LABELS["en"]
        self.pages: list[Page] = []
        self.y = PAGE_HEIGHT - MARGIN
        # glyph id -> the letter it was shaped from, for the ToUnicode table
        self.glyphs: dict[int, str] = {}
        self.arabic_used = False
        self._new_page()

    def _new_page(self) -> None:
        self.pages.append(Page())
        self.y = PAGE_HEIGHT - MARGIN

    @property
    def page(self) -> Page:
        return self.pages[-1]

    def space(self, points: float) -> None:
        self.y -= points
        if self.y < MARGIN:
            self._new_page()

    def text(
        self,
        value: str,
        *,
        size: float = 10.5,
        bold: bool = False,
        indent: float = 0.0,
        color: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        font = "F2" if bold else "F1"
        for line in wrap(value, size, PAGE_WIDTH - 2 * MARGIN - indent):
            if self.y < MARGIN + size:
                self._new_page()
            if arabic.has_arabic(line):
                self._arabic_line(line, size=size, color=color, indent=indent)
            else:
                self.page.commands.append(
                    "BT /%s %.2f Tf %.3f %.3f %.3f rg %.2f %.2f Td (%s) Tj ET"
                    % (font, size, color[0], color[1], color[2], MARGIN + indent, self.y, _escape(line))
                )
            self.y -= size * LINE_GAP

    def _arabic_line(
        self,
        line: str,
        *,
        size: float,
        color: tuple[float, float, float],
        indent: float,
    ) -> None:
        self.page.commands.extend(
            self._arabic_commands(line, size=size, color=color, indent=indent, y=self.y)
        )

    def _arabic_commands(
        self,
        line: str,
        *,
        size: float,
        color: tuple[float, float, float],
        indent: float,
        y: float,
    ) -> list[str]:
        commands: list[str] = []
        """Draw a line that contains Arabic, one run at a time.

        The bundled font has no Latin glyphs and Helvetica has no Arabic ones,
        so a mixed line is drawn run by run: Arabic from the embedded font,
        Latin and digits from Helvetica. A right-to-left line starts at the
        right margin and is laid out towards the left.
        """

        font = arabic_font()
        runs = arabic.visual(line)
        gap = size * 0.26  # a word space, which the runs no longer carry
        widths: list[float] = []
        for is_rtl, glyphs, space in runs:
            if is_rtl:
                width = sum(font.width(font.glyph(glyph), size) for glyph, _base in glyphs)
            else:
                width = _latin_width("".join(base for _glyph, base in glyphs), size)
            widths.append(width + (gap if space else 0.0))

        right_to_left = arabic.is_rtl_line(line)
        left = PAGE_WIDTH - MARGIN - indent
        x = (left - sum(widths)) if right_to_left else (MARGIN + indent)
        prefix = "%.3f %.3f %.3f rg" % color
        for (is_rtl, glyphs, _space), width in zip(runs, widths):
            if is_rtl:
                codes = []
                for glyph_character, base in glyphs:
                    identifier = font.glyph(glyph_character) or font.glyph(base[:1])
                    if not identifier:
                        continue
                    self.glyphs.setdefault(identifier, base)
                    codes.append("%04X" % identifier)
                if codes:
                    commands.append(
                        "BT /F3 %.2f Tf %s %.2f %.2f Td <%s> Tj ET"
                        % (size, prefix, x, y, "".join(codes))
                    )
            else:
                text = _escape("".join(base for _glyph, base in glyphs))
                if text:
                    commands.append(
                        "BT /F1 %.2f Tf %s %.2f %.2f Td (%s) Tj ET"
                        % (size, prefix, x, y, text)
                    )
            x += width
        self.arabic_used = self.arabic_used or any(is_rtl for is_rtl, _glyphs, _space in runs)
        return commands

    def rule(self, color: tuple[float, float, float] = (0.75, 0.78, 0.84)) -> None:
        if self.y < MARGIN:
            self._new_page()
        self.page.commands.append(
            "%.3f %.3f %.3f RG 0.6 w %.2f %.2f m %.2f %.2f l S"
            % (color[0], color[1], color[2], MARGIN, self.y, PAGE_WIDTH - MARGIN, self.y)
        )
        self.y -= 8

    def _embed_arabic_font(self, add) -> int:
        """Write the embedded Arabic font, or return 0 when nothing needed it."""

        if not self.arabic_used:
            return 0
        font = arabic_font()
        data = font.data
        file_id = add(
            b"<< /Length " + str(len(data)).encode() + b" /Length1 " + str(len(data)).encode()
            + b" >>\nstream\n" + data + b"\nendstream"
        )
        descriptor = add(
            (
                "<< /Type /FontDescriptor /FontName /%s /Flags 4 "
                "/FontBBox [%d %d %d %d] /ItalicAngle 0 /Ascent %d /Descent %d "
                "/CapHeight %d /StemV 80 /FontFile2 %d 0 R >>"
                % (
                    font.name,
                    int(font.bbox[0] * font.scale),
                    int(font.bbox[1] * font.scale),
                    int(font.bbox[2] * font.scale),
                    int(font.bbox[3] * font.scale),
                    int(font.ascent * font.scale),
                    int(font.descent * font.scale),
                    int(font.ascent * font.scale),
                    file_id,
                )
            ).encode()
        )
        highest = max(self.glyphs) if self.glyphs else 0
        widths = " ".join(str(font.pdf_width(glyph)) for glyph in range(highest + 1))
        cid = add(
            (
                "<< /Type /Font /Subtype /CIDFontType2 /BaseFont /%s "
                "/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
                "/FontDescriptor %d 0 R /DW 1000 /W [0 [%s]] /CIDToGIDMap /Identity >>"
                % (font.name, descriptor, widths)
            ).encode()
        )
        tounicode = add(self._tounicode())
        return add(
            (
                "<< /Type /Font /Subtype /Type0 /BaseFont /%s /Encoding /Identity-H "
                "/DescendantFonts [%d 0 R] /ToUnicode %d 0 R >>"
                % (font.name, cid, tounicode)
            ).encode()
        )

    def _tounicode(self) -> bytes:
        """A table from glyph id back to the letter, so the text can be copied."""

        pairs = sorted(self.glyphs.items())
        lines = [
            "/CIDInit /ProcSet findresource begin",
            "12 dict begin",
            "begincmap",
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
            "/CMapName /Adobe-Identity-UCS def",
            "/CMapType 2 def",
            "1 begincodespacerange",
            "<0000> <FFFF>",
            "endcodespacerange",
        ]
        for start in range(0, len(pairs), 100):
            chunk = pairs[start:start + 100]
            lines.append("%d beginbfchar" % len(chunk))
            for glyph, character in chunk:
                lines.append("<%04X> <%s>" % (glyph, character.encode("utf-16-be").hex().upper()))
            lines.append("endbfchar")
        lines.extend(
            [
                "endcmap",
                "CMapName currentdict /CMap defineresource pop",
                "end",
                "end",
            ]
        )
        body = "\n".join(lines).encode("ascii")
        return (
            b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream"
        )

    def to_bytes(self, *, title: str, author: str = "DA.HEMA Intelligence") -> bytes:
        objects: list[bytes] = []

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)  # 1-based object number

        font_regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        arabic_font_id = self._embed_arabic_font(add)
        catalog = add(b"")  # filled in below
        pages_object = add(b"")
        page_ids: list[int] = []

        for index, page in enumerate(self.pages):
            commands = list(page.commands)
            footer = self.labels["page"].format(page=index + 1, pages=len(self.pages))
            for offset, line in ((24, footer), (36, author)):
                if arabic.has_arabic(line):
                    commands.extend(
                        self._arabic_commands(line, size=8.5, color=(0.42, 0.45, 0.5),
                                              indent=0.0, y=MARGIN - offset)
                    )
                else:
                    commands.append(
                        "BT /F1 8.5 Tf 0.42 0.45 0.5 rg %.2f %.2f Td (%s) Tj ET"
                        % (MARGIN, MARGIN - offset, _escape(line))
                    )
            stream = "\n".join(commands).encode("cp1252", "replace")
            content_id = add(
                b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
            )
            fonts = "/F1 %d 0 R /F2 %d 0 R" % (font_regular, font_bold)
            if arabic_font_id:
                fonts += " /F3 %d 0 R" % arabic_font_id
            page_ids.append(
                add(
                    (
                        "<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.0f %.0f] "
                        "/Resources << /Font << %s >> >> /Contents %d 0 R >>"
                        % (pages_object, PAGE_WIDTH, PAGE_HEIGHT, fonts, content_id)
                    ).encode()
                )
            )

        kids = " ".join("%d 0 R" % pid for pid in page_ids).encode()
        objects[pages_object - 1] = (
            b"<< /Type /Pages /Count " + str(len(page_ids)).encode() + b" /Kids [" + kids + b"] >>"
        )
        objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_object

        # A PDF text string is either a byte string or UTF-16BE with a byte
        # order mark; an Arabic title goes in the second form, so the name the
        # reader sees in the window is the name that was written.
        try:
            title_bytes = b"(" + _escape(title).encode("cp1252") + b")"
        except UnicodeEncodeError:
            title_bytes = b"<FEFF" + title.encode("utf-16-be").hex().upper().encode() + b">"
        info_id = add(
            b"<< /Title " + title_bytes + b" /Producer (DA.HEMA Intelligence) >>"
        )

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for number, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out += str(number).encode() + b" 0 obj\n" + body + b"\nendobj\n"
        xref_start = len(out)
        out += b"xref\n0 " + str(len(objects) + 1).encode() + b"\n"
        out += b"0000000000 65535 f \n"
        for offset in offsets[1:]:
            out += ("%010d 00000 n \n" % offset).encode()
        out += (
            b"trailer\n<< /Size "
            + str(len(objects) + 1).encode()
            + b" /Root %d 0 R /Info %d 0 R >>\nstartxref\n" % (catalog, info_id)
            + str(xref_start).encode()
            + b"\n%%EOF\n"
        )
        return bytes(out)


LABELS: dict[str, dict[str, str]] = {
    "en": {
        "dataset": "Dataset: ",
        "source": "Source file: ",
        "period": "Period: ",
        "generated": "Generated: ",
        "quality": "Data quality",
        "quality_line": "Quality score {score} · rows {rows} · missing cells {missing} · duplicate rows {duplicate}",
        "key_figures": "Key figures",
        "key_figures_sub": "Each figure carries the definition and the formula it came from.",
        "formula": "Formula: ",
        "columns": "Columns: ",
        "forecast": "Forecast",
        "model_chosen": "Model chosen: ",
        "flat": "{period}: {value} (the fitted line is straight, so it gives no spread to quote)",
        "range": "{period}: {value} (range {low} to {high})",
        "scored": "Scored model {name} · error {mae} · error % {mape}",
        "no_forecast": "No forecast was produced.",
        "not_recorded": "not recorded",
        "not_available": "Not available",
        "all_data": "all data",
        "page": "Page {page} of {pages}",
        "row": "rows",
        "unit": "units",
        "item": "items",
        "model_naive": "Last value repeated",
        "model_seasonal_naive": "Same month last year",
        "model_linear_trend": "Straight line trend",
        "model_holt": "Exponential smoothing (level and trend)",
        "model_regression": "Straight line plus month of year",
        "note_short_history": (
            "At least {need} months of history are needed to measure a forecast. "
            "This dataset has {have}."
        ),
        "note_no_models": "There is not enough history to score any model.",
        "note_projection": (
            "A forecast is a projection with a measured error, not a fact. The model was "
            "chosen by its error on the last {holdout} months, which it never saw while fitting."
        ),
    },
    "ar": {
        "dataset": "الملف: ",
        "source": "الملف الأصلي: ",
        "period": "الفترة: ",
        "generated": "اتعمل في: ",
        "quality": "جودة البيانات",
        "quality_line": "درجة الجودة {score}، الصفوف {rows}، الخلايا الناقصة {missing}، الصفوف المكررة {duplicate}",
        "key_figures": "الأرقام الأساسية",
        "key_figures_sub": "كل رقم معاه تعريفه والمعادلة اللي اتحسب بيها.",
        "formula": "المعادلة: ",
        "columns": "الأعمدة: ",
        "forecast": "التوقعات",
        "model_chosen": "الموديل المختار: ",
        "flat": "{period}: {value} (الخط المستقيم، فمفيش مدى يتقال)",
        "range": "{period}: {value} (المدى من {low} لـ {high})",
        "scored": "الموديل {name}، الخطأ {mae}، نسبة الخطأ {mape}",
        "no_forecast": "مفيش توقع اتعمل.",
        "not_recorded": "مش مسجل",
        "not_available": "غير متاح",
        "all_data": "كل البيانات",
        "page": "صفحة {page} من {pages}",
        "row": "صف",
        "unit": "وحدة",
        "item": "صنف",
        "model_naive": "آخر قيمة مكررة",
        "model_seasonal_naive": "نفس الشهر من السنة اللي فاتت",
        "model_linear_trend": "خط اتجاه مستقيم",
        "model_holt": "تمهيد أسي (مستوى واتجاه)",
        "model_regression": "خط مستقيم مع شهر السنة",
        "note_short_history": (
            "محتاجين {need} شهر تاريخ على الأقل عشان نقيس توقّع. البيانات دي فيها {have}."
        ),
        "note_no_models": "مفيش تاريخ كفاية عشان نقيّم أي موديل.",
        "note_projection": (
            "التوقع تقدير بخطأ مقاس، مش حقيقة. الموديل اتختار لأنه أقل خطأ في آخر "
            "{holdout} شهر ما شافهاش وقت ما اتدرب."
        ),
    },
}


def _labels(language: str) -> dict[str, str]:
    return LABELS.get(language if language in LABELS else "en", LABELS["en"])


# The forecast engine writes its notes in English, and a report freezes its
# figures but not its language: an Arabic report was printing the English
# sentence (final review, PDF pass). The patterns are the engine's own fixed
# sentences, so a match is exact and anything else is left as it came.
NOTE_PATTERNS = (
    (
        re.compile(
            r"^At least (\d+) months of history are needed to measure a forecast\. "
            r"This dataset has (\d+)\.$"
        ),
        "note_short_history",
    ),
    (re.compile(r"^There is not enough history to score any model\.$"), "note_no_models"),
    (
        re.compile(
            r"^A forecast is a projection with a measured error, not a fact\. The model "
            r"was chosen by its error on the last (\d+) months, which it never saw while "
            r"fitting\.$"
        ),
        "note_projection",
    ),
)


def _localised_note(note, words: dict[str, str]) -> str:
    """The forecast note in the report's own language."""

    text = str(note)
    for pattern, key in NOTE_PATTERNS:
        match = pattern.match(text)
        if not match:
            continue
        template = words.get(key)
        if not template:
            return text
        if key == "note_short_history":
            return template.format(need=match.group(1), have=match.group(2))
        if key == "note_projection":
            return template.format(holdout=match.group(1))
        return template
    return text


def _model_name(name, words: dict[str, str]) -> str:
    """A model's name in words, not its code (final review, item 7)."""

    return words.get("model_" + str(name), str(name))


def _plain(value, words: dict[str, str]) -> str:
    """A number the way the page writes it: thousands separated, no empty tail.

    The screen shows 2,047,724.64 and 100, never 2047724.64 or 100.0 (final
    review, item 10). The report used to print the raw float.
    """

    if value is None:
        return words["not_recorded"]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number - round(number)) < 1e-9:
        return "{:,}".format(int(round(number)))
    return "{:,.2f}".format(number)


def _figure(value, unit, words: dict[str, str]) -> str:
    """A number the way a reader expects it: whole numbers without a tail, no bare "money"."""

    if value is None:
        return words["not_available"]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    text = _plain(number, words)
    if unit == "percent":
        return text + "%"
    if unit and unit not in ("money", "ratio"):
        label = {"rows": words["row"], "units": words["unit"], "items": words["item"]}.get(
            str(unit), str(unit)
        )
        if abs(number - 1) < 1e-9 and label.endswith("s") and not label.endswith("ss"):
            label = label[:-1]  # "1 item", not "1 items"
        return text + " " + label
    return text


def render_report(payload: dict, *, report_name: str, generated_at: str, period: str) -> bytes:
    """Draw a report payload as a PDF: summary, KPIs with their definitions, forecast.

    The report is frozen with the language it was generated in, so an Arabic
    report reads in Arabic here too, headings included.
    """

    words = _labels(str(payload.get("language") or "en"))
    if period == "all data":
        period = words["all_data"]
    document = PdfDocument(labels=words)
    document.text("DA.HEMA Intelligence", size=9, color=(0.35, 0.42, 0.55))
    document.space(6)
    document.text(report_name, size=20, bold=True)
    document.space(4)
    document.text(words["dataset"] + str(payload.get("dataset_name", "")), size=11)
    document.text(words["source"] + str(payload.get("source_file", "")), size=11)
    document.text(words["period"] + period, size=11)
    document.text(words["generated"] + generated_at, size=11)
    document.space(6)
    document.rule()

    quality = payload.get("quality") or {}
    document.text(words["quality"], size=13, bold=True)
    document.space(2)
    document.text(
        words["quality_line"].format(
            score=_plain(quality.get("score"), words),
            rows=_plain(quality.get("rows"), words),
            missing=_plain(quality.get("missing_cells"), words),
            duplicate=_plain(quality.get("duplicate_rows"), words),
        ),
        size=10.5,
    )
    document.space(8)

    document.text(words["key_figures"], size=13, bold=True)
    document.space(2)
    document.text(words["key_figures_sub"], size=9.5, color=(0.42, 0.45, 0.5))
    document.space(2)
    for item in payload.get("kpis") or []:
        shown = _figure(item.get("value"), item.get("unit"), words)
        document.text(
            "%s: %s" % (item.get("name") or item.get("label") or item.get("code"), shown),
            size=11,
            bold=True,
        )
        if item.get("definition"):
            document.text(str(item["definition"]), size=9.5, indent=12, color=(0.32, 0.35, 0.42))
        if item.get("formula"):
            document.text(words["formula"] + str(item["formula"]), size=9.5, indent=12, color=(0.32, 0.35, 0.42))
        columns = item.get("columns_used") or item.get("columns") or []
        if isinstance(columns, str):
            columns = [columns]
        if columns:
            document.text(words["columns"] + ", ".join(columns), size=9.5, indent=12, color=(0.32, 0.35, 0.42))
        document.space(4)

    forecast = payload.get("forecast") or {}
    document.space(4)
    document.rule()
    document.text(words["forecast"], size=13, bold=True)
    document.space(2)
    if forecast.get("forecast"):
        document.text(words["model_chosen"] + _model_name(forecast.get("chosen"), words), size=10.5)
        for point in forecast["forecast"]:
            low = point.get("low")
            high = point.get("high")
            shown = _figure(point.get("value"), None, words)
            if low is not None and high is not None and abs(float(high) - float(low)) < 1e-9:
                # A perfectly straight line leaves nothing to spread: say that,
                # rather than printing a range that is not there.
                document.text(
                    words["flat"].format(period=point.get("period"), value=shown),
                    size=10.5,
                    indent=12,
                )
            else:
                document.text(
                    words["range"].format(
                        period=point.get("period"),
                        value=shown,
                        low=_figure(low, None, words),
                        high=_figure(high, None, words),
                    ),
                    size=10.5,
                    indent=12,
                )
        for model in forecast.get("models") or []:
            document.text(
                words["scored"].format(
                    name=_model_name(model.get("name"), words),
                    mae=_plain(model.get("mae"), words),
                    mape=_plain(model.get("mape"), words),
                ),
                size=9.5,
                indent=12,
                color=(0.32, 0.35, 0.42),
            )
    else:
        document.text(
            _localised_note(
                forecast.get("unavailable_reason") or forecast.get("note") or words["no_forecast"],
                words,
            ),
            size=10.5,
        )
    if forecast.get("note"):
        document.space(4)
        document.text(
            _localised_note(forecast["note"], words), size=9.5, color=(0.32, 0.35, 0.42)
        )

    return document.to_bytes(title=report_name)
