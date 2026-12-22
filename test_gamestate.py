"""Tests for the Streamlit-independent game state (taps, undo, hints, events, AI)."""
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import gamestate as gs
import skyscrapers as sk


def make(n=4, diff="easy", seed="7"):
    s = SimpleNamespace()
    gs.new_game(s, n, diff, seed)
    return s


def free_cell(s):
    p = s.puzzle
    return next((r, c) for r in range(p.n) for c in range(p.n) if (r, c) not in p.givens)


def ev(seq, kind="set", r=0, c=0, v=0):
    return {"seq": seq, "kind": kind, "r": r, "c": c, "v": v}


def test_brush_mapping():
    assert gs.brush_value(None, 5) == 0
    assert gs.brush_value(gs.ERASE, 5) == -1
    assert gs.brush_value(3, 5) == 3
    assert gs.brush_value(9, 5) == 0


def test_set_and_undo():
    s = make()
    r, c = free_cell(s)
    assert gs.apply_set(s, r, c, 2)
    assert s.grid[r][c] == 2 and s.moves == 1
    assert not gs.apply_set(s, r, c, 2)          # no change
    assert gs.undo(s)
    assert s.grid[r][c] == 0
    assert not gs.undo(s)


def test_givens_are_locked_and_values_validated():
    s = make()
    g = next(iter(s.puzzle.givens))
    assert not gs.apply_set(s, g[0], g[1], 1 if s.puzzle.givens[g] != 1 else 2)
    r, c = free_cell(s)
    assert not gs.apply_set(s, r, c, s.puzzle.n + 1)
    assert not gs.apply_set(s, -1, 0, 1)


def test_events_are_deduplicated_by_seq():
    s = make()
    r, c = free_cell(s)
    payload = {"events": [ev(1, r=r, c=c, v=1)]}
    assert gs.apply_events(s, payload)
    assert s.grid[r][c] == 1 and s.last_seq == 1
    assert not gs.apply_events(s, payload)       # re-sent by the browser: ignored
    assert s.moves == 1
    payload["events"].append(ev(2, r=r, c=c, v=2))
    assert gs.apply_events(s, payload)
    assert s.grid[r][c] == 2 and s.moves == 2 and s.last_seq == 2


def test_events_in_one_batch_apply_in_order_and_junk_is_ignored():
    s = make()
    r, c = free_cell(s)
    batch = {"events": [ev(3, r=r, c=c, v=3), ev(2, r=r, c=c, v=2), {"seq": "x"}, "bad", ev(4, kind="undo")]}
    assert gs.apply_events(s, batch)
    assert s.grid[r][c] == 2                      # 2 set, 3 set, then undo -> back to 2
    assert not gs.apply_events(s, None)
    assert not gs.apply_events(s, {"events": "nope"})


def test_undo_and_hint_events():
    s = make()
    assert gs.apply_events(s, {"events": [ev(1, kind="hint")]})
    assert s.hints == 1 and s.focus is not None and s.focus_id >= 1
    assert gs.apply_events(s, {"events": [ev(2, kind="undo")]})
    assert s.focus is not None


def test_hint_fills_a_cell_consistent_with_the_solution_when_forced():
    s = make(5, "medium", "3")
    before = sum(v != 0 for row in s.grid for v in row)
    assert gs.hint(s)
    after = sum(v != 0 for row in s.grid for v in row)
    assert after in (before, before + 1)
    r, c = s.focus
    assert s.grid[r][c] == s.puzzle.solution[(r, c)]


def test_win_detection_and_locking():
    s = make()
    p = s.puzzle
    s.grid = [[p.solution[(r, c)] for c in range(p.n)] for r in range(p.n)]
    an = sk.analyze(p, s.grid)
    assert gs.check_win(s, an) and s.won and s.score >= 100
    assert not gs.check_win(s, an)                # only once
    r, c = free_cell(s)
    assert not gs.apply_set(s, r, c, 0)           # locked after the win
    assert not gs.hint(s) and not gs.undo(s)


def test_ai_solve_sets_solution_and_replay():
    s = make(5, "hard", "11")
    gs.run_ai(s)
    p = s.puzzle
    assert s.ai and not s.run_ai
    assert all(s.grid[r][c] == p.solution[(r, c)] for r in range(p.n) for c in range(p.n))
    assert s.replay["events"] and s.replay["id"] == s.replay_id
    assert s.ai_stats["nodes"] > 0
    assert not gs.check_win(s, sk.analyze(p, s.grid))   # AI solutions do not score
    ids = s.replay_id
    gs.reset_board(s)
    assert s.replay is None and not s.ai
    gs.run_ai(s)
    assert s.replay_id == ids + 1


def test_counters_survive_a_new_puzzle():
    s = make()
    r, c = free_cell(s)
    gs.apply_events(s, {"events": [ev(5, r=r, c=c, v=1)]})
    pid = s.pid
    gs.new_game(s, 5, "easy", "9")
    assert s.pid == pid + 1 and s.last_seq == 5 and s.n == 5


def test_board_args_are_json_ready():
    import json
    s = make(6, "medium", "5")
    gs.apply_events(s, {"events": [ev(1, r=free_cell(s)[0], c=free_cell(s)[1], v=1)]})
    args = gs.board_args(s, sk.analyze(s.puzzle, s.grid), 2, True)
    json.dumps(args)
    assert args["n"] == 6 and args["ack"] == 1 and args["brush"] == 2 and not args["locked"]
    assert len(args["clues"]) == len(s.puzzle.shown_clues())
    assert {c["st"] for c in args["clues"]} <= {"ok", "bad", "open"}
