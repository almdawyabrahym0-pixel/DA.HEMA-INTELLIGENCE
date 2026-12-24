"""A small PDF writer, written here because the project ships no PDF library.

It produces a real PDF file: a catalogue, pages, a base-14 font (Helvetica, so
nothing has to be embedded), uncompressed content streams, a cross-reference
table and a trailer with the byte offsets the format requires. It is not a
typesetting engine; it draws text lines at coordinates, wraps words to a width
and starts a new page when the page is full.
"""

from __future__ import annotations

from dataclasses import dataclass, field

PAGE_WIDTH = 595.0  # A4 at 72 dpi
PAGE_HEIGHT = 842.0
MARGIN = 54.0
LINE_GAP = 1.45
# Helvetica average glyph width is a little under half the point size; using 0.5
# makes the wrap conservative, which is the safe direction.
CHAR_WIDTH = 0.5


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

    usable = max(1, int(width / (size * CHAR_WIDTH)))
    words = _latin(text).split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if len(candidate) <= usable:
            current = candidate
        else:
            if current:
                lines.append(current)
            while len(word) > usable:  # a single long token
                lines.append(word[:usable])
                word = word[usable:]
            current = word
    if current:
        lines.append(current)
    return lines


@dataclass
class Page:
    commands: list[str] = field(default_factory=list)


class PdfDocument:
    def __init__(self) -> None:
        self.pages: list[Page] = []
        self.y = PAGE_HEIGHT - MARGIN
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
            self.page.commands.append(
                "BT /%s %.2f Tf %.3f %.3f %.3f rg %.2f %.2f Td (%s) Tj ET"
                % (font, size, color[0], color[1], color[2], MARGIN + indent, self.y, _escape(line))
            )
            self.y -= size * LINE_GAP

    def rule(self, color: tuple[float, float, float] = (0.75, 0.78, 0.84)) -> None:
        if self.y < MARGIN:
            self._new_page()
        self.page.commands.append(
            "%.3f %.3f %.3f RG 0.6 w %.2f %.2f m %.2f %.2f l S"
            % (color[0], color[1], color[2], MARGIN, self.y, PAGE_WIDTH - MARGIN, self.y)
        )
        self.y -= 8

    def to_bytes(self, *, title: str, author: str = "DA.HEMA Intelligence") -> bytes:
        objects: list[bytes] = []

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)  # 1-based object number

        font_regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        catalog = add(b"")  # filled in below
        pages_object = add(b"")
        page_ids: list[int] = []

        for index, page in enumerate(self.pages):
            commands = list(page.commands)
            footer = "Page %d of %d" % (index + 1, len(self.pages))
            commands.append(
                "BT /F1 8.5 Tf 0.42 0.45 0.5 rg %.2f %.2f Td (%s) Tj ET"
                % (MARGIN, MARGIN - 24, _escape(footer))
            )
            commands.append(
                "BT /F1 8.5 Tf 0.42 0.45 0.5 rg %.2f %.2f Td (%s) Tj ET"
                % (MARGIN, MARGIN - 36, _escape(author))
            )
            stream = "\n".join(commands).encode("cp1252", "replace")
            content_id = add(
                b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
            )
            page_ids.append(
                add(
                    (
                        "<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.0f %.0f] "
                        "/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> /Contents %d 0 R >>"
                        % (pages_object, PAGE_WIDTH, PAGE_HEIGHT, font_regular, font_bold, content_id)
                    ).encode()
                )
            )

        kids = " ".join("%d 0 R" % pid for pid in page_ids).encode()
        objects[pages_object - 1] = (
            b"<< /Type /Pages /Count " + str(len(page_ids)).encode() + b" /Kids [" + kids + b"] >>"
        )
        objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_object

        info_id = add(
            b"<< /Title (" + _escape(_latin(title)).encode("cp1252") + b") /Producer (DA.HEMA Intelligence) >>"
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


def _figure(value, unit) -> str:
    """A number the way a reader expects it: whole numbers without a tail, no bare "money"."""

    if value is None:
        return "Not available"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    text = ("%d" % number) if abs(number - round(number)) < 1e-9 else ("%.2f" % number)
    if unit and unit not in ("money", "ratio"):
        label = str(unit)
        if abs(number - 1) < 1e-9 and label.endswith("s") and not label.endswith("ss"):
            label = label[:-1]  # "1 item", not "1 items"
        return text + " " + label
    return text


def render_report(payload: dict, *, report_name: str, generated_at: str, period: str) -> bytes:
    """Draw a report payload as a PDF: summary, KPIs with their definitions, forecast."""

    document = PdfDocument()
    document.text("DA.HEMA Intelligence", size=9, color=(0.35, 0.42, 0.55))
    document.space(6)
    document.text(report_name, size=20, bold=True)
    document.space(4)
    document.text("Dataset: " + str(payload.get("dataset_name", "")), size=11)
    document.text("Source file: " + str(payload.get("source_file", "")), size=11)
    document.text("Period: " + period, size=11)
    document.text("Generated: " + generated_at, size=11)
    document.space(6)
    document.rule()

    quality = payload.get("quality") or {}
    document.text("Data quality", size=13, bold=True)
    document.space(2)
    document.text(
        "Quality score %s · rows %s · missing cells %s · duplicate rows %s"
        % (
            quality.get("score", "not recorded"),
            quality.get("rows", "not recorded"),
            quality.get("missing_cells", "not recorded"),
            quality.get("duplicate_rows", "not recorded"),
        ),
        size=10.5,
    )
    document.space(8)

    document.text("Key figures", size=13, bold=True)
    document.space(2)
    document.text("Each figure carries the definition and the formula it came from.", size=9.5, color=(0.42, 0.45, 0.5))
    document.space(2)
    for item in payload.get("kpis") or []:
        shown = _figure(item.get("value"), item.get("unit"))
        document.text("%s: %s" % (item.get("label") or item.get("code"), shown), size=11, bold=True)
        if item.get("definition"):
            document.text(str(item["definition"]), size=9.5, indent=12, color=(0.32, 0.35, 0.42))
        if item.get("formula"):
            document.text("Formula: " + str(item["formula"]), size=9.5, indent=12, color=(0.32, 0.35, 0.42))
        columns = item.get("columns") or []
        if columns:
            document.text("Columns: " + ", ".join(columns), size=9.5, indent=12, color=(0.32, 0.35, 0.42))
        document.space(4)

    forecast = payload.get("forecast") or {}
    document.space(4)
    document.rule()
    document.text("Forecast", size=13, bold=True)
    document.space(2)
    if forecast.get("forecast"):
        document.text("Model chosen: " + str(forecast.get("chosen")), size=10.5)
        for point in forecast["forecast"]:
            low = point.get("low")
            high = point.get("high")
            shown = _figure(point.get("value"), None)
            if low is not None and high is not None and abs(float(high) - float(low)) < 1e-9:
                # A perfectly straight line leaves nothing to spread: say that,
                # rather than printing a range that is not there.
                document.text(
                    "%s: %s (the fitted line is straight, so it gives no spread to quote)"
                    % (point.get("period"), shown),
                    size=10.5,
                    indent=12,
                )
            else:
                document.text(
                    "%s: %s (range %s to %s)"
                    % (
                        point.get("period"),
                        shown,
                        _figure(low, None),
                        _figure(high, None),
                    ),
                    size=10.5,
                    indent=12,
                )
        for model in forecast.get("models") or []:
            document.text(
                "Scored model %s · error %s · error %% %s"
                % (model.get("name"), model.get("mae"), model.get("mape")),
                size=9.5,
                indent=12,
                color=(0.32, 0.35, 0.42),
            )
    else:
        document.text(
            str(forecast.get("unavailable_reason") or forecast.get("note") or "No forecast was produced."),
            size=10.5,
        )
    if forecast.get("note"):
        document.space(4)
        document.text(str(forecast["note"]), size=9.5, color=(0.32, 0.35, 0.42))

    return document.to_bytes(title=report_name)
