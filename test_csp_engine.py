"""Tests for the generic CSP engine (csp.py) using the classic N-Queens problem."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest

import csp as cspmod
from csp import CSP, Constraint


def queens(n):
    doms = {r: list(range(n)) for r in range(n)}
    cons = []
    for a in range(n):
        for b in range(a + 1, n):
            cons.append(Constraint(
                (a, b),
                lambda s, a=a, b=b: a not in s or b not in s or (s[a] != s[b] and abs(s[a] - s[b]) != abs(a - b)),
                f"q{a}-q{b}"))
    return CSP(doms, cons)


@pytest.mark.parametrize("inference", ["none", "fc", "mac"])
@pytest.mark.parametrize("mrv", [False, True])
def test_eight_queens_has_92_solutions(inference, mrv):
    sols, stats = cspmod.solve(queens(8), max_solutions=1000, inference=inference, mrv=mrv)
    assert len(sols) == 92
    assert stats.solutions == 92


def test_inference_reduces_search_effort():
    nodes = {}
    for inference in ("none", "fc", "mac"):
        _, st = cspmod.solve(queens(8), max_solutions=1000, inference=inference)
        nodes[inference] = st.nodes
    assert nodes["mac"] < nodes["fc"] < nodes["none"]


def test_solution_satisfies_all_constraints():
    csp = queens(6)
    sols, _ = cspmod.solve(csp, max_solutions=1)
    assert csp.is_solution(sols[0])


def test_unsatisfiable_problem_returns_no_solution():
    sols, _ = cspmod.solve(queens(3), max_solutions=1)
    assert sols == []


def test_partial_assignment_is_respected():
    sols, _ = cspmod.solve(queens(6), {0: 1}, max_solutions=1)
    assert sols and sols[0][0] == 1


def test_node_limit_stops_search():
    sols, st = cspmod.solve(queens(12), max_solutions=10**6, inference="none", node_limit=500)
    assert st.nodes <= 500 + 1


def test_trace_records_assign_and_unassign():
    trace = []
    cspmod.solve(queens(5), trace=trace, inference="none")
    kinds = {e[0] for e in trace}
    assert "assign" in kinds and "unassign" in kinds


def test_count_solutions_limit():
    assert cspmod.count_solutions(queens(6), limit=2) == 2
