"""Just enough of a TrueType reader to embed a font in a PDF.

The PDF writer has no library behind it, so the parts of a font file a PDF
needs are read here: the glyph a character maps to, how wide that glyph is, and
the few numbers the font descriptor has to state. The whole file is embedded
(the format allows it), which keeps the writer simple and means a reader never
has to download anything to see an Arabic page.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass


class FontError(ValueError):
    """The file is not a font this reader can use."""


@dataclass
class TrueTypeFont:
    data: bytes
    units_per_em: int
    ascent: int
    descent: int
    bbox: tuple[int, int, int, int]
    advances: list[int]
    cmap: dict[int, int]
    name: str

    @property
    def scale(self) -> float:
        return 1000.0 / self.units_per_em

    def glyph(self, character: str) -> int:
        """The glyph id for a character, or 0 when the font has no glyph for it."""

        return self.cmap.get(ord(character), 0)

    def width(self, glyph: int, size: float) -> float:
        """How far the pen moves after drawing ``glyph`` at ``size`` points."""

        if not self.advances:
            return size * 0.5
        index = glyph if glyph < len(self.advances) else len(self.advances) - 1
        return self.advances[index] * self.scale / 1000.0 * size

    def pdf_width(self, glyph: int) -> int:
        """The advance in 1000-unit text space, which is what /W wants."""

        if not self.advances:
            return 500
        index = glyph if glyph < len(self.advances) else len(self.advances) - 1
        return int(round(self.advances[index] * self.scale))


def _tables(data: bytes) -> dict[str, tuple[int, int]]:
    if len(data) < 12:
        raise FontError("The file is too short to be a font.")
    count = struct.unpack(">H", data[4:6])[0]
    tables: dict[str, tuple[int, int]] = {}
    for index in range(count):
        start = 12 + index * 16
        tag = data[start:start + 4].decode("latin-1")
        offset, length = struct.unpack(">II", data[start + 8:start + 16])
        tables[tag] = (offset, length)
    return tables


def _cmap(data: bytes, offset: int) -> dict[int, int]:
    count = struct.unpack(">H", data[offset + 2:offset + 4])[0]
    subtables: list[tuple[int, int, int]] = []
    for index in range(count):
        platform, encoding, sub = struct.unpack(
            ">HHI", data[offset + 4 + index * 8:offset + 12 + index * 8]
        )
        start = offset + sub
        if start + 2 > len(data):
            continue
        format_ = struct.unpack(">H", data[start:start + 2])[0]
        subtables.append((format_, platform, start))
    # Unicode first (platform 3 / encoding 1 or 10, platform 0), then anything.
    subtables.sort(key=lambda item: (item[1] not in (0, 3), item[0] not in (4, 12)))
    for format_, _platform, start in subtables:
        if format_ == 4:
            return _cmap_format4(data, start)
        if format_ == 12:
            return _cmap_format12(data, start)
    return {}


def _cmap_format4(data: bytes, start: int) -> dict[int, int]:
    seg_x2 = struct.unpack(">H", data[start + 6:start + 8])[0]
    segments = seg_x2 // 2
    ends_at = start + 14
    ends = struct.unpack(">%dH" % segments, data[ends_at:ends_at + seg_x2])
    starts_at = ends_at + seg_x2 + 2
    starts = struct.unpack(">%dH" % segments, data[starts_at:starts_at + seg_x2])
    deltas_at = starts_at + seg_x2
    deltas = struct.unpack(">%dh" % segments, data[deltas_at:deltas_at + seg_x2])
    ranges_at = deltas_at + seg_x2
    ranges = struct.unpack(">%dH" % segments, data[ranges_at:ranges_at + seg_x2])
    mapping: dict[int, int] = {}
    for index in range(segments):
        for code in range(starts[index], min(ends[index], 0xFFFF) + 1):
            if ranges[index] == 0:
                glyph = (code + deltas[index]) & 0xFFFF
            else:
                address = ranges_at + index * 2 + ranges[index] + (code - starts[index]) * 2
                if address + 2 > len(data):
                    continue
                glyph = struct.unpack(">H", data[address:address + 2])[0]
                if glyph:
                    glyph = (glyph + deltas[index]) & 0xFFFF
            if glyph:
                mapping[code] = glyph
    return mapping


def _cmap_format12(data: bytes, start: int) -> dict[int, int]:
    groups = struct.unpack(">I", data[start + 12:start + 16])[0]
    mapping: dict[int, int] = {}
    for index in range(groups):
        base = start + 16 + index * 12
        first, last, glyph = struct.unpack(">III", data[base:base + 12])
        for code in range(first, last + 1):
            mapping[code] = glyph + (code - first)
    return mapping


def load(data: bytes, name: str = "NotoSansArabic") -> TrueTypeFont:
    """Read the parts of a TrueType file that a PDF needs."""

    tables = _tables(data)
    for required in ("head", "hhea", "hmtx", "cmap"):
        if required not in tables:
            raise FontError("The font has no '" + required + "' table.")
    head_at = tables["head"][0]
    units_per_em = struct.unpack(">H", data[head_at + 18:head_at + 20])[0] or 1000
    bbox = struct.unpack(">hhhh", data[head_at + 36:head_at + 44])
    hhea_at = tables["hhea"][0]
    ascent, descent = struct.unpack(">hh", data[hhea_at + 4:hhea_at + 8])
    metrics = struct.unpack(">H", data[hhea_at + 34:hhea_at + 36])[0]

    # hmtx holds (advanceWidth, leftSideBearing) per glyph: the advance is every
    # other 16-bit word, not the first N words.
    hmtx_at, hmtx_length = tables["hmtx"]
    advances = [
        struct.unpack(">H", data[hmtx_at + index * 4:hmtx_at + index * 4 + 2])[0]
        for index in range(metrics)
        if hmtx_at + index * 4 + 2 <= len(data)
    ]
    if not advances and hmtx_length >= 2:
        advances = [struct.unpack(">H", data[hmtx_at:hmtx_at + 2])[0]]

    cmap_at = tables["cmap"][0]
    return TrueTypeFont(
        data=data,
        units_per_em=units_per_em,
        ascent=ascent,
        descent=descent,
        bbox=bbox,
        advances=advances,
        cmap=_cmap(data, cmap_at),
        name=name,
    )
