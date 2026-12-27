"""KPI definitions and computation over an imported dataset.

Every KPI here carries four things a reader needs in order to trust it:

* a definition - what the number means, in one sentence;
* a formula - how it is computed, in words a finance person can check;
* the columns it used - taken from the dataset, never assumed;
* the period it covers - passed in by the caller and echoed back.

A KPI whose columns are missing from the dataset is returned with
``available: false`` and no value. It is never filled with a zero, because a
zero reads as a real measurement.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Sequence

from app.core.text import role_words
from app.modules.analytics.measures import (
    MONEY_ROLES,
    basis,
    is_unit_name,
    line_total,
    parse_derived,
    product,
    split_override,
)

ROLE_PATTERNS: dict[str, tuple[str, ...]] = {
    "date": ("date", "day", "month", "period", "تاريخ", "الشهر", "اليوم"),
    "revenue": ("revenue", "sales", "amount", "total", "value", "income", "ايراد", "إيراد", "مبيعات", "قيمة"),
    "units": ("units", "quantity", "qty", "sold", "volume", "كمية", "الكمية", "وحدات"),
    "stock": ("on_hand", "onhand", "stock", "inventory", "available", "مخزون", "المخزون", "رصيد"),
    "reorder": ("reorder", "reorder_level", "min", "minimum", "حد", "الحد"),
    "cost": ("cost", "cogs", "purchase", "تكلفة"),
    "sku": ("sku", "item", "product", "code", "صنف", "المنتج", "كود"),
    "region": ("region", "city", "area", "branch", "store", "governorate", "منطقة", "مدينة", "فرع"),
}

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y")


@dataclass
class Column:
    name: str
    position: int
    detected_type: str


@dataclass
class Derived:
    """A measure computed from two columns, such as quantity times unit price.

    The dataset page may say "revenue is the quantity times the price" for a
    file that has no revenue column of its own. Every reader of a measure works
    the same way on this as on a real column.
    """

    name: str
    left: Column
    right: Column



# The sentences a KPI card shows are written here, not in the browser, so the
# Arabic version has to live beside the English one. A string with no Arabic
# entry is returned unchanged: never blank, never a key (BUG-QA-004).
ARABIC: dict[str, str] = {
    "Rows in period": "الصفوف في الفترة",
    "How many data rows fall inside the selected period.":
        "عدد صفوف البيانات اللي تاريخها واقع جوه الفترة المختارة.",
    "Count of rows whose date column falls between the period start and end.":
        "عدّ الصفوف اللي عمود التاريخ بتاعها بين بداية الفترة ونهايتها.",
    "Revenue": "الإيرادات",
    "Total revenue recorded in the period, from the revenue column of the imported file.":
        "إجمالي الإيرادات المسجلة في الفترة، من عمود الإيرادات في الملف اللي اترفع.",
    "Total revenue recorded in the period.": "إجمالي الإيرادات المسجلة في الفترة.",
    "Sum of the revenue column over the rows in the period.":
        "مجموع عمود الإيرادات على صفوف الفترة.",
    "Gross profit": "الربح الإجمالي",
    "Revenue minus the cost recorded for the same rows in the period.":
        "الإيرادات ناقص التكلفة المسجلة لنفس الصفوف في الفترة.",
    "Revenue minus the recorded cost for the same rows.":
        "الإيرادات ناقص التكلفة المسجلة لنفس الصفوف.",
    "Sum of revenue minus the sum of cost.": "مجموع الإيرادات ناقص مجموع التكلفة.",
    "Revenue minus the cost of the units sold in the period.":
        "الإيرادات ناقص تكلفة الوحدات المبيعة في الفترة.",
    "Gross margin": "هامش الربح الإجمالي",
    "Gross profit as a share of revenue in the period.":
        "الربح الإجمالي كنسبة من الإيرادات في الفترة.",
    "Gross profit divided by revenue, multiplied by 100.":
        "الربح الإجمالي مقسوم على الإيرادات، مضروب في ١٠٠.",
    "Units sold": "الوحدات المبيعة",
    "Total quantity sold in the period.": "إجمالي الكمية المبيعة في الفترة.",
    "Sum of the units column over the rows in the period.":
        "مجموع عمود الوحدات على صفوف الفترة.",
    "Revenue per unit": "الإيراد لكل وحدة",
    "Average revenue earned for each unit sold in the period.":
        "متوسط الإيراد لكل وحدة مبيعة في الفترة.",
    "Revenue divided by units sold.": "الإيرادات مقسومة على الوحدات المبيعة.",
    "Stock on hand": "المخزون المتاح",
    "Units held in stock at the end of the period, taken from each item's most recent row.":
        "الوحدات الموجودة في المخزن آخر الفترة، من آخر صف لكل صنف.",
    "Items below reorder level": "أصناف تحت حد إعادة الطلب",
    "Items whose stock at the end of the period is lower than their own reorder level.":
        "الأصناف اللي مخزونها آخر الفترة أقل من حد إعادة الطلب بتاعها.",
    "Items covered": "الأصناف المشمولة",
    "How many distinct items appear in the period.":
        "عدد الأصناف المختلفة اللي ظهرت في الفترة.",
}

# Formulas that carry a column name cannot be a plain dictionary lookup.
ARABIC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^Sum of '([^']+)' over the rows in the period\.$"),
     "مجموع '{0}' على صفوف الفترة."),
    (re.compile(r"^Sum of '(.+)' minus the sum of '(.+)' times '(.+)' over the rows in the period\.$"),
     "مجموع '{0}' ناقص مجموع '{1}' في '{2}' على صفوف الفترة."),
    (re.compile(r"^Sum of '(.+)' minus the sum of '(.+)' over the rows in the period\.$"),
     "مجموع '{0}' ناقص مجموع '{1}' على صفوف الفترة."),
    (re.compile(r"^The cost looks misread: it is over 90% margin\. Check whether the cost "
                r"column is the cost of one unit or the whole line, and set it in the column mapping\.$"),
     "التكلفة شكلها مقروءة غلط: الهامش فوق 90%، يعني التكلفة أقل من اللازم. "
     "بص إذا كان عمود التكلفة هو تكلفة الوحدة ولا تكلفة السطر كله، وظبطها من ربط الأعمدة."),
    (re.compile(r"^The cost looks misread: it is under 1% of revenue\. Check whether the cost "
                r"column is the cost of one unit or the whole line, and set it in the column mapping\.$"),
     "التكلفة شكلها مقروءة غلط: أقل من 1% من الإيراد. "
     "بص إذا كان عمود التكلفة هو تكلفة الوحدة ولا تكلفة السطر كله، وظبطها من ربط الأعمدة."),
    (re.compile(r"^Count of distinct values of '(.+)' in the period\.$"),
     "عدّ القيم المختلفة في '{0}' خلال الفترة."),
    (re.compile(r"^Count of items where the latest '(.+)' is less than the latest '(.+)'\.$"),
     "عدّ الأصناف اللي آخر قيمة '{0}' فيها أقل من آخر قيمة '{1}'."),
    (re.compile(r"^For each item, the value of '(.+)' in its latest row inside the period, "
                r"then summed across items\.$"),
     "لكل صنف، قيمة '{0}' في آخر صف جوه الفترة، ثم مجموعها على كل الأصناف."),
)


def localise(text: str, lang: str = "en") -> str:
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

MAPPABLE_ROLES = ("date", "revenue", "units", "stock", "reorder", "cost", "sku", "region")


def detect_roles(
    columns: Sequence[Column], override: dict[str, str] | None = None
) -> dict[str, list[Column]]:
    """Map the dataset's columns onto business roles.

    An explicit mapping wins over name detection: if a person said column
    "amount_egp" is the revenue column, that is the column used, whatever its
    name looks like.
    """

    roles: dict[str, list[Column]] = {}
    for column in columns:
        lowered = column.name.lower()
        for role, needles in ROLE_PATTERNS.items():
            if any(needle in lowered for needle in needles):
                roles.setdefault(role, []).append(column)
                break
        else:
            if column.detected_type == "date":
                roles.setdefault("date", []).append(column)
            elif column.detected_type in {"integer", "number"}:
                roles.setdefault("measure", []).append(column)

    if override:
        by_name = {column.name: column for column in columns}
        for role, name in override.items():
            if role not in MAPPABLE_ROLES or not isinstance(name, str):
                continue
            _forced, name = split_override(name)
            # A money role may be computed rather than named: "quantity*unit_price"
            # is how a file with a price and a quantity but no revenue column gets
            # a revenue figure at all.
            derived = parse_derived(name)
            if derived is not None:
                left, right = derived
                if role in MONEY_ROLES and left in by_name and right in by_name:
                    roles[role] = [
                        Derived(name=f"{left} x {right}", left=by_name[left], right=by_name[right])
                    ]
                continue
            if name not in by_name:
                continue
            roles[role] = [by_name[name]]
    return roles


def _number(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def parse_date(value: Any) -> date | None:
    text = str(value).strip()
    if not text:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _cell(measure: "Column | Derived", row: Sequence[Any]) -> float | None:
    """One row's value for a measure, whether it is a column or computed."""

    if isinstance(measure, Derived):
        left = _cell(measure.left, row)
        right = _cell(measure.right, row)
        return product(left, right)
    if measure.position < len(row):
        return _number(row[measure.position])
    return None


_value = _cell


def _label(name: str) -> str:
    return re.sub(r"[_\s]+", " ", name).strip().title()


def compute_kpis(
    columns: Sequence[Column],
    rows: Sequence[Sequence[Any]],
    *,
    start: date | None = None,
    end: date | None = None,
    override: dict[str, str] | None = None,
    lang: str = "en",
) -> list[dict[str, Any]]:
    """Compute the KPI list for the rows inside the requested period."""

    roles = detect_roles(columns, override)
    date_column = roles.get("date", [None])[0]

    filtered: list[Sequence[Any]] = []
    for row in rows:
        if date_column is None or (start is None and end is None):
            filtered.append(row)
            continue
        moment = parse_date(row[date_column.position] if date_column.position < len(row) else "")
        if moment is None:
            continue
        if start is not None and moment < start:
            continue
        if end is not None and moment > end:
            continue
        filtered.append(row)

    def values(measure: "Column | Derived") -> list[float]:
        found: list[float] = []
        for row in filtered:
            number = _value(measure, row)
            if number is not None:
                found.append(number)
        return found

    def cost_of_rows(measure: "Column | Derived", per_unit: bool) -> float:
        """What the rows cost: the line cost when the column is per unit."""

        total = 0.0
        for row in filtered:
            quantity = _value(units, row) if (per_unit and units is not None) else None
            line = line_total(_value(measure, row), quantity, per_unit=per_unit)
            if line is not None:
                total += line
        return total

    kpis: list[dict[str, Any]] = []

    def add(
        code: str,
        name: str,
        definition: str,
        formula: str,
        value: float | None,
        used: list[str],
        available: bool = True,
        unit: str = "number",
        warning: str | None = None,
        reason: str | None = None,
    ) -> None:
        kpis.append(
            {
                "code": code,
                "name": localise(name, lang),
                "definition": localise(definition, lang),
                "formula": localise(formula, lang),
                "value": None if value is None else round(value, 2),
                "unit": unit,
                "reason": reason,
                "columns_used": used,
                "available": available and value is not None,
                "warning": localise(warning, lang) if warning else None,
            }
        )

    revenue = roles.get("revenue", [None])[0]
    cost = roles.get("cost", [None])[0]
    units = roles.get("units", [None])[0]
    stock = roles.get("stock", [None])[0]
    reorder = roles.get("reorder", [None])[0]
    sku = roles.get("sku", [None])[0]

    add(
        "rows",
        "Rows in period",
        "How many data rows fall inside the selected period.",
        "Count of rows whose date column falls between the period start and end.",
        float(len(filtered)),
        [date_column.name] if date_column else [],
        unit="rows",
    )

    if revenue is not None:
        add(
            "revenue",
            "Revenue",
            "Total revenue recorded in the period, from the revenue column of the imported file.",
            f"Sum of '{revenue.name}' over the rows in the period.",
            sum(values(revenue)),
            [revenue.name],
            unit="money",
        )
    else:
        add(
            "revenue",
            "Revenue",
            "Total revenue recorded in the period.",
            "Sum of the revenue column over the rows in the period.",
            None,
            [],
            available=False,
            unit="money",
            reason="revenue_column",
        )

    if revenue is not None and cost is not None:
        revenue_total = sum(values(revenue))
        # A cost column beside a quantity is the cost of one unit, so the rows
        # cost the quantity times that cost. Reading it as a line total
        # understated cost by the quantity on every row and overstated profit
        # (found on the live site: 2,007,942.10 reported where the file says
        # 1,076,743.41).
        forced, _cost_name = split_override((override or {}).get("cost"))
        per_unit = (forced or basis(cost.name)) == "per_unit"
        # The name is not always a name we can read: a column called "cost" or
        # "تكلفة" beside a unit price is the cost of one unit, and summing it
        # raw reported a 99.9% margin on the live site. When the name does not
        # decide, the file's own numbers do: a cost far below what one unit
        # sells for is a per-unit cost.
        if forced is None and not is_unit_name(cost.name) and units is not None:
            # Read both ways and keep the one that gives a margin a business can
            # have. A cost column that is the cost of one unit summed raw
            # reports a 92% or 99.9% margin on a file that is really at 20%
            # (smoke test, item 1). When both readings are plausible the shape
            # of the file decides: a cost below the price of one unit is a
            # per-unit cost.
            revenue_for_basis = sum(values(revenue))
            if revenue_for_basis > 0:
                raw_cost = sum(values(cost))
                scaled_cost = cost_of_rows(cost, True)
                raw_margin = (revenue_for_basis - raw_cost) / revenue_for_basis * 100
                scaled_margin = (revenue_for_basis - scaled_cost) / revenue_for_basis * 100

                def plausible(margin: float) -> bool:
                    return 5.0 <= margin <= 90.0

                if plausible(scaled_margin) and not plausible(raw_margin):
                    per_unit = True
                elif plausible(raw_margin) and plausible(scaled_margin):
                    prices = sorted(values(revenue))
                    costs = sorted(values(cost))
                    units_values = values(units)
                    if prices and costs and units_values:
                        price_median = prices[len(prices) // 2] / max(
                            1.0, units_values[len(units_values) // 2]
                        )
                        per_unit = costs[len(costs) // 2] <= price_median
        cost_total = cost_of_rows(cost, per_unit)
        used_columns = [revenue.name, cost.name] + (
            [units.name] if per_unit and units is not None else []
        )
        add(
            "gross_profit",
            "Gross profit",
            "Revenue minus the cost of the units sold in the period."
            if per_unit
            else "Revenue minus the cost recorded for the same rows in the period.",
            f"Sum of '{revenue.name}' minus the sum of '{units.name}' times '{cost.name}' "
            "over the rows in the period."
            if per_unit and units is not None
            else f"Sum of '{revenue.name}' minus the sum of '{cost.name}' over the rows in the period.",
            revenue_total - cost_total,
            used_columns,
            unit="money",
        )
        if revenue_total:
            margin = ((revenue_total - cost_total) / revenue_total) * 100
            # A margin nobody can believe is a reading mistake, not a result:
            # say so on the card instead of letting the figure stand alone.
            implausible = margin > 90 or (cost_total / revenue_total) < 0.01
            add(
                "gross_margin",
                "Gross margin",
                "Gross profit as a share of revenue in the period.",
                "Gross profit divided by revenue, multiplied by 100.",
                margin,
                used_columns,
                unit="percent",
                warning=(
                    "The cost looks misread: it is "
                    + ("under 1% of revenue" if (cost_total / revenue_total) < 0.01 else "over 90% margin")
                    + ". Check whether the cost column is the cost of one unit or the whole line, "
                    "and set it in the column mapping."
                )
                if implausible
                else None,
            )
    else:
        add(
            "gross_profit",
            "Gross profit",
            "Revenue minus the recorded cost for the same rows.",
            "Sum of revenue minus the sum of cost.",
            None,
            [],
            available=False,
            unit="money",
            reason="cost_column" if revenue is not None else "revenue_column",
        )

    if units is not None:
        total_units = sum(values(units))
        add(
            "units",
            "Units sold",
            "Total quantity sold in the period.",
            f"Sum of '{units.name}' over the rows in the period.",
            total_units,
            [units.name],
            unit="units",
        )
        if revenue is not None and total_units:
            add(
                "revenue_per_unit",
                "Revenue per unit",
                "Average revenue earned for each unit sold in the period.",
                "Revenue divided by units sold.",
                sum(values(revenue)) / total_units,
                [revenue.name, units.name],
                unit="money",
            )
    else:
        add(
            "units",
            "Units sold",
            "Total quantity sold in the period.",
            "Sum of the units column over the rows in the period.",
            None,
            [],
            available=False,
            unit="units",
        )

    if stock is not None:
        # Stock is a level, not a flow: summing it across rows would count the
        # same item several times. The value is taken from each item's most
        # recent row inside the period, then summed across items.
        latest = _latest_per_item(filtered, stock, sku, date_column)
        add(
            "stock_on_hand",
            "Stock on hand",
            "Units held in stock at the end of the period, taken from each item's most recent row.",
            f"For each item, the value of '{stock.name}' in its latest row inside the period, "
            "then summed across items.",
            sum(latest.values()) if latest else None,
            [stock.name] + ([sku.name] if sku else []) + ([date_column.name] if date_column else []),
            available=bool(latest),
            unit="units",
        )
    if stock is not None and reorder is not None:
        latest_stock = _latest_per_item(filtered, stock, sku, date_column)
        latest_reorder = _latest_per_item(filtered, reorder, sku, date_column)
        low = sum(
            1
            for item, have in latest_stock.items()
            if latest_reorder.get(item) is not None and have < latest_reorder[item]
        )
        add(
            "below_reorder",
            "Items below reorder level",
            "Items whose stock at the end of the period is lower than their own reorder level.",
            f"Count of items where the latest '{stock.name}' is less than the latest '{reorder.name}'.",
            float(low),
            [stock.name, reorder.name] + ([sku.name] if sku else []),
            unit="items",
        )
    if sku is not None:
        add(
            "items",
            "Items covered",
            "How many distinct items appear in the period.",
            f"Count of distinct values of '{sku.name}' in the period.",
            float(len({str(row[sku.position]).strip() for row in filtered if sku.position < len(row) and str(row[sku.position]).strip()})),
            [sku.name],
            unit="items",
        )
    return kpis


def series(
    columns: Sequence[Column],
    rows: Sequence[Sequence[Any]],
    *,
    start: date | None = None,
    end: date | None = None,
    override: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Monthly series for the first measure column, inside the period."""

    roles = detect_roles(columns, override)
    date_column = roles.get("date", [None])[0]
    measure = (roles.get("revenue") or roles.get("units") or [None])[0]
    if date_column is None or measure is None:
        return []

    buckets: dict[str, dict[str, float]] = {}
    for row in rows:
        moment = parse_date(row[date_column.position] if date_column.position < len(row) else "")
        if moment is None:
            continue
        if start is not None and moment < start:
            continue
        if end is not None and moment > end:
            continue
        key = moment.strftime("%Y-%m")
        bucket = buckets.setdefault(key, {"value": 0.0, "rows": 0.0})
        bucket["rows"] += 1
        number = _cell(measure, row)
        if number is not None:
            bucket["value"] += number

    return [
        {"period": key, "value": round(values["value"], 2), "rows": int(values["rows"])}
        for key, values in sorted(buckets.items())
    ]


def previous_period(start: date | None, end: date | None) -> tuple[date | None, date | None]:
    """The equally long period immediately before the requested one."""

    if start is None or end is None:
        return None, None
    length = (end - start).days + 1
    previous_end = start.fromordinal(start.toordinal() - 1)
    previous_start = start.fromordinal(previous_end.toordinal() - length + 1)
    return previous_start, previous_end


def change(current: float | None, previous: float | None) -> float | None:
    if current is None or previous in (None, 0):
        return None
    return round(((current - previous) / previous) * 100, 1)

def _latest_per_item(
    rows: Sequence[Sequence[Any]],
    measure: Column,
    sku: Column | None,
    date_column: Column | None,
) -> dict[str, float]:
    """The value of ``measure`` in each item's most recent row.

    Rows are assumed to arrive in file order; when a date column exists, the
    latest date wins, and on a tie the later row in the file wins.
    """

    latest: dict[str, tuple[Any, float]] = {}
    for row in rows:
        value = _number(row[measure.position]) if measure.position < len(row) else None
        if value is None:
            continue
        key = str(row[sku.position]).strip() if sku is not None and sku.position < len(row) else "__all__"
        if not key:
            key = "__all__"
        moment = parse_date(row[date_column.position]) if date_column is not None and date_column.position < len(row) else None
        previous = latest.get(key)
        if previous is None or (moment is not None and previous[0] is not None and moment >= previous[0]):
            latest[key] = (moment, value)
    return {key: value for key, (_moment, value) in latest.items()}
