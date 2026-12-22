# Skyscrapers CSP

An isometric logic-puzzle game whose rules are modelled as a **Constraint Satisfaction Problem (CSP)** and solved by a CSP engine written from scratch in Python.

**Play online:** `https://skyscrapers-csp.streamlit.app`  
**Course project:** Artificial Intelligence, Assignment 1 (CSP game)  
**Author:** Sneha Dutta, B.Tech CSE (2025 batch), 3rd semester, Narula Institute of Technology  
Student code NIT/2025/0925 · Roll no. 127250600051

![Playing Skyscrapers on a desktop](docs/screenshots/02_desktop_playing.png)

<img src="docs/screenshots/05_mobile_playing.png" alt="Playing on a phone" width="280">

## The game

Fill an N x N city grid with towers of height 1 to N so that

1. no height repeats in any **row**,
2. no height repeats in any **column**,
3. every **clue** on the edge equals the number of towers you can *see* looking along that line (taller towers hide shorter ones).

Board sizes 4x4, 5x5 and 6x6; Easy, Medium and Hard difficulty. Every generated puzzle has exactly one solution.

Features:

- **Play directly on the board.** Tap a slot once for a height-1 tower, twice for height 2, and so on (it wraps back to empty). Or pick a height in the sidebar (or under the board) and tap slots to place it. The eraser clears the slots you tap; right-click also clears.
- **Rotate, zoom and pan the city.** Drag to rotate (it snaps to the nearest 90 degrees), pinch or scroll to zoom, two fingers or right-drag to pan, and use the on-board buttons or `FIT` to reset the view.
- **Works on phones and desktops.** The layout stacks on small screens, the board resizes, and touch gestures are supported.
- Live constraint feedback (green = satisfied, red = broken), a plain-English list of broken rules, logical hints (constraint propagation), undo, timer and score.
- An **AI solve** mode that replays the solver on the board, and a table that compares search strategies on the current puzzle.
- Keyboard shortcuts: arrows select, 1-9 place, Backspace clears, Q/E rotate, +/- zoom, V reset view, U undo, H hint.

## CSP formulation

| Element | Skyscrapers |
| --- | --- |
| Variables | one per cell `(row, col)` |
| Domain | `{1, ..., N}` |
| Binary constraints | cells in the same row differ; cells in the same column differ |
| n-ary constraints | visible towers along each clue's line = the clue |

The engine (`csp.py`) implements backtracking search with MRV and LCV ordering, forward checking, AC-3 arc consistency (maintained during search) and custom propagators for n-ary constraints.

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Optional desktop edition (Pygame): `pip install -r requirements-desktop.txt` then `python main.py`.

## Tests and benchmark

```bash
pip install pytest
python -m pytest -q                # 45 tests
python benchmark.py                # compares search strategies, writes benchmark_results.csv
```

## Project layout

| File | Purpose |
| --- | --- |
| `csp.py` | generic CSP engine (search, heuristics, inference) |
| `skyscrapers.py` | Skyscrapers model, puzzle generator, analysis, hints |
| `gamestate.py` | game rules and moves (taps, undo, hints, AI solve), independent of Streamlit |
| `app.py` | Streamlit web interface (the deployed game) |
| `components/board/index.html` | interactive isometric board (canvas): taps, rotate, pinch-zoom |
| `svg_view.py` | static SVG rendering of the board, used in tests |
| `main.py`, `render.py` | optional Pygame desktop interface |
| `benchmark.py`, `tests/` | benchmark and automated tests |

## Deploy on Streamlit Community Cloud

1. Push this folder to a public GitHub repository.
2. Go to <https://share.streamlit.io>, sign in with GitHub and choose **Create app**.
3. Pick the repository and branch `main`, set **Main file path** to `app.py`, open *Advanced settings* and choose Python 3.12 or 3.13.
   Make sure the `components/` folder and the hidden `.streamlit/` folder are included in the upload.
4. Click **Deploy**. The app gets a public `*.streamlit.app` link.
