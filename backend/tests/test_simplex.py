"""The solver: known optima, bounds, and the cases where it must refuse to answer."""

from __future__ import annotations

import pytest

from app.modules.optimization.simplex import solve


def test_a_single_constraint_picks_the_higher_margin_per_unit_of_the_limit():
    # two products, one budget of 10: the second returns 4 of margin per unit of
    # budget against 2.5 for the first, so it takes the whole budget
    solution = solve(
        objective=[5.0, 4.0],
        constraints=[[2.0, 1.0]],
        bounds=[10.0],
    )
    assert solution.status == "optimal"
    assert solution.values[0] == pytest.approx(0.0)
    assert solution.values[1] == pytest.approx(10.0)
    assert solution.objective == pytest.approx(40.0)


def test_two_constraints_are_both_respected():
    # maximise 3x + 2y with x + y <= 4 and x + 3y <= 6.
    # The corners are (0,0)=0, (4,0)=12, (0,2)=4 and (3,1)=11, so (4,0) wins.
    solution = solve(
        objective=[3.0, 2.0],
        constraints=[[1.0, 1.0], [1.0, 3.0]],
        bounds=[4.0, 6.0],
    )
    assert solution.status == "optimal"
    assert solution.values[0] == pytest.approx(4.0)
    assert solution.values[1] == pytest.approx(0.0)
    assert solution.objective == pytest.approx(12.0)
    assert solution.binding == [0]


def test_upper_bounds_are_just_rows_and_they_bind():
    # the cheap product is limited to 2 units, so the rest goes to the other one
    solution = solve(
        objective=[10.0, 9.0],
        constraints=[[1.0, 1.0], [1.0, 0.0]],
        bounds=[5.0, 2.0],
    )
    assert solution.status == "optimal"
    assert solution.values[0] == pytest.approx(2.0)
    assert solution.values[1] == pytest.approx(3.0)
    assert solution.objective == pytest.approx(47.0)
    assert 1 in solution.binding


def test_a_zero_budget_buys_nothing_rather_than_failing():
    solution = solve(objective=[5.0, 4.0], constraints=[[2.0, 1.0]], bounds=[0.0])
    assert solution.status == "optimal"
    assert solution.objective == pytest.approx(0.0)
    assert solution.values == [0.0, 0.0]


def test_an_unbounded_model_says_so_instead_of_inventing_a_number():
    # nothing stops x from growing: no constraint touches it
    solution = solve(objective=[1.0], constraints=[[0.0]], bounds=[5.0])
    assert solution.status == "unbounded"
    assert solution.values == []


def test_a_negative_right_hand_side_is_rejected_rather_than_mis_solved():
    with pytest.raises(ValueError):
        solve(objective=[1.0], constraints=[[1.0]], bounds=[-1.0])


def test_the_objective_never_exceeds_a_dual_feasible_bound():
    # y = (1, 1) is dual feasible here, so no solution may beat 6
    objective = [2.0, 3.0]
    constraints = [[1.0, 1.0], [1.0, 2.0]]
    bounds = [4.0, 6.0]
    solution = solve(objective, constraints, bounds)
    assert solution.status == "optimal"
    dual_bound = sum(y * b for y, b in zip([1.0, 1.0], bounds))
    assert solution.objective <= dual_bound + 1e-6
    for i, row in enumerate(constraints):
        assert sum(a * x for a, x in zip(row, solution.values)) <= bounds[i] + 1e-6
