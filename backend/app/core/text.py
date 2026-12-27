"""The sentences the server writes, in the reader's language.

Every KPI card, forecast note, reorder note, scenario comparison, quality issue
and detection note is written in Python, not in the browser, so each one needs
an Arabic version beside the English one. A sentence with no entry is returned
unchanged: never blank, never a key.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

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
    # forecast: the note under a scored forecast
    (re.compile(r"^A forecast is a projection with a measured error, not a fact\. "
                r"The model was chosen by its error on the last (\d+) months, which it never "
                r"saw while fitting\.$"),
     "التوقع تقدير بخطأ مقاس، مش حقيقة. الموديل اتختار لأنه أقل خطأ في آخر {0} شهر ما شافهاش "
     "وقت ما اتدرب."),
    # forecast: not enough history to score anything
    (re.compile(r"^There is not enough history to score any model\.$"),
     "مفيش تاريخ كفاية لتقييم أي موديل."),
    # reorder: no usable period column, so the spread comes from the item's lines
    (re.compile(r"^This dataset has no usable period column, so sigma is the spread of each "
                r"item's own lines rather than the spread between periods\. A service level of "
                r"(.+) means stock is expected to cover demand in \1 of lead-time cycles, not "
                r"in every one\.$"),
     "الملف ده مفيهوش عمود فترة ينفع، فـ sigma هي الفرق بين سطور الصنف نفسه مش بين الفترات. "
     "مستوى الخدمة {0} معناه إن المخزون المفروض يغطي الطلب في {0} من دورات مدة التوريد، مش في كل مرة."),
    # reorder: the columns the calculation needs and the dataset does not have
    (re.compile(r"^This dataset has no (item|quantity)( and no (item|quantity))? column, "
                r"so a reorder point cannot be computed\.$"),
     "الملف ده مفيهوش عمود {0}، فمش هنقدر نحسب نقطة إعادة طلب."),
    # optimisation: a role the plan needs and the dataset does not have
    (re.compile(r"^This model needs a (\w+) column\. Map one on the dataset page first\.$"),
     "الموديل ده محتاج عمود {0}. حدده من صفحة الملف الأول."),
)


# The words a formula puts in quotes are business roles, not the reader's own
# column names, so the Arabic sentence names them in Arabic. A column the
# reader named themselves is left exactly as they named it.
ROLE_WORDS: dict[str, str] = {
    "item": "الصنف",
    "revenue": "الإيرادات",
    "sales": "المبيعات",
    "cost": "التكلفة",
    "unit_cost": "تكلفة الوحدة",
    "total_cost": "إجمالي التكلفة",
    "quantity": "الكمية",
    "units": "الوحدات",
    "stock": "المخزون",
    "product": "الصنف",
    "sku": "الصنف",
    "date": "التاريخ",
    "region": "المنطقة",
}


def role_words(text: str) -> str:
    """Name the business roles in Arabic, and leave the reader's own columns alone."""

    for english, arabic in ROLE_WORDS.items():
        text = text.replace("'" + english + "'", "'" + arabic + "'")
    return re.sub(
        r"(عمود )([A-Za-z_][A-Za-z0-9_]*)",
        lambda match: match.group(1) + ROLE_WORDS.get(match.group(2).lower(), match.group(2)),
        text,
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
            return role_words(template.format(*match.groups()))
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


# --- the error envelope ------------------------------------------------------
# A validation failure or a refused request shows its message to the reader, so
# the messages the API raises need an Arabic version too (BUG-QA-004). The
# envelope itself does not change: code, message, request_id and details stay.
ARABIC.update({
    "Request validation failed": "التحقق من الطلب فشل.",
    "Not Found": "مش موجود.",
    "missing bearer token": "محتاج تسجيل دخول.",
    "missing or invalid CSRF token": "التوكن مش موجود أو غلط.",
    "invalid email or password": "البريد أو كلمة السر غلط.",
    "This installation already has an account. Sign in instead.":
        "التنصيب ده فيه حساب بالفعل. سجّل الدخول.",
    "Too many sign-in attempts. Wait a few minutes and try again.":
        "محاولات دخول كتير. استنى شوية وجرّب تاني.",
    "Too many reset requests. Wait a few minutes and try again.":
        "طلبات تغيير كلمة سر كتير. استنى شوية وجرّب تاني.",
    "Too many sign-ups from here. Wait a few minutes and try again.":
        "تسجيلات كتير من هنا. استنى شوية وجرّب تاني.",
    "That does not look like an email address.": "ده مش شكل بريد إلكتروني.",
    "Both addresses must look like email addresses.": "العنوانين لازم يكونوا بريد إلكتروني.",
    "Dates must be in YYYY-MM-DD format.": "التواريخ لازم تكون بصيغة YYYY-MM-DD.",
    "The start date must be on or before the end date.":
        "تاريخ البداية لازم يكون قبل تاريخ النهاية أو زيه.",
    "The file is too large.": "الملف كبير أوي.",
    "no order for this decision": "مفيش طلب مرتبط بالقرار ده.",
    "Dataset not found.": "الملف مش موجود.",
    "Decision not found.": "القرار مش موجود.",
    "Report not found.": "التقرير مش موجود.",
    "Invitation not found.": "الدعوة مش موجودة.",
    "An account already exists for that address.": "فيه حساب بالفعل بالبريد ده.",
    "That person is already a member of this organisation.":
        "الشخص ده عضو في المؤسسة بالفعل.",
    "A name is required for a saved view.": "لازم اسم للعرض المحفوظ.",
    "A webhook needs at least one event.": "الويب هوك محتاج حدث واحد على الأقل.",
    "A webhook URL must start with http:// or https://.":
        "لينك الويب هوك لازم يبدأ بـ http:// أو https://.",
    "A webhook URL needs a host.": "لينك الويب هوك محتاج اسم سيرفر.",
    "A schedule needs at least one valid email address.":
        "الجدول محتاج بريد إلكتروني صحيح واحد على الأقل.",
    "Choose at least one cleaning rule.": "اختار قاعدة تنظيف واحدة على الأقل.",
    "The budget must be greater than zero.": "الميزانية لازم تكون أكبر من صفر.",
    "Scope must be read or write.": "الصلاحية لازم تكون read أو write.",
    "Nothing changed, so there is nothing to record.": "مفيش حاجة اتغيرت، فمفيش حاجة تتسجل.",
    "No item codes were found in this dataset.": "مفيش أكواد أصناف في الملف ده.",
    "A dataset must keep at least one column.": "الملف لازم يفضل فيه عمود واحد على الأقل.",
    "A new column name is required.": "لازم اسم عمود جديد.",
    "A value is required to fill with a constant.": "لازم قيمة تتحط في الخلايا الفاضية.",
    "A KPI needs a target, or it cannot be judged.": "المؤشر محتاج هدف، وإلا مينفعش نحكم عليه.",
    "A network database needs a host.": "قاعدة بيانات على الشبكة محتاجة اسم سيرفر.",
    "Give a table name or a query to read.": "قول اسم جدول أو استعلام نقراه.",
    "Give one statement, not several.": "استعلام واحد بس، مش كذا واحد.",
    "Filters must be a list.": "الفلاتر لازم تكون قايمة.",
    "Each filter must be an object.": "كل فلتر لازم يكون كائن.",
    "Say which column a row must fill to be kept.": "قول الصف لازم يملأ أنهي عمود عشان يفضل.",
    "Say who the decision is assigned to.": "قول القرار متسند لمين.",
    "Ownership is transferred, not invited.": "الملكية بتتنقل، مش بتتدعى.",
    # pydantic's own validation messages
    "Field required": "الحقل مطلوب.",
    "Input should be a valid string": "لازم يكون نص.",
    "Input should be a valid integer": "لازم يكون رقم صحيح.",
    "Input should be a valid number": "لازم يكون رقم.",
    "Input should be a valid boolean": "لازم تكون قيمة صح أو خطأ.",
    "Input should be a valid list": "لازم تكون قايمة.",
    "Input should be a valid dictionary or object": "لازم يكون كائن.",
    # sweep round two: a file that is not business data, and the notification
    # a decision sends
    "This file does not look like business data: no column holds a number or a "
    "date, and no column repeats a value. Check that it is the file you meant to import.":
        "الملف ده مش باين عليه إنه بيانات أعمال: مفيش عمود فيه أرقام ولا تواريخ، ومفيش عمود "
        "بتتكرر فيه نفس القيمة. اتأكد إنه الملف اللي كنت عايز ترفعه.",
    "The cost looks misread: it is under 1% of revenue. Check whether the cost column is the cost of one unit or the whole line, and set it in the column mapping.":
        "التكلفة شكلها متقروة غلط: أقل من ١٪ من الإيراد. اتأكد إن عمود التكلفة بتاع الوحدة الواحدة ولا بتاع السطر كله، وظبطها من ربط الأعمدة.",
    "The cost looks misread: it is over 90% margin. Check whether the cost column is the cost of one unit or the whole line, and set it in the column mapping.":
        "التكلفة شكلها متقروة غلط: الهامش فوق ٩٠٪. اتأكد إن عمود التكلفة بتاع الوحدة الواحدة ولا بتاع السطر كله، وظبطها من ربط الأعمدة.",
    "That email address is not valid.": "الإيميل ده مش صحيح. اتأكد منه وجرب تاني.",
    "The supplier email address is not valid. Check it and try again.":
        "إيميل المورد مش صحيح. اتأكد منه وجرب تاني.",
    "A decision is waiting for your approval": "فيه قرار مستني موافقتك",
    "Kind": "النوع",
    "Proposed": "مقترح",
    "Open the decisions page to approve or reject it. Nothing is ordered until a "
    "person with approval rights accepts it.":
        "افتح صفحة القرارات عشان توافق أو ترفض. مفيش حاجة بتتطلب قبل ما حد عنده صلاحية "
        "الموافقة يقبلها.",
    "Could not reach the database. Check the host, the port, the database name "
    "and the user's permissions.":
        "مش قادر أوصل لقاعدة البيانات. اتأكد من اسم السيرفر والمنفذ واسم قاعدة البيانات "
        "وصلاحيات المستخدم.",
    "This stored credential cannot be read with the current secret key. The key "
    "changed since it was saved; save the source again.":
        "الباسورد المحفوظ مش مقروء بالمفتاح الحالي، لأن المفتاح اتغير بعد ما اتحفظ. "
        "احفظ المصدر تاني.",
    "You cannot change your own role.": "مش ممكن تغيّر دورك انت.",
    "The last active owner cannot be demoted.": "آخر مالك نشط مش ممكن يتنزّل من دوره.",
    "You cannot suspend yourself.": "مش ممكن توقف حسابك انت.",
    "The last active owner cannot be suspended.": "آخر مالك نشط مش ممكن يتوقف.",
    "Nothing to propose.": "مفيش حاجة تتقترح.",
    "This decision carries no purchase lines to order.": "القرار ده مفيهوش بنود شراء تتعمل طلب.",
    "Give both a warning level and a critical level, or neither.":
        "حدد مستوى التحذير ومستوى الخطر مع بعض، أو سيبهم الاتنين فاضيين.",
    "The interval must be between 1 hour and 30 days.":
        "الفاصل لازم يكون بين ساعة و30 يوم.",
})

# --- naming the field that failed -------------------------------------------
# "Request validation failed" named nothing, so a person could not tell which
# box was wrong or what it accepts: a negative number of months, an interval of
# zero hours and a budget of zero all answered the same sentence (sweep items 6
# and 10). One field, one sentence, with the rule it broke.
FIELD_WORDS: dict[str, tuple[str, str]] = {
    "months": ("months", "الشهور"),
    "periods": ("number of periods", "عدد الفترات"),
    "holdout": ("holdout months", "شهور الاختبار"),
    "lead_time_periods": ("lead time in periods", "مدة التوريد بالفترات"),
    "service_level": ("service level", "مستوى الخدمة"),
    "budget": ("budget", "الميزانية"),
    "capacity": ("storage capacity", "سعة التخزين"),
    "interval_hours": ("interval in hours", "الفاصل بالساعات"),
    "recipients": ("recipients", "المستلمين"),
    "email": ("email address", "الإيميل"),
    "url": ("URL", "الرابط"),
    "name": ("name", "الاسم"),
    "title": ("title", "العنوان"),
    "start": ("start date", "تاريخ البداية"),
    "end": ("end date", "تاريخ النهاية"),
    "report_id": ("report", "التقرير"),
    "dataset_id": ("dataset", "ملف البيانات"),
    "quantity": ("quantity", "الكمية"),
    "port": ("port", "المنفذ"),
    "scope": ("scope", "الصلاحية"),
    "password": ("password", "كلمة السر"),
    "new_password": ("new password", "كلمة السر الجديدة"),
}

_RULES = {
    "greater_than": ("more than", "أكبر من", "greater than"),
    "greater_than_equal": ("at least", "أكبر من أو يساوي", "greater than or equal to"),
    "less_than": ("less than", "أقل من", "less than"),
    "less_than_equal": ("at most", "أقل من أو يساوي", "less than or equal to"),
}


def _field_name(loc: Any) -> str:
    parts = [str(item) for item in (loc or ()) if isinstance(item, (str, int))]
    parts = [item for item in parts if item not in ("body", "query", "path", "header")]
    # A list item's own index is noise: "recipients.0" is still recipients.
    parts = [item for item in parts if not item.isdigit()]
    return parts[-1] if parts else ""


def field_problem(error: Any, lang: str = "en") -> str | None:
    """One sentence naming the field and the rule it broke, or None.

    Returns None when the failure is not one this can describe, so the caller
    keeps the generic sentence instead of inventing one.
    """

    if not isinstance(error, dict):
        return None
    kind = str(error.get("type") or "")
    name = _field_name(error.get("loc"))
    label_en, label_ar = FIELD_WORDS.get(name, (name.replace("_", " "), name.replace("_", " ")))
    label = label_ar if lang == "ar" else label_en
    ctx = error.get("ctx") or {}

    if kind in _RULES:
        bound = ctx.get("gt", ctx.get("ge", ctx.get("lt", ctx.get("le"))))
        if isinstance(bound, float) and bound.is_integer():
            bound = int(bound)
        english_rule, arabic_rule, _ = _RULES[kind]
        if lang == "ar":
            return f"{label}: لازم تكون {arabic_rule} {bound}."
        return f"{label} must be {english_rule} {bound}."

    if kind in ("missing", "uuid_parsing", "uuid_type"):
        if lang == "ar":
            return f"{label}: الحقل مطلوب."
        return f"{label} is required."

    if kind in ("string_too_short", "too_short"):
        minimum = ctx.get("min_length")
        if lang == "ar":
            return f"{label}: لازم يكون فيه {minimum} حرف على الأقل." if minimum and minimum > 1 else f"{label}: مينفعش يكون فاضي."
        return (
            f"{label} must be at least {minimum} characters."
            if minimum and minimum > 1
            else f"{label} cannot be empty."
        )

    if kind in ("int_parsing", "float_parsing", "int_type", "float_type", "decimal_parsing"):
        if lang == "ar":
            return f"{label}: لازم يكون رقم."
        return f"{label} must be a number."

    return None


ARABIC_PREFIXES: tuple[tuple[str, str], ...] = (
    ("Input should be a valid integer", "لازم يكون رقم صحيح."),
    ("Input should be a valid date", "لازم يكون تاريخ صحيح."),
    ("Input should be a valid datetime", "لازم يكون تاريخ ووقت صحيح."),
    ("Input should be a valid UUID", "المعرّف مش صحيح."),
    ("Input should be a valid number", "لازم يكون رقم."),
    ("Input should be greater than or equal to", "القيمة أصغر من الحد المسموح."),
    ("Input should be greater than", "القيمة لازم تكون أكبر من الحد الأدنى."),
    ("Input should be less than or equal to", "القيمة أكبر من الحد المسموح."),
    ("Input should be less than", "القيمة لازم تكون أقل من الحد الأقصى."),
    ("Input should have at most", "عدد العناصر أكبر من المسموح."),
    ("String should have at most", "النص أطول من المسموح."),
    ("String should have at least", "النص أقصر من المطلوب."),
    ("The file is larger than the", "الملف أكبر من الحد المسموح."),
    ("The file has more than", "الملف فيه صفوف أكتر من الحد المسموح."),
    ("A decision is waiting for your approval: ", "فيه قرار مستني موافقتك: "),
    ("must be a date in YYYY-MM-DD format", "لازم يكون تاريخ بصيغة YYYY-MM-DD."),
)


NOTIFICATION_KINDS = {
    "purchase": "شراء",
    "pricing": "تسعير",
    "staffing": "توظيف",
    "inventory": "مخزون",
    "correction": "تصحيح بيانات",
    "budget": "ميزانية",
}


def localise_notification(text: Any, lang: str = "en") -> Any:
    """A decision notification in the reader's language, line by line.

    The message is written once, when the decision is proposed, and stored in
    English; the person who reads it may be reading an Arabic page (sweep
    item 7). The decision's own title and summary are the person's words and
    are left exactly as they are.
    """

    if lang != "ar" or not isinstance(text, str):
        return text
    out: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            out.append(line)
            continue
        if stripped.startswith("Kind: "):
            kind = stripped[len("Kind: "):].strip()
            out.append("النوع: " + NOTIFICATION_KINDS.get(kind, kind))
            continue
        if stripped.startswith("Proposed: "):
            out.append("مقترح: " + stripped[len("Proposed: "):].strip())
            continue
        out.append(localise_error(stripped, lang))
    return "\n".join(out)


def localise_error(text: Any, lang: str = "en") -> Any:
    """An error message in the reader's language, keeping its envelope."""

    if lang != "ar" or not isinstance(text, str):
        return text
    translated = localise(text, lang)
    if translated != text:
        return translated
    for prefix, arabic in ARABIC_PREFIXES:
        if text.startswith(prefix):
            return arabic + text[len(prefix):]
    return text

# The short "not found" messages the services raise, without a capital or a stop.
ARABIC.update({
    "Only .csv, .xlsx and .json files can be imported.": "الملفات المسموح بيها .csv أو .xlsx أو .json بس.",
    "dataset not found": "الملف مش موجود.",
    "decision not found": "القرار مش موجود.",
    "alert not found": "التنبيه مش موجود.",
    "key not found": "المفتاح مش موجود.",
    "kpi not found": "المؤشر مش موجود.",
    "member not found": "العضو مش موجود.",
    "notification not found": "الإشعار مش موجود.",
    "order not found": "الطلب مش موجود.",
    "query not found": "الاستعلام مش موجود.",
    "saved view not found": "العرض المحفوظ مش موجود.",
    "scenario not found": "السيناريو مش موجود.",
    "schedule not found": "الجدول مش موجود.",
    "source not found": "المصدر مش موجود.",
    "webhook not found": "الويب هوك مش موجود.",
})


# --- file downloads ----------------------------------------------------------
# An HTTP header is latin-1, so a file named in Arabic raised
# UnicodeEncodeError inside the response and the download answered 500. The
# name goes in the header twice, the way RFC 5987 says: an ASCII fallback a
# client can always read, and the real name, percent-encoded as UTF-8. A
# browser picks the second one, so a report called "تقرير QA - ديسمبر 2026"
# downloads with its own name.
def content_disposition(filename: str, fallback: str = "download") -> str:
    """A Content-Disposition value that survives a non-ASCII file name."""

    name = (filename or "").strip() or fallback
    stem, dot, extension = name.rpartition(".")
    if not dot or not stem:
        stem, extension = name, ""
    ascii_stem = re.sub(r"[^A-Za-z0-9._-]+", "-", stem.encode("ascii", "ignore").decode())
    ascii_stem = re.sub(r"-{2,}", "-", ascii_stem).strip("-.")
    ascii_name = (ascii_stem or fallback) + ("." + extension if extension else "")
    return 'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (ascii_name, quote(name, safe=""))
