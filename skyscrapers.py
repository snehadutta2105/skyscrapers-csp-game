"""
skyscrapers.py -- Skyscrapers puzzle formulated as a Constraint Satisfaction Problem.

THE PUZZLE
    Fill an N x N grid with towers of height 1..N so that
      (1) no height repeats in any row,
      (2) no height repeats in any column,
      (3) every clue on the edge of the board equals the number of towers you
          can SEE looking along that row/column (taller towers hide shorter
          ones behind them).

CSP FORMULATION
    Variables   : one per cell  (r, c)                      -> N*N variables
    Domains     : {1, 2, ..., N} for every variable
    Constraints : * binary  "!="  between every pair of cells in a row
                  * binary  "!="  between every pair of cells in a column
                  * n-ary   "visible(line) == clue"  for every clue shown
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from itertools import permutations
from typing import Dict, List, Optional, Tuple

import csp as cspmod
from csp import CSP, Constraint

SIDES = ("T", "B", "L", "R")   # clue positions: Top, Bottom, Left, Right
Cell = Tuple[int, int]


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------
def line_cells(n: int, side: str, i: int) -> List[Cell]:
    """Cells of the line a clue looks along, ordered starting NEAR the clue."""
    if side == "T":
        return [(r, i) for r in range(n)]
    if side == "B":
        return [(r, i) for r in range(n - 1, -1, -1)]
    if side == "L":
        return [(i, c) for c in range(n)]
    if side == "R":
        return [(i, c) for c in range(n - 1, -1, -1)]
    raise ValueError(side)


def visible(seq) -> int:
    """How many towers are visible from the start of `seq`."""
    best = 0
    count = 0
    for h in seq:
        if h > best:
            best = h
            count += 1
    return count


_PERMS: Dict[int, List[tuple]] = {}


def perms(n: int) -> List[tuple]:
    if n not in _PERMS:
        _PERMS[n] = list(permutations(range(1, n + 1)))
    return _PERMS[n]


# ---------------------------------------------------------------------------
# Puzzle container
# ---------------------------------------------------------------------------
@dataclass
class Puzzle:
    n: int
    clues: Dict[str, List[int]]          # side -> list of n clues, 0 = hidden
    givens: Dict[Cell, int]              # pre-filled (locked) cells
    solution: Dict[Cell, int]

    def clue(self, side: str, i: int) -> int:
        return self.clues[side][i]

    def shown_clues(self) -> List[Tuple[str, int, int]]:
        return [(s, i, self.clues[s][i]) for s in SIDES for i in range(self.n) if self.clues[s][i] > 0]


# ---------------------------------------------------------------------------
# CSP construction
# ---------------------------------------------------------------------------
def _neq(a: Cell, b: Cell, label: str, kind: str) -> Constraint:
    def check(asg):
        x = asg.get(a)
        y = asg.get(b)
        return x is None or y is None or x != y
    return Constraint((a, b), check, label, kind=kind)


def _visibility(n: int, cells: List[Cell], clue: int, label: str) -> Constraint:
    allowed = [p for p in perms(n) if visible(p) == clue]

    def check(asg):
        best = 0
        seen = 0
        k = 0
        for cell in cells:
            v = asg.get(cell)
            if v is None:
                break
            k += 1
            if v > best:
                best = v
                seen += 1
        if seen > clue:
            return False
        if k == n:
            return seen == clue
        # at most (n - best) taller towers remain, and at most (n - k) cells
        return seen + min(n - k, n - best) >= clue

    def propagate(domains):
        sets = [set(domains[c]) for c in cells]
        support = [set() for _ in cells]
        for p in allowed:
            ok = True
            for i in range(n):
                if p[i] not in sets[i]:
                    ok = False
                    break
            if ok:
                for i in range(n):
                    support[i].add(p[i])
        changed = []
        for i, cell in enumerate(cells):
            if len(support[i]) < len(domains[cell]):
                new = [v for v in domains[cell] if v in support[i]]
                if not new:
                    return None
                domains[cell] = new
                changed.append(cell)
        return changed

    return Constraint(tuple(cells), check, label, propagate=propagate, kind="clue")


def build_csp(n: int, clues: Dict[str, List[int]]) -> CSP:
    cells = [(r, c) for r in range(n) for c in range(n)]
    domains = {cell: list(range(1, n + 1)) for cell in cells}
    cons: List[Constraint] = []
    for r in range(n):
        for c1 in range(n):
            for c2 in range(c1 + 1, n):
                cons.append(_neq((r, c1), (r, c2), f"row {r + 1}: cells differ", "row"))
    for c in range(n):
        for r1 in range(n):
            for r2 in range(r1 + 1, n):
                cons.append(_neq((r1, c), (r2, c), f"column {c + 1}: cells differ", "column"))
    for side in SIDES:
        for i in range(n):
            clue = clues[side][i]
            if clue > 0:
                cons.append(_visibility(n, line_cells(n, side, i), clue, f"clue {side}{i + 1} = {clue}"))
    return CSP(domains, cons)


def csp_for(p: Puzzle) -> CSP:
    return build_csp(p.n, p.clues)


def solve_puzzle(p: Puzzle, **kw):
    """Solve a puzzle with the CSP engine (uses the locked givens)."""
    return cspmod.solve(csp_for(p), dict(p.givens), **kw)


def formulation_summary(p: Puzzle) -> Dict[str, int]:
    csp = csp_for(p)
    neq = sum(1 for c in csp.constraints if c.kind in ("row", "column"))
    vis = sum(1 for c in csp.constraints if c.kind == "clue")
    return {"variables": len(csp.variables), "domain": p.n, "neq": neq, "clue": vis}


# ---------------------------------------------------------------------------
# Generator
# ---------------------------------------------------------------------------
def _full_clues(n: int, grid: Dict[Cell, int]) -> Dict[str, List[int]]:
    return {s: [visible([grid[c] for c in line_cells(n, s, i)]) for i in range(n)] for s in SIDES}


def _is_unique(n, clues, givens) -> bool:
    return cspmod.count_solutions(build_csp(n, clues), givens, limit=2, inference="mac") == 1


DIFFICULTY = {
    # name: (fraction of clues we try to remove, extra givens)
    "easy": (0.0, 2),
    "medium": (0.35, 0),
    "hard": (1.0, 0),
}


def generate(n: int, difficulty: str = "medium", rng: Optional[random.Random] = None) -> Puzzle:
    """Create a puzzle with a UNIQUE solution.

    1. Solve an empty board with random value ordering -> a random Latin square.
    2. Read all 4N clues off that square.
    3. Remove clues (keeping the solution unique) according to difficulty;
       add locked given cells if uniqueness needs help.
    """
    rng = rng or random.Random()
    frac, extra_givens = DIFFICULTY[difficulty]
    empty = {s: [0] * n for s in SIDES}
    # (with no clues the CSP only has the all-different rules -> Latin squares)
    sols, _ = cspmod.solve(build_csp(n, empty), rng=rng, inference="fc")
    solution = sols[0]
    clues = _full_clues(n, solution)
    givens: Dict[Cell, int] = {}

    cells = list(solution)
    rng.shuffle(cells)
    for cell in cells[:extra_givens]:
        givens[cell] = solution[cell]

    # make sure the full clue set (+ givens) is unique; otherwise add givens
    while True:
        csp = build_csp(n, clues)
        sols, _ = cspmod.solve(csp, givens, max_solutions=2, inference="mac")
        if len(sols) < 2:
            break
        other = sols[1] if sols[0] == solution else sols[0]
        diff = [c for c in solution if solution[c] != other[c] and c not in givens]
        cell = rng.choice(diff)
        givens[cell] = solution[cell]

    keys = [(s, i) for s in SIDES for i in range(n)]
    rng.shuffle(keys)
    target = int(round(frac * len(keys)))
    removed = 0
    for s, i in keys:
        if removed >= target:
            break
        old = clues[s][i]
        clues[s][i] = 0
        if _is_unique(n, clues, givens):
            removed += 1
        else:
            clues[s][i] = old

    return Puzzle(n, clues, givens, solution)


# ---------------------------------------------------------------------------
# Live analysis of the player's grid (drives the on-screen constraint panel)
# ---------------------------------------------------------------------------
def clue_state(line: List[int], clue: int) -> str:
    """'ok' (complete and correct), 'bad' (violated), or 'open' (undecided)."""
    n = len(line)
    best = 0
    seen = 0
    k = 0
    for v in line:
        if v == 0:
            break
        k += 1
        if v > best:
            best = v
            seen += 1
    if seen > clue:
        return "bad"
    if k == n:
        return "ok" if seen == clue else "bad"
    if seen + min(n - k, n - best) < clue:
        return "bad"
    return "open"


def analyze(p: Puzzle, grid: List[List[int]]) -> dict:
    n = p.n
    conflicts = set()
    rows_ok = cols_ok = 0
    rows_bad = cols_bad = 0
    for r in range(n):
        seen: Dict[int, List[int]] = {}
        for c in range(n):
            if grid[r][c]:
                seen.setdefault(grid[r][c], []).append(c)
        dup = False
        for v, cs in seen.items():
            if len(cs) > 1:
                dup = True
                for c in cs:
                    conflicts.add((r, c))
        if dup:
            rows_bad += 1
        elif len(seen) == n:
            rows_ok += 1
    for c in range(n):
        seen = {}
        for r in range(n):
            if grid[r][c]:
                seen.setdefault(grid[r][c], []).append(r)
        dup = False
        for v, rs in seen.items():
            if len(rs) > 1:
                dup = True
                for r in rs:
                    conflicts.add((r, c))
        if dup:
            cols_bad += 1
        elif len(seen) == n:
            cols_ok += 1
    clue_status = {}
    clues_ok = clues_bad = 0
    for s, i, clue in p.shown_clues():
        line = [grid[r][c] for r, c in line_cells(n, s, i)]
        st = clue_state(line, clue)
        clue_status[(s, i)] = st
        clues_ok += st == "ok"
        clues_bad += st == "bad"
    filled = sum(1 for r in range(n) for c in range(n) if grid[r][c])
    solved = (
        filled == n * n and not conflicts and rows_ok == n and cols_ok == n
        and clues_ok == len(clue_status)
    )
    return {
        "conflicts": conflicts, "rows_ok": rows_ok, "cols_ok": cols_ok,
        "rows_bad": rows_bad, "cols_bad": cols_bad,
        "clue_status": clue_status, "clues_ok": clues_ok, "clues_bad": clues_bad,
        "clues_total": len(clue_status), "filled": filled, "solved": solved,
    }


# ---------------------------------------------------------------------------
# Hints: constraint propagation on the player's current grid
# ---------------------------------------------------------------------------
def logical_hint(p: Puzzle, grid: List[List[int]]):
    """Return ('forced', cell, value) if constraint propagation (AC-3 + line
    propagators) proves some empty cell has only one possible value,
    ('contradiction', None, None) if the current grid cannot be completed,
    or ('none', None, None) when pure propagation is not enough."""
    n = p.n
    csp = csp_for(p)
    domains = {c: list(d) for c, d in csp.domains.items()}
    for r in range(n):
        for c in range(n):
            v = grid[r][c] or p.givens.get((r, c), 0)
            if v:
                domains[(r, c)] = [v]
    if not cspmod.propagate(csp, domains, list(csp.variables)):
        return "contradiction", None, None
    best = None
    for (r, c), d in domains.items():
        if grid[r][c] == 0 and len(d) == 1:
            best = ((r, c), d[0])
            break
    if best:
        return "forced", best[0], best[1]
    return "none", None, None


def describe_violations(p: Puzzle, grid: List[List[int]]) -> List[str]:
    """Plain-English list of the constraints the player's grid currently breaks."""
    n = p.n
    msgs: List[str] = []
    for r in range(n):
        seen: Dict[int, List[int]] = {}
        for c in range(n):
            if grid[r][c]:
                seen.setdefault(grid[r][c], []).append(c + 1)
        for v, cs in seen.items():
            if len(cs) > 1:
                msgs.append(f"Row {r + 1}: height {v} appears more than once (columns {', '.join(map(str, cs))}).")
    for c in range(n):
        seen = {}
        for r in range(n):
            if grid[r][c]:
                seen.setdefault(grid[r][c], []).append(r + 1)
        for v, rs in seen.items():
            if len(rs) > 1:
                msgs.append(f"Column {c + 1}: height {v} appears more than once (rows {', '.join(map(str, rs))}).")
    names = {"T": "top", "B": "bottom", "L": "left", "R": "right"}
    for s, i, clue in p.shown_clues():
        line = [grid[r][c] for r, c in line_cells(n, s, i)]
        if clue_state(line, clue) == "bad":
            msgs.append(f"Clue {clue} on the {names[s]} edge, position {i + 1}: that line can no longer show exactly {clue} towers.")
    return msgs
