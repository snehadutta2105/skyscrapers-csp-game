"""
render.py -- isometric drawing helpers for the Skyscrapers game.

Projection used everywhere:
    x = column, y = row (in tile units)
    screen_x = ox + (x - y) * tw/2
    screen_y = oy + (x + y) * th/2
So row 0 is the upper-RIGHT edge of the diamond and column 0 is the
upper-LEFT edge.  Buildings are drawn back-to-front (painter's algorithm).
"""
from __future__ import annotations

import math
import random

import pygame

# ---- palette ---------------------------------------------------------------
SKY_TOP = (12, 14, 36)
SKY_BOTTOM = (70, 38, 98)
TILE_A = (40, 47, 78)
TILE_B = (48, 56, 92)
SLAB = (24, 28, 50)
TEXT = (235, 238, 250)
MUTED = (150, 158, 190)
ACCENT = (255, 212, 96)
GOOD = (96, 224, 140)
BAD = (255, 92, 104)
PANEL = (22, 25, 48)
PANEL_EDGE = (66, 72, 118)

HEIGHT_COLORS = [
    (96, 200, 226), (92, 168, 236), (124, 136, 244),
    (170, 114, 238), (222, 110, 202), (246, 124, 152),
]


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def make_background(w, h):
    surf = pygame.Surface((w, h))
    for y in range(h):
        t = y / (h - 1)
        pygame.draw.line(surf, mix(SKY_TOP, SKY_BOTTOM, t ** 1.2), (0, y), (w, y))
    rng = random.Random(4)
    for _ in range(90):
        x, y = rng.randrange(w), rng.randrange(int(h * 0.55))
        b = rng.randrange(110, 230)
        surf.set_at((x, y), (b, b, min(255, b + 20)))
    # distant skyline silhouette
    x = 0
    while x < w:
        bw = rng.randrange(30, 70)
        bh = rng.randrange(40, 150)
        pygame.draw.rect(surf, (20, 18, 44), (x, h - bh, bw, bh))
        for wy in range(h - bh + 8, h - 6, 14):
            for wx in range(x + 6, x + bw - 6, 12):
                if rng.random() < 0.22:
                    pygame.draw.rect(surf, (120, 100, 90), (wx, wy, 4, 6))
        x += bw + rng.randrange(0, 8)
    return surf


def point_in_poly(pt, poly):
    x, y = pt
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi:
            inside = not inside
        j = i
    return inside


class IsoView:
    def __init__(self, n, ox=420, top=96):
        self.n = n
        self.tw = min(150, int(600 / n))
        self.th = self.tw // 2
        self.hu = int(self.tw * 0.27)
        self.ox = ox
        self.oy = top + n * self.hu - self.th // 2 + 6
        self.cache = {}
        self.font = pygame.font.Font(None, max(22, int(self.tw * 0.34)))
        self.clue_font = pygame.font.Font(None, max(24, int(self.tw * 0.36)))

    # ---- projection ----------------------------------------------------
    def proj(self, x, y):
        return (self.ox + (x - y) * self.tw / 2, self.oy + (x + y) * self.th / 2)

    def center(self, r, c):
        return self.proj(c + 0.5, r + 0.5)

    def floor_poly(self, r, c, inset=0.0):
        cx, cy = self.center(r, c)
        hw = self.tw / 2 * (1 - inset)
        hh = self.th / 2 * (1 - inset)
        return [(cx, cy - hh), (cx + hw, cy), (cx, cy + hh), (cx - hw, cy)]

    def hit_poly(self, r, c, value):
        cx, cy = self.center(r, c)
        hw, hh = self.tw / 2, self.th / 2
        H = value * self.hu
        return [(cx, cy - hh - H), (cx + hw, cy - H), (cx + hw, cy), (cx, cy + hh),
                (cx - hw, cy), (cx - hw, cy - H)]

    def pick(self, pos, grid):
        """Cell under the mouse (front-most building first)."""
        n = self.n
        order = sorted(((r, c) for r in range(n) for c in range(n)), key=lambda rc: -(rc[0] + rc[1]))
        for r, c in order:
            if point_in_poly(pos, self.hit_poly(r, c, grid[r][c])):
                return (r, c)
        return None

    # ---- cached building sprite -------------------------------------------
    def building(self, v, style):
        key = (v, style)
        if key in self.cache:
            return self.cache[key]
        tw, th, hu = self.tw, self.th, self.hu
        inset = 0.14
        hw = tw / 2 * (1 - inset)
        hh = th / 2 * (1 - inset)
        Hh = v * hu
        w, h = tw + 4, int(th + Hh + 8)
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        cx, cy = w / 2, Hh + th / 2 + 4
        L, Rr = (cx - hw, cy), (cx + hw, cy)
        T, B = (cx, cy - hh), (cx, cy + hh)

        def up(p, d=Hh):
            return (p[0], p[1] - d)

        base = HEIGHT_COLORS[min(v, len(HEIGHT_COLORS)) - 1]
        if style == "given":
            base = mix(base, (170, 184, 208), 0.45)
        elif style == "conflict":
            base = mix(base, (240, 60, 70), 0.62)
        elif style == "ai":
            base = mix(base, (120, 255, 200), 0.35)
        top_c, left_c, right_c = shade(base, 1.12), shade(base, 0.74), shade(base, 0.52)
        pygame.draw.polygon(surf, left_c, [L, B, up(B), up(L)])
        pygame.draw.polygon(surf, right_c, [B, Rr, up(Rr), up(B)])

        def face_pt(a, b, u, vv):
            return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u - vv)

        rng = random.Random(v * 97 + 13)
        for face, (a, b, col) in enumerate(((L, B, left_c), (B, Rr, right_c))):
            for k in range(v):
                for (u0, u1) in ((0.16, 0.42), (0.58, 0.84)):
                    y0, y1 = k * hu + hu * 0.28, k * hu + hu * 0.70
                    pts = [face_pt(a, b, u0, y0), face_pt(a, b, u1, y0),
                           face_pt(a, b, u1, y1), face_pt(a, b, u0, y1)]
                    lit = rng.random() < 0.62
                    pygame.draw.polygon(surf, (255, 226, 140) if lit else shade(col, 0.55), pts)
        pygame.draw.polygon(surf, top_c, [up(T), up(Rr), up(B), up(L)])
        edge = (255, 214, 120) if style == "given" else shade(base, 1.35)
        pygame.draw.polygon(surf, edge, [up(T), up(Rr), up(B), up(L)], 2)
        pygame.draw.lines(surf, shade(base, 0.35), True, [L, B, Rr], 1)
        label = self.font.render(str(v), True, (24, 20, 48))
        surf.blit(label, label.get_rect(center=(cx, cy - Hh)))
        self.cache[key] = (surf, (cx, cy))
        return self.cache[key]

    # ---- scene pieces ------------------------------------------------------
    def draw_slab(self, screen):
        n = self.n
        top = self.proj(0, 0)
        right = self.proj(n, 0)
        bottom = self.proj(n, n)
        left = self.proj(0, n)
        d = 16
        pygame.draw.polygon(screen, shade(SLAB, 1.4), [left, bottom, (bottom[0], bottom[1] + d), (left[0], left[1] + d)])
        pygame.draw.polygon(screen, SLAB, [bottom, right, (right[0], right[1] + d), (bottom[0], bottom[1] + d)])
        pygame.draw.polygon(screen, PANEL_EDGE, [top, right, bottom, left], 2)

    def draw_floor(self, screen, r, c, highlight=None):
        col = TILE_A if (r + c) % 2 == 0 else TILE_B
        if highlight == "hover":
            col = mix(col, (255, 255, 255), 0.18)
        pygame.draw.polygon(screen, col, self.floor_poly(r, c))
        pygame.draw.polygon(screen, shade(col, 0.7), self.floor_poly(r, c), 1)

    def clue_pos(self, side, i):
        n = self.n
        d = 0.8
        if side == "T":
            return self.proj(i + 0.5, -d)
        if side == "L":
            return self.proj(-d, i + 0.5)
        if side == "B":
            return self.proj(i + 0.5, n + d)
        return self.proj(n + d, i + 0.5)

    def draw_clue(self, screen, side, i, value, status):
        if value <= 0:
            return
        cx, cy = self.clue_pos(side, i)
        s = self.tw * 0.27
        fill = {"ok": (36, 110, 70), "bad": (130, 36, 52)}.get(status, (46, 52, 92))
        edge = {"ok": GOOD, "bad": BAD}.get(status, (140, 150, 220))
        # translucent chip so a tall tower behind it is never completely hidden
        size = int(s * 2 + 6), int(s * 1.24 + 6)
        chip = pygame.Surface(size, pygame.SRCALPHA)
        mx, my = size[0] / 2, size[1] / 2
        local = [(mx, my - s * 0.62), (mx + s, my), (mx, my + s * 0.62), (mx - s, my)]
        pygame.draw.polygon(chip, fill + (226,), local)
        pygame.draw.polygon(chip, edge + (255,), local, 2)
        screen.blit(chip, (cx - mx, cy - my))
        t = self.clue_font.render(str(value), True, TEXT)
        screen.blit(t, t.get_rect(center=(cx, cy - 1)))
        # little arrow showing the viewing direction (into the board)
        dx, dy = {"T": (-1, 1), "L": (1, 1), "B": (1, -1), "R": (-1, -1)}[side]
        m = math.hypot(dx * self.tw / 2, dy * self.th / 2)
        ux, uy = dx * self.tw / 2 / m, dy * self.th / 2 / m
        px, py = cx - ux * s * 1.35, cy - uy * s * 1.35
        tip = (px + ux * 8, py + uy * 8)
        nx, ny = -uy, ux
        pygame.draw.polygon(screen, edge, [tip, (px - ux * 2 + nx * 5, py - uy * 2 + ny * 5),
                                           (px - ux * 2 - nx * 5, py - uy * 2 - ny * 5)])

    def draw_building(self, screen, r, c, v, style, lift=0.0):
        surf, anchor = self.building(v, style)
        cx, cy = self.center(r, c)
        screen.blit(surf, (cx - anchor[0], cy - anchor[1] - lift))

    def draw_outline(self, screen, r, c, v, color, width=3, lift=0.0):
        cx, cy = self.center(r, c)
        hw, hh = self.tw / 2 * 0.86, self.th / 2 * 0.86
        H = v * self.hu + lift
        floor = [(cx, cy - hh), (cx + hw, cy), (cx, cy + hh), (cx - hw, cy)]
        pygame.draw.polygon(screen, color, floor, width)
        if v:
            roof = [(x, y - H) for x, y in floor]
            pygame.draw.polygon(screen, color, roof, width)
