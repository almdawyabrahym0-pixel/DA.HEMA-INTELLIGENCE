"""How a file's money columns are read: per unit, or as a line total.

A sales file records money one of two ways:

* a price and a cost for **one unit**, beside a quantity column
  (``quantity=3, unit_cost=300`` means the three units cost 900);
* or a **line total** on each row (``total_cost=900`` for the same three units).

Reading a per-unit cost as if it were a line total subtracts 300 where the file
means 900, so profit comes out too high and the margin reads like 98% on a
business that makes 52%. That was a real defect, found on the live site: the
dashboard subtracted the sum of a ``unit_cost`` column instead of the quantity
times that cost, and the purchase plan divided the sum of the same column by the
sum of the quantity, which turned a 287.51 unit cost into 12.87.

Nothing here guesses from the numbers: the column's own name decides, and the
reader can always override it by mapping a different column on the dataset page.
"""

from __future__ import annotations

from typing import Any

# A name that says the value already covers the whole line.
TOTAL_MARKERS: tuple[str, ...] = (
    "total",
    "cogs",
    "line",
    "amount",
    "sum",
    "اجمالي",
    "إجمالي",
    "مجموع",
)

# A name that says the value is for one unit.
UNIT_MARKERS: tuple[str, ...] = (
    "unit",
    "per unit",
    "per_unit",
    "perunit",
    "each",
    "price",
    "سعر",
    "للوحدة",
    "للوحده",
    "الوحدة",
)

# Roles whose value is money on a line. A quantity column beside one of these is
# what turns a per-unit figure into a line total.
MONEY_ROLES = ("revenue", "cost")


def _has(name: str, markers: tuple[str, ...]) -> bool:
    lowered = (name or "").strip().lower()
    return any(marker in lowered for marker in markers)


def is_total_name(name: str) -> bool:
    """The column already holds the whole line's value."""

    return _has(name, TOTAL_MARKERS) and not _has(name, ("unit", "per unit", "per_unit"))


def is_unit_name(name: str) -> bool:
    """The column holds the value of one unit."""

    return _has(name, UNIT_MARKERS)


def basis(name: str) -> str:
    """``"per_unit"`` or ``"total"`` for a money column, from its own name.

    Only an explicit word decides: ``unit_cost``, ``price_per_unit`` and
    ``سعر الوحدة`` are per unit, ``total_cost``, ``cogs`` and ``إجمالي التكلفة``
    are line totals. A bare ``cost`` or ``revenue`` is read as a line total,
    which is what those names mean in a sales file. A reader whose file means
    something else forces the reading with a ``unit:`` or ``total:`` prefix in
    the dataset's column mapping.
    """

    if is_total_name(name):
        return "total"
    if is_unit_name(name):
        return "per_unit"
    return "total"


def split_override(spec: Any) -> tuple[str | None, Any]:
    """``"unit:cost"`` -> ``("per_unit", "cost")``; anything else -> ``(None, spec)``.

    The mapping may force how a money column is read, because a file can name
    its columns anything at all.
    """

    if isinstance(spec, str):
        lowered = spec.strip().lower()
        if lowered.startswith("unit:"):
            return "per_unit", spec.strip()[5:].strip()
        if lowered.startswith("total:"):
            return "total", spec.strip()[6:].strip()
    return None, spec


def parse_derived(spec: Any) -> tuple[str, str] | None:
    """``"quantity*unit_price"`` -> ``("quantity", "unit_price")``.

    The mapping on the dataset page may compute a role instead of naming a
    column, which is how a file with a quantity and a price but no revenue
    column still gets a revenue figure.
    """

    if not isinstance(spec, str) or "*" not in spec:
        return None
    left, right = spec.split("*", 1)
    left, right = left.strip(), right.strip()
    if not left or not right:
        return None
    return left, right


def product(left: float | None, right: float | None) -> float | None:
    """The value of a derived measure on one row, or ``None`` if either is missing."""

    if left is None or right is None:
        return None
    return left * right


def line_total(measure: float | None, quantity: float | None, *, per_unit: bool) -> float | None:
    """What one row contributes to the total, given the column's basis."""

    if measure is None:
        return None
    if not per_unit:
        return measure
    if quantity is None:
        return None
    return measure * quantity
