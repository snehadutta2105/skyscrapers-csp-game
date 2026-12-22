"""
gamestate.py -- game rules and state transitions, independent of Streamlit.

Every function takes a state object `s` (attribute access).  The web app passes
`st.session_state`; the unit tests pass a `types.SimpleNamespace`.  Keeping the
rules here means the board component, the sidebar and the buttons all go
through the same code path, and it can be tested without a browser.
"""
from __future__ import annotations

import random
import time
from typing import Iterable, List, Optional

import skyscrapers as sk

ERASE = "Erase"


# --------------------------------------------------------------------------- setup
def init_counters(s) -> None:
    """Counters that must survive a new puzzle (the browser keeps counting too)."""
    for k, v in (("last_seq", 0), ("pid", 0), ("replay_id", 0), ("focus_id", 0)):
        if not hasattr(s, k):
            setattr(s, k, v)


def new_game(s, n: int, diff: str, seed_text: str = "") -> None:
    init_counters(s)
    seed = (seed_text or "").strip() or str(random.randrange(10**6))
    p = sk.generate(n, diff, random.Random(seed))
    s.puzzle, s.seed, s.n, s.diff = p, seed, n, diff
    s.info = sk.formulation_summary(p)
    s.pid += 1
    reset_board(s)


def reset_board(s) -> None:
    p = s.puzzle
    s.grid = [[p.givens.get((r, c), 0) for c in range(p.n)] for r in range(p.n)]
    s.undo = []
    s.moves = 0
    s.hints = 0
    s.t0 = time.time()
    s.t_end = None
    s.won = False
    s.score = 0
    s.ai = False
    s.ai_stats = None
    s.run_ai = False
    s.compare = None
    s.replay = None
    s.focus = None
    s.msg = ("Tap a slot on the board to raise a tower. Tap again to make it taller.", "info")


# --------------------------------------------------------------------------- moves
def is_locked(s) -> bool:
    return bool(s.ai or s.won)


def brush_value(label, n: int) -> int:
    """Sidebar choice -> brush: 0 = tap to cycle, -1 = eraser, k = place height k."""
    if label is None:
        return 0
    if label == ERASE:
        return -1
    try:
        k = int(label)
    except (TypeError, ValueError):
        return 0
    return k if 1 <= k <= n else 0


def apply_set(s, r: int, c: int, v: int) -> bool:
    """Put height v (0 = empty) in cell (r, c).  Returns True if the board changed."""
    p = s.puzzle
    if is_locked(s) or not (0 <= r < p.n and 0 <= c < p.n and 0 <= v <= p.n):
        return False
    if (r, c) in p.givens or s.grid[r][c] == v:
        return False
    s.undo.append((r, c, s.grid[r][c]))
    s.grid[r][c] = v
    s.moves += 1
    s.msg = ("", "info")
    return True


def undo(s) -> bool:
    if is_locked(s) or not s.undo:
        return False
    r, c, old = s.undo.pop()
    s.grid[r][c] = old
    s.focus = (r, c)
    s.focus_id += 1
    return True


def hint(s) -> bool:
    if is_locked(s):
        return False
    p = s.puzzle
    kind, cell, val = sk.logical_hint(p, s.grid)
    if kind == "contradiction":
        s.msg = ("The towers placed so far cannot lead to a solution. Check the red towers and red clues.", "error")
        return True
    if kind == "forced":
        r, c = cell
        s.msg = (f"Hint: constraint propagation (AC-3) shows row {r + 1}, column {c + 1} can only be {val}.", "success")
    else:
        cell = next(((r, c) for r in range(p.n) for c in range(p.n) if s.grid[r][c] == 0), None)
        if cell is None:
            return False
        r, c = cell
        val = p.solution[(r, c)]
        s.msg = ("Propagation alone is stuck, so one tower was revealed from the solution.", "warning")
    s.undo.append((r, c, s.grid[r][c]))
    s.grid[r][c] = val
    s.hints += 1
    s.focus = (r, c)
    s.focus_id += 1
    return True


def apply_events(s, payload) -> bool:
    """Apply the unseen part of the browser's event queue.  Returns True if anything ran.

    Each event has an increasing `seq`.  The browser re-sends events until we
    acknowledge them (`s.last_seq`), so anything with seq <= last_seq is a repeat.
    """
    init_counters(s)
    if not payload or not isinstance(payload, dict):
        return False
    events = payload.get("events")
    if not isinstance(events, list):
        return False
    good = [e for e in events if isinstance(e, dict) and isinstance(e.get("seq"), int) and not isinstance(e.get("seq"), bool)]
    ran = False
    for e in sorted(good, key=lambda e: e["seq"]):
        seq = e["seq"]
        if seq <= s.last_seq:
            continue
        s.last_seq = seq
        ran = True
        kind = e.get("kind")
        if kind == "set":
            try:
                apply_set(s, int(e["r"]), int(e["c"]), int(e["v"]))
            except (KeyError, TypeError, ValueError):
                pass
        elif kind == "undo":
            undo(s)
        elif kind == "hint":
            hint(s)
    return ran


def check_win(s, an: dict) -> bool:
    """Mark the game won the first time the board is a valid solution."""
    if an["solved"] and not s.won and not s.ai:
        s.won = True
        s.t_end = time.time()
        p = s.puzzle
        s.score = max(100, p.n * p.n * 45 - int(s.t_end - s.t0) * 2 - s.hints * 80)
        s.msg = (f"Solved! Score {s.score}.", "success")
        return True
    return False


# --------------------------------------------------------------------------- AI
def run_ai(s, max_events: int = 240) -> None:
    """Solve with MAC search, put the answer on the board, store the trace for replay."""
    p = s.puzzle
    trace: list = []
    _, stats = sk.solve_puzzle(p, trace=trace, inference="mac")
    events: List[List[int]] = []
    for ev in trace:
        r, c = ev[1]
        events.append([r, c, ev[2] if ev[0] == "assign" else 0])
    if len(events) > max_events:                        # keep the animation short
        stride = -(-len(events) // max_events)
        events = events[::stride]
    events += [[r, c, p.solution[(r, c)]] for r in range(p.n) for c in range(p.n) if (r, c) not in p.givens]
    s.grid = [[p.solution[(r, c)] for c in range(p.n)] for r in range(p.n)]
    s.replay_id += 1
    s.replay = {"id": s.replay_id, "events": events}
    s.ai, s.ai_stats, s.run_ai = True, stats.as_dict(), False
    s.msg = ("The CSP solver finished. Its statistics are below the board.", "success")


# --------------------------------------------------------------------------- view model
def elapsed(s, now: Optional[float] = None) -> float:
    return max(0.0, (s.t_end or (now or time.time())) - s.t0)


def board_args(s, an: dict, brush: int, snap: bool) -> dict:
    """Everything the browser component needs to draw the current state."""
    p = s.puzzle
    focus = list(s.focus) if s.focus else None
    return {
        "n": p.n,
        "pid": s.pid,
        "grid": [row[:] for row in s.grid],
        "givens": [list(k) for k in p.givens],
        "clues": [{"side": side, "i": i, "v": v, "st": an["clue_status"].get((side, i), "open")}
                  for side, i, v in p.shown_clues()],
        "conflicts": [list(k) for k in sorted(an["conflicts"])],
        "brush": brush,
        "snap": snap,
        "ai": bool(s.ai),
        "won": bool(s.won),
        "locked": is_locked(s),
        "focus": focus,
        "focusId": s.focus_id,
        "replay": s.replay,
        "ack": s.last_seq,
        "elapsed": elapsed(s),
        "running": not is_locked(s),
        "moves": s.moves,
        "hints": s.hints,
    }
