"""
app.py -- Skyscrapers CSP: the web game (Streamlit).

    streamlit run app.py

The page is Python.  The isometric board is a small custom Streamlit component
(components/board/index.html) that handles taps, rotation and pinch-zoom in the
browser and reports the player's moves back to Python.  Every rule check, hint,
puzzle and solver step still comes from the CSP engine (csp.py / skyscrapers.py).
"""
import os

import streamlit as st
import streamlit.components.v1 as components

import gamestate as gs
import skyscrapers as sk

st.set_page_config(page_title="Skyscrapers CSP", page_icon="🏙️", layout="wide", initial_sidebar_state="auto")

_board = components.declare_component(
    "skyscrapers_board", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "components", "board")
)

# Colours are neutral (transparent tints, inherited text) so the page reads well
# in both Streamlit's light and dark themes, on phones and on desktops.
st.markdown(
    """
<style>
.block-container {padding-top: 2.2rem; padding-bottom: 2.5rem; max-width: 1280px;}
h1 {letter-spacing: .06em; font-weight: 800; padding-bottom: .1rem;}
.sub {opacity: .72; font-size: .95rem; margin: -.4rem 0 .9rem;}
.chip {display:flex; justify-content:space-between; align-items:center; gap:.6rem; padding:8px 12px;
       border-radius:12px; margin-bottom:6px; font-size:.95rem; border:1px solid rgba(128,134,180,.45);
       background:rgba(128,134,180,.12);}
.chip.ok {border-color:#2fbf71; background:rgba(47,191,113,.16);}
.chip.bad {border-color:#ff5c68; background:rgba(255,92,104,.16);}
.chip b {font-variant-numeric: tabular-nums; white-space:nowrap;}
.stats {display:flex; flex-wrap:wrap; gap:8px; margin:2px 0 10px;}
.stat {flex:1 1 90px; text-align:center; padding:8px 6px; border-radius:12px;
       border:1px solid rgba(128,134,180,.35); background:rgba(128,134,180,.10);}
.stat span {display:block; font-size:.74rem; opacity:.7; text-transform:uppercase; letter-spacing:.06em;}
.stat b {font-size:1.25rem; font-variant-numeric: tabular-nums;}
.lbl {font-size:.82rem; opacity:.75; margin:.2rem 0 .1rem; text-transform:uppercase; letter-spacing:.06em;}
button[data-testid="stBaseButton-primary"] {background:#6a5cf0; border-color:#6a5cf0; color:#fff;}
button[data-testid="stBaseButton-primary"]:hover {background:#5547d8; border-color:#5547d8;}
div[data-testid="stSegmentedControl"] button {min-height: 2.5rem;}
@media (max-width: 640px) {
  .block-container {padding: 1.4rem .8rem 2rem;}
  h1 {font-size: 1.7rem;}
  .stat b {font-size: 1.1rem;}
}
</style>
""",
    unsafe_allow_html=True,
)

SIZES = [4, 5, 6]
DIFFS = ["easy", "medium", "hard"]
s = st.session_state


# --------------------------------------------------------------------------- callbacks
def _clear_brush():
    s.brush_side = None
    s.brush_main = None


def on_generate():
    n = s.get("size_choice") or s.n
    d = s.get("diff_choice") or s.diff
    gs.new_game(s, n, d, s.get("seed_text", ""))
    _clear_brush()


def on_brush(src, dst):
    def cb():
        s[dst] = s[src]
    return cb


def on_ai():
    if not s.won:
        s.run_ai = True


def on_hint():
    gs.hint(s)


def on_undo():
    gs.undo(s)


def on_reset():
    gs.reset_board(s)


# --------------------------------------------------------------------------- helpers
def chip(label, ok, total, bad):
    cls = "bad" if bad else ("ok" if ok == total else "")
    st.markdown(f'<div class="chip {cls}"><span>{label}</span><b>{ok}/{total}</b></div>', unsafe_allow_html=True)


def compare_strategies(p):
    configs = [
        ("Plain backtracking", dict(mrv=False, inference="none")),
        ("+ MRV heuristic", dict(mrv=True, inference="none")),
        ("+ MRV + forward checking", dict(mrv=True, inference="fc")),
        ("+ MRV + AC-3 (MAC)", dict(mrv=True, inference="mac")),
        ("+ MRV + AC-3 + LCV", dict(mrv=True, inference="mac", lcv=True)),
    ]
    rows = []
    for name, kw in configs:
        sols, stt = sk.solve_puzzle(p, node_limit=60000, time_limit=3.0, **kw)
        rows.append({
            "Strategy": name,
            "Solved": "yes" if sols else "no (limit reached)",
            "Assignments tried": stt.nodes,
            "Backtracks": stt.backtracks,
            "Time (ms)": round(stt.time_ms, 1),
        })
    return rows


def brush_control(key, other, label_visible=True):
    p = s.puzzle
    opts = list(range(1, p.n + 1)) + [gs.ERASE]
    st.segmented_control(
        "Tower height", opts, key=key, selection_mode="single",
        format_func=lambda v: "⌫" if v == gs.ERASE else str(v),
        on_change=on_brush(key, other), disabled=gs.is_locked(s), width="stretch",
        label_visibility="visible" if label_visible else "collapsed",
        help="Pick a height, then tap cells to place it. Pick nothing to tap-cycle: one tap = 1, two taps = 2, and so on. "
             "The eraser clears the cells you tap.",
    )


# --------------------------------------------------------------------------- boot
if "puzzle" not in s:
    with st.spinner("Building a puzzle..."):
        gs.new_game(s, 5, "medium")
    s.size_choice, s.diff_choice, s.seed_text = 5, "medium", ""
    _clear_brush()
s.setdefault("snap_view", True)

if s.run_ai:
    gs.run_ai(s)

p = s.puzzle
an = sk.analyze(p, s.grid)
just_won = gs.check_win(s, an)
if just_won:
    st.balloons()

# --------------------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("New puzzle")
    st.segmented_control("Board size", SIZES, key="size_choice", selection_mode="single",
                         format_func=lambda v: f"{v}×{v}", width="stretch")
    st.segmented_control("Difficulty", DIFFS, key="diff_choice", selection_mode="single",
                         format_func=str.capitalize, width="stretch")
    with st.expander("Puzzle seed (optional)"):
        st.text_input("Seed", key="seed_text", label_visibility="collapsed", placeholder="e.g. 42",
                      help="The same seed, size and difficulty always give the same puzzle.")
    st.button("Generate puzzle", type="primary", width="stretch", icon=":material/casino:", on_click=on_generate,
              key="gen_side")
    st.caption(f"Current: {p.n}×{p.n}, {s.diff}, seed {s.seed}")
    st.divider()
    st.subheader("Place towers")
    brush_control("brush_side", "brush_main")
    st.checkbox("Snap rotation to 90° when released", key="snap_view")
    st.divider()
    with st.expander("How to play", expanded=False):
        st.markdown(
            """
**Goal** Fill the grid with towers of height 1 to N.

**Rows and columns** A height may appear only once in each row and each column.

**Clues** A number on an edge says how many towers you can *see* looking along that line.
Taller towers hide shorter ones. A clue of 1 means the tallest tower is right next to it.

**On the board**
- Tap a slot: 1 tap = height 1, 2 taps = height 2, and so on, then empty again.
- Or pick a height in *Tower height* and tap the slots to place it.
- Drag to rotate, pinch or scroll to zoom, two fingers or right-drag to pan.
- Gold roofs are locked. Green clues are satisfied, red ones are broken.

**Keyboard** arrows select, 1-9 place, Backspace clears, Q/E rotate, +/- zoom, V reset view, U undo, H hint.
"""
        )
    st.caption("Built by Anushka Roy · Narula Institute of Technology")

# --------------------------------------------------------------------------- main
st.title("SKYSCRAPERS")
st.markdown('<div class="sub">A constraint-satisfaction puzzle: every slot is a variable, heights are its domain, the rules are constraints.</div>',
            unsafe_allow_html=True)

left, right = st.columns([5, 3], gap="large")

with left:
    brush = gs.brush_value(s.get("brush_main"), p.n)
    payload = _board(**gs.board_args(s, an, brush, bool(s.snap_view)), key="board", default=None)
    if gs.apply_events(s, payload):
        st.rerun()

    st.markdown('<div class="lbl">Tower height</div>', unsafe_allow_html=True)
    brush_control("brush_main", "brush_side", label_visible=False)

    with st.container(horizontal=True):
        st.button("Undo", icon=":material/undo:", on_click=on_undo, disabled=gs.is_locked(s) or not s.undo, key="b_undo", width="stretch")
        st.button("Hint", icon=":material/lightbulb:", on_click=on_hint, disabled=gs.is_locked(s), key="b_hint", width="stretch")
        st.button("Reset", icon=":material/restart_alt:", on_click=on_reset, key="b_reset", width="stretch")
        st.button("AI solve", icon=":material/smart_toy:", on_click=on_ai, disabled=s.won, key="b_ai", width="stretch")
        st.button("New puzzle", icon=":material/casino:", on_click=on_generate, key="gen_main", width="stretch", type="primary")

    st.caption("Size and difficulty: open the sidebar (» at the top left on a phone).")

with right:
    total = p.n * p.n
    placed = an["filled"]
    st.markdown(
        f'<div class="stats"><div class="stat"><span>Placed</span><b>{placed}/{total}</b></div>'
        f'<div class="stat"><span>Moves</span><b>{s.moves}</b></div>'
        f'<div class="stat"><span>Hints</span><b>{s.hints}</b></div></div>',
        unsafe_allow_html=True,
    )
    st.progress(placed / total)

    st.markdown('<div class="lbl">Constraints</div>', unsafe_allow_html=True)
    chip("Rows: no repeated height", an["rows_ok"], p.n, an["rows_bad"])
    chip("Columns: no repeated height", an["cols_ok"], p.n, an["cols_bad"])
    chip("Clues: towers visible", an["clues_ok"], an["clues_total"], an["clues_bad"])

    text, kind = s.msg
    if s.won:
        st.success(f"Solved! Score {s.score}. Press New puzzle to play again.", icon=":material/emoji_events:")
    elif text:
        getattr(st, kind)(text)

    problems = sk.describe_violations(p, s.grid)
    if problems and not s.ai:
        with st.expander(f"Broken constraints ({len(problems)})", expanded=False):
            for m in problems:
                st.markdown(f"- {m}")

    with st.expander("How this is a CSP"):
        f = s.info
        st.markdown(
            f"- **Variables:** {f['variables']} cells\n"
            f"- **Domain:** heights 1 to {f['domain']}\n"
            f"- **Binary constraints:** {f['neq']} 'not equal' rules (rows and columns)\n"
            f"- **n-ary constraints:** {f['clue']} visibility rules (one per clue shown)\n"
            f"- Hints use constraint propagation (AC-3); *AI solve* replays backtracking search."
        )

# --------------------------------------------------------------------------- solver output
if s.ai and s.ai_stats:
    st.subheader("Solver statistics")
    a = s.ai_stats
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Assignments tried", a["nodes"])
    m2.metric("Backtracks", a["backtracks"])
    m3.metric("Values pruned by AC-3", a["prunings"])
    m4.metric("Time", f"{a['time_ms']:.1f} ms")

st.divider()
if st.button("Compare search strategies on this puzzle", icon=":material/analytics:"):
    with st.spinner("Running five solver configurations..."):
        s.compare = compare_strategies(p)
if s.compare:
    st.markdown("**Same puzzle, five search strategies** (each run stops after 60,000 assignments or 3 seconds)")
    st.dataframe(s.compare, hide_index=True, width="stretch")
