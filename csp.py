"""
csp.py -- a small, readable Constraint Satisfaction Problem (CSP) engine.

A CSP is three things:
    * VARIABLES   (here: the cells of the board)
    * DOMAINS     (the values each variable may take)
    * CONSTRAINTS (rules that restrict which combinations are allowed)

The solver below finds assignments of values to all variables that satisfy
every constraint.  It supports the classic techniques taught for CSPs:

    * Backtracking search
    * MRV   - Minimum Remaining Values variable ordering (+ degree tie-break)
    * LCV   - Least Constraining Value ordering
    * FC    - Forward Checking
    * AC-3  - Arc Consistency, maintained during search ("MAC")
    * custom propagators for n-ary (global) constraints

Every search records statistics (nodes, backtracks, ...) and, optionally, a
trace of assign/unassign events so a game can *animate* the solver thinking.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, asdict
from typing import Callable, Dict, Hashable, List, Optional, Tuple

Var = Hashable
Assignment = Dict[Var, object]
Domains = Dict[Var, List[object]]


@dataclass
class Constraint:
    """A constraint over the variables in `scope`.

    check(assignment) receives a (possibly PARTIAL) assignment and must return
    False only if the constraint is already definitely violated.  It must
    return True when it cannot decide yet.

    propagate(domains) is optional.  It may shrink the domains of variables in
    the scope (in place) and returns the list of variables it changed, or None
    if some domain became empty (a dead end).
    """

    scope: Tuple[Var, ...]
    check: Callable[[Assignment], bool]
    name: str = ""
    propagate: Optional[Callable[[Domains], Optional[List[Var]]]] = None
    kind: str = ""  # free label used by the game UI (e.g. "row", "clue")


@dataclass
class Stats:
    nodes: int = 0        # value assignments tried
    backtracks: int = 0   # assignments that had to be undone
    prunings: int = 0     # domain values removed by inference
    time_ms: float = 0.0
    solutions: int = 0

    def as_dict(self):
        return asdict(self)


class SearchLimit(Exception):
    pass


class CSP:
    def __init__(self, domains: Domains, constraints: List[Constraint]):
        self.variables: List[Var] = list(domains)
        self.domains: Domains = {v: list(d) for v, d in domains.items()}
        self.constraints = list(constraints)
        self.by_var: Dict[Var, List[Constraint]] = {v: [] for v in self.variables}
        self.neighbors: Dict[Var, List[Tuple[Var, Constraint]]] = {v: [] for v in self.variables}
        for c in self.constraints:
            for v in c.scope:
                self.by_var[v].append(c)
            if len(c.scope) == 2:
                a, b = c.scope
                self.neighbors[a].append((b, c))
                self.neighbors[b].append((a, c))

    # ---- checking -------------------------------------------------------
    def violated(self, assignment: Assignment) -> List[Constraint]:
        return [c for c in self.constraints if not c.check(assignment)]

    def is_consistent(self, assignment: Assignment) -> bool:
        return all(c.check(assignment) for c in self.constraints)

    def is_solution(self, assignment: Assignment) -> bool:
        return len(assignment) == len(self.variables) and self.is_consistent(assignment)


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------
def _revise(domains: Domains, x: Var, y: Var, c: Constraint) -> bool:
    """AC-3 REVISE: drop values of x that have no supporting value in y."""
    keep = []
    dy = domains[y]
    for vx in domains[x]:
        for vy in dy:
            if c.check({x: vx, y: vy}):
                keep.append(vx)
                break
    if len(keep) != len(domains[x]):
        domains[x] = keep
        return True
    return False


def propagate(csp: CSP, domains: Domains, changed: List[Var], use_propagators: bool = True) -> bool:
    """AC-3 over binary constraints + custom n-ary propagators, to a fixpoint.
    Returns False if some domain became empty."""
    queue = deque(changed)
    queued = set(changed)
    while queue:
        v = queue.popleft()
        queued.discard(v)
        for other, c in csp.neighbors[v]:
            if _revise(domains, other, v, c):
                if not domains[other]:
                    return False
                if other not in queued:
                    queue.append(other)
                    queued.add(other)
        if use_propagators:
            for c in csp.by_var[v]:
                if c.propagate is not None:
                    res = c.propagate(domains)
                    if res is None:
                        return False
                    for u in res:
                        if u not in queued:
                            queue.append(u)
                            queued.add(u)
    return True


def _forward_check(csp: CSP, domains: Domains, asg: Assignment, var: Var) -> Optional[List[Var]]:
    """Forward checking: for each constraint on `var` that has exactly one
    unassigned variable left, remove that variable's values that now fail."""
    changed: List[Var] = []
    for c in csp.by_var[var]:
        unassigned = [u for u in c.scope if u not in asg]
        if len(unassigned) == 1:
            u = unassigned[0]
            keep = []
            for val in domains[u]:
                asg[u] = val
                ok = c.check(asg)
                del asg[u]
                if ok:
                    keep.append(val)
            if len(keep) != len(domains[u]):
                domains[u] = keep
                changed.append(u)
                if not keep:
                    return None
    return changed


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def solve(
    csp: CSP,
    assignment: Optional[Assignment] = None,
    *,
    mrv: bool = True,
    lcv: bool = False,
    inference: str = "mac",      # "none" | "fc" | "mac"
    max_solutions: int = 1,
    rng=None,                    # random.Random -> randomised value order
    trace: Optional[list] = None,
    node_limit: Optional[int] = None,
    time_limit: Optional[float] = None,
) -> Tuple[List[Assignment], Stats]:
    """Backtracking search.  Returns (solutions, stats)."""
    stats = Stats()
    t0 = time.perf_counter()
    solutions: List[Assignment] = []
    n = len(csp.variables)
    asg: Assignment = {}
    domains: Domains = {v: list(d) for v, d in csp.domains.items()}

    def finish():
        stats.time_ms = (time.perf_counter() - t0) * 1000.0
        stats.solutions = len(solutions)
        return solutions, stats

    def size(dom):
        return sum(len(d) for d in dom.values())

    def apply(var, val, dom) -> bool:
        asg[var] = val
        dom[var] = [val]
        for c in csp.by_var[var]:
            if not c.check(asg):
                return False
        if inference == "none":
            return True
        ch = _forward_check(csp, dom, asg, var)
        if ch is None:
            return False
        if inference == "fc":
            return True
        return propagate(csp, dom, [var] + ch)

    def select_var(dom):
        unassigned = [v for v in csp.variables if v not in asg]
        if not mrv:
            return unassigned[0]

        def key(v):
            deg = sum(1 for o, _ in csp.neighbors[v] if o not in asg)
            return (len(dom[v]), -deg)

        return min(unassigned, key=key)

    def order_values(var, dom):
        vals = list(dom[var])
        if rng is not None:
            rng.shuffle(vals)
        if lcv:
            def cost(val):
                tot = 0
                for other, c in csp.neighbors[var]:
                    if other in asg:
                        continue
                    for vo in dom[other]:
                        if not c.check({var: val, other: vo}):
                            tot += 1
                return tot
            vals.sort(key=cost)
        return vals

    def backtrack(dom) -> bool:
        if len(asg) == n:
            solutions.append(dict(asg))
            return len(solutions) >= max_solutions
        if node_limit is not None and stats.nodes >= node_limit:
            raise SearchLimit
        if time_limit is not None and (time.perf_counter() - t0) > time_limit:
            raise SearchLimit
        var = select_var(dom)
        for val in order_values(var, dom):
            if node_limit is not None and stats.nodes >= node_limit:
                raise SearchLimit
            stats.nodes += 1
            child = {v: list(d) for v, d in dom.items()}
            before = size(child)
            if trace is not None:
                trace.append(("assign", var, val))
            ok = apply(var, val, child)
            if ok:
                stats.prunings += max(0, before - size(child))
                if backtrack(child):
                    return True
            asg.pop(var, None)
            stats.backtracks += 1
            if trace is not None:
                trace.append(("unassign", var))
        return False

    try:
        start_size = size(domains)
        if assignment:
            for var, val in assignment.items():
                if val not in domains[var] or not apply(var, val, domains):
                    return finish()
        if inference == "mac":
            if not propagate(csp, domains, list(csp.variables)):
                return finish()
        # values removed before the search even starts (givens + initial AC-3)
        stats.prunings += max(0, start_size - size(domains))
        backtrack(domains)
    except SearchLimit:
        pass
    return finish()


def count_solutions(csp: CSP, assignment: Optional[Assignment] = None, limit: int = 2, **kw) -> int:
    sols, _ = solve(csp, assignment, max_solutions=limit, **kw)
    return len(sols)
