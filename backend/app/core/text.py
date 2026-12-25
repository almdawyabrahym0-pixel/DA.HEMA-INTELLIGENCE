"""The sentences the server writes, in the reader's language.

Every KPI card, forecast note, reorder note, scenario comparison, quality issue
and detection note is written in Python, not in the browser, so each one needs
an Arabic version beside the English one. A sentence with no entry is returned
unchanged: never blank, never a key.
"""

from __future__ import annotations

import re
from typing import Any

ARABIC: dict[str, str] = {
    # forecast
    "Both sides were recomputed now, from the data as it stands, not from a stored result.":
        "الطرفين اتحسبوا دلوقتي من البيانات زي ما هي، مش من نتيجة محفوظة.",
    # optimisation
    "The solver did not reach an optimum, so no quantities are proposed.":
        "الحلّال ما وصلش لحل أمثل، فمفيش كميات مقترحة.",
    "The solver returned an optimum and the plan below is that optimum rounded down to whole units. "
    "Quantities are a recommendation, not an instruction; nothing is ordered until a person approves it.":
        "الحلّال رجّع حل أمثل، والخطة اللي تحت هي الحل ده مقرّب لأقل عدد صحيح. الكميات توصية مش أمر، "
        "ومفيش حاجة بتتطلب قبل ما حد يوافق عليها.",
    # decisions
    "Detection proposes; it never approves. A proposal already open for the same item is "
    "not created again, so running this twice does not duplicate the list.":
        "الكشف بيقترح بس، وعمره ما بيوافق. المقترح المفتوح لنفس الصنف مش بيتكرر، فلو شغّلته مرتين "
        "القايمة مش هتتكرر.",
    # data quality
    "This row repeats an earlier row exactly.": "الصف ده مكرر حرفيًا لصف قبل كده.",
    "The file has a header but no data rows.": "الملف فيه عناوين أعمدة بس، ومفيش صفوف بيانات.",
    # alerts and decisions that report a skip
    "already open": "مفتوح بالفعل",
}

ARABIC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # forecast: at least N months needed, the dataset has M
    (re.compile(r"^At least (\d+) months of history are needed to measure a forecast\. "
                r"This dataset has (\d+)\.$"),
     "محتاجين {0} شهر تاريخ على الأقل عشان نقيس توقّع. البيانات دي فيها {1}."),
    # reorder: the service-level sentence
    (re.compile(r"^Demand is measured per period from the dataset, so sigma is the spread between "
                r"periods\. A service level of (.+) means stock is expected to cover demand in "
                r"\1 of lead-time cycles, not in every one\.$"),
     "الطلب بيتقاس لكل فترة من البيانات، فـ sigma هي الفرق بين الفترات. مستوى الخدمة {0} معناه إن "
     "المخزون المفروض يغطي الطلب في {0} من دورات مدة التوريد، مش في كل مرة."),
    # optimisation: how demand was read
    (re.compile(r"^Expected demand is the total quantity sold in the file, multiplied by the periods "
                r"setting \((.+)\); the shortfall is that demand minus the last stock figure recorded "
                r"for the item\.$"),
     "الطلب المتوقع هو إجمالي الكمية المبيعة في الملف مضروب في إعداد الفترات ({0})؛ والنقص هو الطلب "
     "ده ناقص آخر رقم مخزون مسجل للصنف."),
    # quality: a column that is empty everywhere
    (re.compile(r"^The column '(.+)' is empty in every row\.$"),
     "العمود '{0}' فاضي في كل الصفوف."),
    # quality: how many rows have no value in a column
    (re.compile(r"^(\d+) of (\d+) rows have no value in '(.+)' \((\d+)%\)\.$"),
     "{0} من {1} صف مفيهمش قيمة في '{2}' ({3}%)."),
    # quality: a column that mixes types
    (re.compile(r"^The column '(.+)' mixes numbers, dates or text, so it cannot be treated as one type\.$"),
     "العمود '{0}' فيه أرقام وتواريخ ونصوص مخلوطة، فمينفعش يتعامل كنوع واحد."),
    # quality: negative values
    (re.compile(r"^(\d+) rows in '(.+)' are negative\.$"),
     "{0} صف في '{1}' قيمتهم سالبة."),
)


def localise(text: Any, lang: str = "en") -> Any:
    """The same sentence in the reader's language, or the English one."""

    if lang != "ar" or not isinstance(text, str):
        return text
    if text in ARABIC:
        return ARABIC[text]
    for pattern, template in ARABIC_PATTERNS:
        match = pattern.match(text)
        if match:
            return template.format(*match.groups())
    return text


def localise_payload(value: Any, lang: str = "en") -> Any:
    """Walk a response body and translate every sentence that has a translation.

    Only the sentences in the catalogue change; everything else (column names,
    codes, numbers, user text) is returned exactly as it was.
    """

    if lang != "ar":
        return value
    if isinstance(value, str):
        return localise(value, lang)
    if isinstance(value, list):
        return [localise_payload(item, lang) for item in value]
    if isinstance(value, dict):
        return {key: localise_payload(item, lang) for key, item in value.items()}
    return value


def lang_from(cookies: Any) -> str:
    """The language the page is showing, from the cookie the page sends."""

    try:
        value = cookies.get("dahema_lang") or ""
    except Exception:  # noqa: BLE001 - a request without cookies is English
        value = ""
    return "ar" if str(value).lower().startswith("ar") else "en"
