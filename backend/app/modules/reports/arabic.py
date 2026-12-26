"""Arabic text, ready to be drawn by a PDF writer that has no shaping engine.

Two things have to happen before a glyph can be placed on a page:

* **Shaping** - Arabic letters change shape with their neighbours. The writer
  has no OpenType engine, so the letters are mapped onto the Arabic
  Presentation Forms block (U+FE70-U+FEFF), which the bundled Noto Sans Arabic
  carries: a letter takes its isolated, final, initial or medial form depending
  on what is on each side of it, and lam + alef becomes one ligature.

* **Direction** - Arabic runs right to left. A line is split into runs, each run
  is drawn in visual order (right to left for Arabic, left to right for Latin
  and for numbers), and a right-to-left line is aligned to the right margin.

Numbers keep their own order inside an Arabic line, so "تقرير QA - ديسمبر 2026"
reads as Arabic with the Latin and the year the right way round.
"""

from __future__ import annotations

# base letter -> (isolated, final, initial, medial); None where a form does not
# exist. Every one of these code points is in the Arabic Presentation Forms-B
# block, which is what makes them drawable without a shaping engine.
FORMS: dict[str, tuple[str | None, str | None, str | None, str | None]] = {
    "\u0621": ("\ufe80", None, None, None),           # ء
    "\u0622": ("\ufe81", "\ufe82", None, None),        # آ
    "\u0623": ("\ufe83", "\ufe84", None, None),        # أ
    "\u0624": ("\ufe85", "\ufe86", None, None),        # ؤ
    "\u0625": ("\ufe87", "\ufe88", None, None),        # إ
    "\u0626": ("\ufe89", "\ufe8a", "\ufe8b", "\ufe8c"),  # ئ
    "\u0627": ("\ufe8d", "\ufe8e", None, None),        # ا
    "\u0628": ("\ufe8f", "\ufe90", "\ufe91", "\ufe92"),  # ب
    "\u0629": ("\ufe93", "\ufe94", None, None),        # ة
    "\u062a": ("\ufe95", "\ufe96", "\ufe97", "\ufe98"),  # ت
    "\u062b": ("\ufe99", "\ufe9a", "\ufe9b", "\ufe9c"),  # ث
    "\u062c": ("\ufe9d", "\ufe9e", "\ufe9f", "\ufea0"),  # ج
    "\u062d": ("\ufea1", "\ufea2", "\ufea3", "\ufea4"),  # ح
    "\u062e": ("\ufea5", "\ufea6", "\ufea7", "\ufea8"),  # خ
    "\u062f": ("\ufea9", "\ufeaa", None, None),        # د
    "\u0630": ("\ufeab", "\ufeac", None, None),        # ذ
    "\u0631": ("\ufead", "\ufeae", None, None),        # ر
    "\u0632": ("\ufeaf", "\ufeb0", None, None),        # ز
    "\u0633": ("\ufeb1", "\ufeb2", "\ufeb3", "\ufeb4"),  # س
    "\u0634": ("\ufeb5", "\ufeb6", "\ufeb7", "\ufeb8"),  # ش
    "\u0635": ("\ufeb9", "\ufeba", "\ufebb", "\ufebc"),  # ص
    "\u0636": ("\ufebd", "\ufebe", "\ufebf", "\ufec0"),  # ض
    "\u0637": ("\ufec1", "\ufec2", "\ufec3", "\ufec4"),  # ط
    "\u0638": ("\ufec5", "\ufec6", "\ufec7", "\ufec8"),  # ظ
    "\u0639": ("\ufec9", "\ufeca", "\ufecb", "\ufecc"),  # ع
    "\u063a": ("\ufecd", "\ufece", "\ufecf", "\ufed0"),  # غ
    "\u0640": ("\u0640", "\u0640", "\u0640", "\u0640"),  # ـ tatweel
    "\u0641": ("\ufed1", "\ufed2", "\ufed3", "\ufed4"),  # ف
    "\u0642": ("\ufed5", "\ufed6", "\ufed7", "\ufed8"),  # ق
    "\u0643": ("\ufed9", "\ufeda", "\ufedb", "\ufedc"),  # ك
    "\u0644": ("\ufedd", "\ufede", "\ufedf", "\ufee0"),  # ل
    "\u0645": ("\ufee1", "\ufee2", "\ufee3", "\ufee4"),  # م
    "\u0646": ("\ufee5", "\ufee6", "\ufee7", "\ufee8"),  # ن
    "\u0647": ("\ufee9", "\ufeea", "\ufeeb", "\ufeec"),  # ه
    "\u0648": ("\ufeed", "\ufeee", None, None),        # و
    "\u0649": ("\ufeef", "\ufef0", None, None),        # ى
    "\u064a": ("\ufef1", "\ufef2", "\ufef3", "\ufef4"),  # ي
}

# lam followed by one of these alefs is a single glyph.
LAM_ALEF: dict[str, tuple[str, str]] = {
    "\u0622": ("\ufef5", "\ufef6"),
    "\u0623": ("\ufef7", "\ufef8"),
    "\u0625": ("\ufef9", "\ufefa"),
    "\u0627": ("\ufefb", "\ufefc"),
}

# Letters that join only to the one before them, so they never take an initial
# or medial form.
RIGHT_JOINING = set("\u0621\u0622\u0623\u0624\u0625\u0627\u0629\u062f\u0630\u0631\u0632\u0648\u0649")

# Marks that sit on a letter: they are dropped, because placing them needs mark
# positioning, and a dropped mark reads better than a mark on the wrong glyph.
MARKS = set("\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0653\u0654\u0655\u0670")

ARABIC_RANGES = (
    (0x0600, 0x06FF),
    (0x0750, 0x077F),
    (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF),
    (0xFE70, 0xFEFF),
)


def is_arabic(character: str) -> bool:
    code = ord(character)
    return any(start <= code <= end for start, end in ARABIC_RANGES)


def has_arabic(text: str) -> bool:
    return any(is_arabic(character) for character in (text or ""))


def _joinable_before(character: str | None) -> bool:
    """Can this letter connect to the letter that follows it?"""

    if not character or character not in FORMS:
        return False
    return character not in RIGHT_JOINING


def _joinable_after(character: str | None) -> bool:
    """Can this letter accept a connection from the letter before it?"""

    return bool(character) and character in FORMS and character != "\u0621"


ARABIC_INDIC = {chr(0x0660 + digit): str(digit) for digit in range(10)}
ARABIC_INDIC.update({chr(0x06F0 + digit): str(digit) for digit in range(10)})


def _ascii_digit(character: str) -> str:
    """Arabic-Indic digits as ASCII digits.

    The embedded font carries no glyph for ٠-٩, so a title with ١٢٢٧ printed as
    "????" on the page (smoke test, item 5). The reader still sees the number,
    and it copies out as digits.
    """

    return ARABIC_INDIC.get(character, character)


def shape(text: str) -> list[tuple[str, str]]:
    """The drawable glyphs of ``text``, each with the letter it came from.

    Returns pairs of (glyph character, original letter). The original letter is
    what the PDF's ToUnicode table maps back to, so copied text is the text
    that was written, not its presentation forms.
    """

    characters = [_ascii_digit(character) for character in (text or "") if character not in MARKS]
    shaped: list[tuple[str, str]] = []
    # Whether the previous glyph connects to the one after it. A lam-alef
    # ligature does, even though the alef inside it would not on its own.
    connects_back = False
    index = 0
    while index < len(characters):
        character = characters[index]
        following = characters[index + 1] if index + 1 < len(characters) else None

        if character == "\u0644" and following in LAM_ALEF:
            isolated, final = LAM_ALEF[following]
            # One glyph, two letters: the ToUnicode entry has to carry both, or
            # copying the page turns «الأول» into «الول» (sweep item 8).
            shaped.append((final if connects_back else isolated, character + following))
            connects_back = True
            index += 2
            continue

        forms = FORMS.get(character)
        if forms is None:
            shaped.append((character, character))
            connects_back = False
            index += 1
            continue

        joined_before = connects_back and character != "\u0621"
        joined_after = _joinable_after(following) and character not in RIGHT_JOINING
        if joined_before and joined_after and forms[3]:
            glyph = forms[3]
        elif joined_before and forms[1]:
            glyph = forms[1]
        elif joined_after and forms[2]:
            glyph = forms[2]
        else:
            glyph = forms[0]
        shaped.append((glyph or character, character))
        connects_back = character not in RIGHT_JOINING
        index += 1
    return shaped


def _kind(character: str) -> str:
    """``rtl``, ``ltr`` or ``neutral`` for one character.

    A ligature's base is two letters (lam + alef), so only the first decides
    the direction.
    """

    character = character[:1] if character else character
    # Digits first: Arabic-Indic digits (٠-٩) live inside the Arabic ranges, so
    # checking the script first made a year in a title print backwards
    # ("١٢٢٧" came out "٧٢٢١") — smoke test, item 5.
    if character.isdigit():
        return "ltr"
    if is_arabic(character):
        return "rtl"
    if "a" <= character.lower() <= "z":
        return "ltr"
    return "neutral"


def _group(shaped: list[tuple[str, str]]) -> list[tuple[bool, list[tuple[str, str]], bool]]:
    """Group shaped glyphs into runs of one direction, in reading order.

    A space stays inside its run when the next word runs the same way, and
    becomes a flag on the run when the direction changes at that point: an
    Arabic run carries its own word spaces, and the writer puts a gap between
    runs that face different ways. Attaching every space to a run put it on the
    wrong side of the next word, which printed "Dataset: مبيعات2026".
    """

    def next_kind(start: int) -> str | None:
        """The direction of the next strong character, past spaces and marks."""

        for position in range(start, len(shaped)):
            base = shaped[position][1]
            if base == " ":
                continue
            kind = _kind(base) if base else "neutral"
            if kind == "neutral":
                continue
            return kind
        return None

    pieces: list[tuple[bool, list[tuple[str, str]], bool]] = []
    for index, (glyph, base) in enumerate(shaped):
        if base == " ":
            following = next_kind(index + 1)
            if pieces and following is not None and pieces[-1][0] == (following == "rtl"):
                is_rtl, chunk, space = pieces[-1]
                pieces[-1] = (is_rtl, chunk + [(glyph, base)], space)
            elif pieces:
                is_rtl, chunk, _space = pieces[-1]
                pieces[-1] = (is_rtl, chunk, True)
            continue
        kind = _kind(base) if base else "neutral"
        if kind == "neutral":
            if pieces:
                is_rtl, chunk, space = pieces[-1]
                pieces[-1] = (is_rtl, chunk + [(glyph, base)], space)
            else:
                pieces.append((False, [(glyph, base)], False))
            continue
        is_rtl = kind == "rtl"
        if pieces and pieces[-1][0] is is_rtl:
            previous_rtl, chunk, space = pieces[-1]
            pieces[-1] = (previous_rtl, chunk + [(glyph, base)], space)
        else:
            pieces.append((is_rtl, [(glyph, base)], False))
    return pieces


def is_rtl_line(text: str) -> bool:
    """A line is right to left when its first strong character is Arabic."""

    for character in text or "":
        kind = _kind(character)
        if kind == "rtl":
            return True
        if kind == "ltr":
            return False
    return False


def visual(text: str) -> list[tuple[bool, list[tuple[str, str]], bool]]:
    """The glyphs of ``text`` in the order they are drawn, left to right.

    Each run is (is_arabic, [(glyph, original letter), ...], space_after). An
    Arabic run is reversed, because the page is drawn left to right while
    Arabic is read right to left; a Latin run keeps its own order, so a year or
    a name inside an Arabic line is not printed backwards.
    """

    pieces = _group(shape(text))
    if is_rtl_line(text):
        pieces = list(reversed(pieces))
        # The gap belongs after a run, so in reversed order it moves to the run
        # that is now to its left.
        shifted: list[tuple[bool, list[tuple[str, str]], bool]] = []
        for index, (is_rtl, chunk, space) in enumerate(pieces):
            following = pieces[index + 1][2] if index + 1 < len(pieces) else False
            shifted.append((is_rtl, chunk, following))
        pieces = shifted
    return [
        (is_rtl, list(reversed(chunk)) if is_rtl else chunk, space)
        for is_rtl, chunk, space in pieces
    ]
