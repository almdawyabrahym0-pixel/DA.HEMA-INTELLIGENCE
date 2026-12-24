"""A small, dependency-free linear programme solver.

The problems this product solves are small: a few hundred variables at most,
and constraints of the form ``A x <= b`` with ``x >= 0`` and ``b >= 0``. For
that shape the slack variables give a feasible starting basis, so a single-phase
primal simplex is enough, with Bland's rule so it cannot cycle.

Nothing here guesses. If the model is unbounded the answer says so, and a
solution is only returned when the solver actually reached an optimum.
"""

from __future__ import annotations

from dataclasses import dataclass, field

EPSILON = 1e-9
MAX_ITERATIONS = 20000


@dataclass
class Solution:
    status: str  # "optimal" | "unbounded" | "iteration_limit"
    values: list[float] = field(default_factory=list)
    objective: float = 0.0
    binding: list[int] = field(default_factory=list)
    iterations: int = 0


def solve(
    objective: list[float],
    constraints: list[list[float]],
    bounds: list[float],
) -> Solution:
    """Maximise ``objective . x`` subject to ``constraints . x <= bounds``, x >= 0."""

    n = len(objective)
    m = len(constraints)
    if m == 0:
        return Solution(status="optimal", values=[0.0] * n, objective=0.0)
    for row in constraints:
        if len(row) != n:
            raise ValueError("each constraint row must have one coefficient per variable")
    if len(bounds) != m:
        raise ValueError("one bound per constraint is required")
    if any(bound < -EPSILON for bound in bounds):
        raise ValueError("this solver needs non-negative right-hand sides")

    # Tableau: n structural columns, then one slack column per constraint, then RHS.
    width = n + m + 1
    table: list[list[float]] = []
    for i in range(m):
        row = [0.0] * width
        row[:n] = [float(value) for value in constraints[i]]
        row[n + i] = 1.0
        row[-1] = float(bounds[i])
        table.append(row)

    basis = [n + i for i in range(m)]
    iterations = 0

    while iterations < MAX_ITERATIONS:
        iterations += 1
        # Reduced costs for the structural variables (slacks are in the basis).
        entering = -1
        for j in range(n + m):
            if j in basis:
                continue
            reduced = objective[j] if j < n else 0.0
            for i, basic in enumerate(basis):
                coefficient = table[i][j]
                if coefficient:
                    reduced -= (objective[basic] if basic < n else 0.0) * coefficient
            if reduced > EPSILON:
                entering = j  # Bland: the lowest index with a positive reduced cost
                break
        if entering == -1:
            values = [0.0] * n
            for i, basic in enumerate(basis):
                if basic < n:
                    values[basic] = table[i][-1]
            objective_value = sum(objective[j] * values[j] for j in range(n))
            binding = []
            for i, row in enumerate(constraints):
                activity = sum(coefficient * value for coefficient, value in zip(row, values))
                if activity >= bounds[i] - 1e-7:
                    binding.append(i)
            return Solution(
                status="optimal",
                values=values,
                objective=objective_value,
                binding=binding,
                iterations=iterations,
            )

        leaving = -1
        best_ratio = None
        for i in range(m):
            coefficient = table[i][entering]
            if coefficient > EPSILON:
                ratio = table[i][-1] / coefficient
                if best_ratio is None or ratio < best_ratio - EPSILON:
                    best_ratio = ratio
                    leaving = i
        if leaving == -1:
            return Solution(status="unbounded", iterations=iterations)

        pivot = table[leaving][entering]
        table[leaving] = [value / pivot for value in table[leaving]]
        for i in range(m):
            if i == leaving:
                continue
            factor = table[i][entering]
            if factor:
                table[i] = [
                    value - factor * pivot_value
                    for value, pivot_value in zip(table[i], table[leaving])
                ]
        basis[leaving] = entering

    return Solution(status="iteration_limit", iterations=iterations)
