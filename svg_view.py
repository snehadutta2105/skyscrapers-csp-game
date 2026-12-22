"""
svg_view.py -- isometric city drawn as an SVG string (pure Python, no images).

The Streamlit app embeds the returned SVG, so the game has the same
isometric look as the Pygame version without needing a graphics library.

Projection (x = column, y = row, in tile units):
    screen_x = ox + (x - y) * TW / 2
    screen_y = oy + (x + y) * TH / 2
Buildings are painted back to front (painter's algorithm).
"""
from __future__ import annotations

import random
from typing import Dict, Iterable, Optional, Tuple

import skyscrapers as sk

TW, TH = 100, 50
HU = 27                      # pixels of height per floor
HEIGHT_COLORS = [
    (96, 200, 226), (92, 168, 236), (124, 136, 244),
    (170, 114, 238), (222, 110, 202), (246, 124, 152),
]
GOLD = "#ffd460"
GOOD = "#60e08c"
BAD = "#ff5c68"


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in c)


def _mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _shade(c, f):
    return tuple(v * f for v in c)


def _pts(points: Iterable[Tuple[float, float]]) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


class Iso:
    def __init__(self, n: int):
        self.n = n
        self.width = int((n + 1.6) * TW) + 20
        self.ox = self.width / 2
        self.oy = n * HU + 88
        self.height = int(self.oy + (2 * n + 1.8) * TH / 2 + 56)

    def proj(self, x: float, y: float):
        return (self.ox + (x - y) * TW / 2, self.oy + (x + y) * TH / 2)

    def center(self, r: int, c: int):
        return self.proj(c + 0.5, r + 0.5)

    def clue_pos(self, side: str, i: int):
        n = self.n
        d = 1.05 if side in ("T", "L") else 0.8     # back edges sit a little further out
        if side == "T":
            return self.proj(i + 0.5, -d)
        if side == "L":
            return self.proj(-d, i + 0.5)
        if side == "B":
            return self.proj(i + 0.5, n + d)
        return self.proj(n + d, i + 0.5)


def render_svg(
    puzzle: sk.Puzzle,
    grid,
    analysis: dict,
    selected: Optional[Tuple[int, int]] = None,
    ai: bool = False,
    focus: Optional[Tuple[int, int]] = None,
    celebrate: bool = False,
) -> str:
    n = puzzle.n
    iso = Iso(n)
    W, H = iso.width, iso.height
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'style="width:100%;height:auto;border-radius:14px" role="img" '
        f'aria-label="Isometric Skyscrapers board">',
        '<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#0c0e24"/><stop offset="1" stop-color="#46266a"/>'
        "</linearGradient></defs>",
        f'<rect width="{W}" height="{H}" fill="url(#sky)"/>',
    ]
    rng = random.Random(4)
    for _ in range(60):
        out.append(f'<circle cx="{rng.randrange(W)}" cy="{rng.randrange(int(H * 0.5))}" r="{rng.choice([0.7, 1, 1.4])}" fill="#dfe4ff" opacity="{rng.uniform(0.35, 0.9):.2f}"/>')
    x = 0
    while x < W:  # distant skyline
        bw, bh = rng.randrange(26, 60), rng.randrange(26, 90)
        out.append(f'<rect x="{x}" y="{H - bh}" width="{bw}" height="{bh}" fill="#14122c"/>')
        for wy in range(H - bh + 8, H - 6, 13):
            for wx in range(x + 5, x + bw - 7, 11):
                if rng.random() < 0.2:
                    out.append(f'<rect x="{wx}" y="{wy}" width="3" height="5" fill="#8a7466"/>')
        x += bw + rng.randrange(0, 6)

    # --- slab and floor tiles
    top, right = iso.proj(0, 0), iso.proj(n, 0)
    bottom, left = iso.proj(n, n), iso.proj(0, n)
    d = 14
    out.append(f'<polygon points="{_pts([left, bottom, (bottom[0], bottom[1] + d), (left[0], left[1] + d)])}" fill="#2f3560"/>')
    out.append(f'<polygon points="{_pts([bottom, right, (right[0], right[1] + d), (bottom[0], bottom[1] + d)])}" fill="#181c36"/>')
    for r in range(n):
        for c in range(n):
            cx, cy = iso.center(r, c)
            tile = [(cx, cy - TH / 2), (cx + TW / 2, cy), (cx, cy + TH / 2), (cx - TW / 2, cy)]
            fill = "#282f4e" if (r + c) % 2 == 0 else "#303860"
            out.append(f'<polygon points="{_pts(tile)}" fill="{fill}" stroke="#1a1f3a" stroke-width="1"/>')
    out.append(f'<polygon points="{_pts([top, right, bottom, left])}" fill="none" stroke="#4a5090" stroke-width="2"/>')

    # --- buildings, back to front
    conflicts = analysis["conflicts"]
    cells = sorted(((r, c) for r in range(n) for c in range(n)), key=lambda rc: rc[0] + rc[1])
    for r, c in cells:
        v = grid[r][c]
        if not v:
            continue
        if (r, c) in puzzle.givens:
            style = "given"
        elif (r, c) in conflicts:
            style = "conflict"
        elif ai:
            style = "ai"
        else:
            style = "normal"
        out.append(_building(iso, r, c, v, style, lift=(6 if celebrate and (r + c) % 2 == 0 else 0)))

    # --- clues on top of the city
    for side, i, clue in puzzle.shown_clues():
        out.append(_clue(iso, side, i, clue, analysis["clue_status"].get((side, i))))

    # --- selection / AI focus outline
    for cell, col in ((selected, GOLD), (focus, "#78ffc8")):
        if cell:
            r, c = cell
            out.append(_outline(iso, r, c, grid[r][c], col))
    out.append("</svg>")
    return "".join(out)


def _building(iso: Iso, r: int, c: int, v: int, style: str, lift: float = 0) -> str:
    cx, cy = iso.center(r, c)
    cy -= lift
    inset = 0.14
    hw, hh = TW / 2 * (1 - inset), TH / 2 * (1 - inset)
    H = v * HU
    base = HEIGHT_COLORS[min(v, len(HEIGHT_COLORS)) - 1]
    if style == "given":
        base = _mix(base, (170, 184, 208), 0.45)
    elif style == "conflict":
        base = _mix(base, (240, 60, 70), 0.62)
    elif style == "ai":
        base = _mix(base, (120, 255, 200), 0.35)
    top_c, left_c, right_c = _shade(base, 1.12), _shade(base, 0.74), _shade(base, 0.52)
    L, Rr, T, B = (cx - hw, cy), (cx + hw, cy), (cx, cy - hh), (cx, cy + hh)

    def up(p, dd=H):
        return (p[0], p[1] - dd)

    parts = [f'<g data-cell="{r},{c}">',
             f'<polygon points="{_pts([L, B, up(B), up(L)])}" fill="{_hex(left_c)}"/>',
             f'<polygon points="{_pts([B, Rr, up(Rr), up(B)])}" fill="{_hex(right_c)}"/>']
    rng = random.Random(v * 97 + r * 13 + c * 7)

    def fp(a, b, u, vv):
        return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u - vv)

    for a, b, col in ((L, B, left_c), (B, Rr, right_c)):
        for k in range(v):
            for u0, u1 in ((0.16, 0.42), (0.58, 0.84)):
                y0, y1 = k * HU + HU * 0.28, k * HU + HU * 0.70
                lit = rng.random() < 0.62
                fill = "#ffe28c" if lit else _hex(_shade(col, 0.55))
                parts.append(f'<polygon points="{_pts([fp(a, b, u0, y0), fp(a, b, u1, y0), fp(a, b, u1, y1), fp(a, b, u0, y1)])}" fill="{fill}"/>')
    edge = GOLD if style == "given" else _hex(_shade(base, 1.35))
    roof = [up(T), up(Rr), up(B), up(L)]
    parts.append(f'<polygon points="{_pts(roof)}" fill="{_hex(top_c)}" stroke="{edge}" stroke-width="2"/>')
    rx, ry = cx, cy - H
    parts.append(f'<text x="{rx:.1f}" y="{ry + 7:.1f}" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" '
                 f'font-weight="700" font-size="22" fill="#181430">{v}</text>')
    parts.append("</g>")
    return "".join(parts)


def _clue(iso: Iso, side: str, i: int, value: int, status: Optional[str]) -> str:
    cx, cy = iso.clue_pos(side, i)
    s = TW * 0.27
    fill = {"ok": "#246e46", "bad": "#822434"}.get(status, "#2e345c")
    edge = {"ok": GOOD, "bad": BAD}.get(status, "#8c96dc")
    poly = [(cx, cy - s * 0.62), (cx + s, cy), (cx, cy + s * 0.62), (cx - s, cy)]
    dx, dy = {"T": (-1, 1), "L": (1, 1), "B": (1, -1), "R": (-1, -1)}[side]
    # small arrow showing the viewing direction (into the board)
    import math
    m = math.hypot(dx * TW / 2, dy * TH / 2)
    ux, uy = dx * TW / 2 / m, dy * TH / 2 / m
    px, py = cx - ux * s * 1.3, cy - uy * s * 1.3
    tip = (px + ux * 8, py + uy * 8)
    nx, ny = -uy, ux
    arrow = [tip, (px - ux * 2 + nx * 5, py - uy * 2 + ny * 5), (px - ux * 2 - nx * 5, py - uy * 2 - ny * 5)]
    return (f'<g data-clue="{side}{i}"><polygon points="{_pts(poly)}" fill="{fill}" stroke="{edge}" stroke-width="2.5"/>'
            f'<polygon points="{_pts(arrow)}" fill="{edge}"/>'
            f'<text x="{cx:.1f}" y="{cy + 6:.1f}" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" '
            f'font-weight="700" font-size="19" fill="#f0f2ff">{value}</text></g>')


def _outline(iso: Iso, r: int, c: int, v: int, color: str) -> str:
    cx, cy = iso.center(r, c)
    hw, hh = TW / 2 * 0.86, TH / 2 * 0.86
    floor = [(cx, cy - hh), (cx + hw, cy), (cx, cy + hh), (cx - hw, cy)]
    s = f'<polygon points="{_pts(floor)}" fill="none" stroke="{color}" stroke-width="3.5"/>'
    if v:
        roof = [(x, y - v * HU) for x, y in floor]
        s += f'<polygon points="{_pts(roof)}" fill="none" stroke="{color}" stroke-width="3.5"/>'
    return s
