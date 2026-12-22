"""Tests for the Skyscrapers model, generator, hints and SVG view."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest

import csp as cspmod
import skyscrapers as sk
import svg_view as sv


def test_visible_counts():
    assert sk.visible([2, 1, 4, 3]) == 2
    assert sk.visible([1, 2, 3, 4]) == 4
    assert sk.visible([4, 3, 2, 1]) == 1


def test_line_cells_start_near_the_clue():
    assert sk.line_cells(4, "T", 1)[0] == (0, 1)
    assert sk.line_cells(4, "B", 1)[0] == (3, 1)
    assert sk.line_cells(4, "L", 2)[0] == (2, 0)
    assert sk.line_cells(4, "R", 2)[0] == (2, 3)


@pytest.mark.parametrize("n", [4, 5, 6])
@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard"])
def test_generated_puzzles_have_exactly_one_solution(n, difficulty):
    for seed in range(3):
        p = sk.generate(n, difficulty, random.Random(seed))
        csp = sk.csp_for(p)
        sols, _ = cspmod.solve(csp, dict(p.givens), max_solutions=2)
        assert len(sols) == 1
        assert sols[0] == p.solution
        assert csp.is_solution(p.solution)


def test_difficulty_orders_clue_counts():
    shown = {}
    for d in ("easy", "medium", "hard"):
        shown[d] = sum(len(sk.generate(5, d, random.Random(s)).shown_clues()) for s in range(5))
    assert shown["easy"] > shown["medium"] > shown["hard"]


def test_generation_is_reproducible_from_a_seed():
    a = sk.generate(5, "medium", random.Random("abc"))
    b = sk.generate(5, "medium", random.Random("abc"))
    assert a.solution == b.solution and a.clues == b.clues and a.givens == b.givens


def _empty(p):
    return [[p.givens.get((r, c), 0) for c in range(p.n)] for r in range(p.n)]


def _solved(p):
    return [[p.solution[(r, c)] for c in range(p.n)] for r in range(p.n)]


def test_analyze_recognises_a_solved_board():
    p = sk.generate(5, "medium", random.Random(3))
    an = sk.analyze(p, _solved(p))
    assert an["solved"] and not an["conflicts"]
    assert an["clues_ok"] == an["clues_total"] and an["rows_ok"] == p.n


def test_analyze_flags_duplicates_and_blocks_win():
    p = sk.generate(5, "medium", random.Random(3))
    g = _solved(p)
    free = [c for c in p.solution if c not in p.givens]
    (r, c) = free[0]
    g[r][c] = g[r][(c + 1) % p.n]            # copy a neighbour -> repeated height in the row
    an = sk.analyze(p, g)
    assert not an["solved"]
    assert (r, c) in an["conflicts"]
    assert sk.describe_violations(p, g)


def test_empty_board_is_not_solved():
    p = sk.generate(4, "easy", random.Random(1))
    assert not sk.analyze(p, _empty(p))["solved"]


def test_clue_state_detects_impossible_lines():
    assert sk.clue_state([4, 0, 0, 0], 3) == "bad"      # 4 first -> only 1 visible, never 3
    assert sk.clue_state([1, 2, 3, 4], 4) == "ok"
    assert sk.clue_state([0, 0, 0, 0], 2) == "open"


def test_hint_is_logically_correct_on_a_fresh_board():
    for seed in range(5):
        p = sk.generate(5, "medium", random.Random(seed))
        kind, cell, val = sk.logical_hint(p, _empty(p))
        if kind == "forced":
            assert p.solution[cell] == val


def test_hint_reports_contradiction():
    p = sk.generate(4, "easy", random.Random(2))
    g = _empty(p)
    free = [c for c in p.solution if c not in p.givens]
    # two equal heights in one row can never be completed
    r = free[0][0]
    cells = [c for c in free if c[0] == r][:2]
    g[cells[0][0]][cells[0][1]] = 1
    g[cells[1][0]][cells[1][1]] = 1
    assert sk.logical_hint(p, g)[0] == "contradiction"


def test_solver_stats_improve_with_propagation():
    p = sk.generate(5, "hard", random.Random(4))
    _, plain = sk.solve_puzzle(p, mrv=False, inference="none", node_limit=100000)
    _, mac = sk.solve_puzzle(p, mrv=True, inference="mac")
    assert mac.solutions == 1
    assert mac.nodes <= plain.nodes


def test_svg_view_renders_all_states():
    p = sk.generate(5, "medium", random.Random(5))
    g = _solved(p)
    svg = sv.render_svg(p, g, sk.analyze(p, g), selected=(0, 0), ai=True, focus=(1, 1), celebrate=True)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert svg.count("<g data-cell=") == p.n * p.n
    assert svg.count("<g data-clue=") == len(p.shown_clues())
