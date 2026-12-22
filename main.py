"""
Skyscrapers CSP -- an isometric puzzle game powered by a constraint solver.

Run on desktop:   python main.py
Run in browser:   built with pygbag (see README) - the loop below is async so
                  the very same file works on the web.
"""
import asyncio
import math
import random
import time

import pygame

import render as R
import skyscrapers as sk

W, H = 1180, 740
PANEL_X = 800
FPS = 60


def wrap(font, text, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if font.size(t)[0] <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


class Button:
    def __init__(self, rect, label, key, kind="normal"):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.key = key
        self.kind = kind
        self.active = False
        self.enabled = True

    def draw(self, screen, font, mouse):
        hov = self.enabled and self.rect.collidepoint(mouse)
        base = (52, 60, 112)
        if self.kind == "accent":
            base = (180, 120, 40)
        if self.active:
            base = (92, 84, 200)
        if not self.enabled:
            base = (36, 38, 62)
        if hov:
            base = R.mix(base, (255, 255, 255), 0.15)
        pygame.draw.rect(screen, base, self.rect, border_radius=8)
        pygame.draw.rect(screen, R.PANEL_EDGE if not self.active else R.ACCENT, self.rect, 2, border_radius=8)
        col = R.TEXT if self.enabled else (100, 104, 130)
        t = font.render(self.label, True, col)
        screen.blit(t, t.get_rect(center=self.rect.center))


class Game:
    def __init__(self, screen):
        self.screen = screen
        self.bg = R.make_background(W, H)
        self.f_title = pygame.font.Font(None, 50)
        self.f_h = pygame.font.Font(None, 28)
        self.f_body = pygame.font.Font(None, 23)
        self.f_small = pygame.font.Font(None, 20)
        self.f_big = pygame.font.Font(None, 72)
        self.n = 5
        self.diff = "medium"
        self.seed_rng = random.Random()
        self.show_help = True
        self.busy = False
        self.msg = ("Click a tower slot, then press a number.", R.MUTED)
        self.hover = None
        self.new_puzzle()

    # ------------------------------------------------------------------ setup
    def new_puzzle(self, n=None, diff=None):
        if n:
            self.n = n
        if diff:
            self.diff = diff
        self.busy = True
        self.draw()
        pygame.display.flip()
        self.puzzle = sk.generate(self.n, self.diff, self.seed_rng)
        self.busy = False
        self.view = R.IsoView(self.n)
        self.reset_grid()
        self.info = sk.formulation_summary(self.puzzle)
        self.build_buttons()
        self.msg = (f"New {self.diff} {self.n}x{self.n} puzzle. Good luck!", R.MUTED)

    def reset_grid(self):
        p = self.puzzle
        self.grid = [[p.givens.get((r, c), 0) for c in range(p.n)] for r in range(p.n)]
        self.undo = []
        self.sel = None
        self.mode = "play"          # play | ai | ai_done | won
        self.t0 = time.time()
        self.elapsed = 0.0
        self.moves = 0
        self.hints = 0
        self.score = 0
        self.trace = []
        self.trace_i = 0
        self.trace_acc = 0.0
        self.ai_stats = None
        self.ai_focus = None
        self.ai_cells = set()
        self.win_t0 = 0.0
        self.refresh()

    def build_buttons(self):
        x0 = PANEL_X + 22
        self.btn_digits = []
        for i in range(self.n):
            self.btn_digits.append(Button((x0 + i * 47, 352, 40, 40), str(i + 1), ("digit", i + 1)))
        self.btn_digits.append(Button((x0 + self.n * 47, 352, 40, 40), "x", ("digit", 0)))
        self.btn_actions = [
            Button((x0, 408, 100, 38), "New", ("act", "new"), "accent"),
            Button((x0 + 108, 408, 100, 38), "Hint", ("act", "hint")),
            Button((x0 + 216, 408, 100, 38), "Undo", ("act", "undo")),
            Button((x0, 454, 150, 38), "AI Solve", ("act", "ai")),
            Button((x0 + 158, 454, 74, 38), "Reset", ("act", "reset")),
            Button((x0 + 240, 454, 76, 38), "Help", ("act", "help")),
        ]
        self.btn_sizes = [Button((x0 + i * 66, 528, 58, 32), str(s), ("size", s)) for i, s in enumerate((4, 5, 6))]
        self.btn_diffs = [Button((x0 + i * 106, 598, 100, 32), d.capitalize(), ("diff", d))
                          for i, d in enumerate(("easy", "medium", "hard"))]
        self.all_buttons = self.btn_digits + self.btn_actions + self.btn_sizes + self.btn_diffs

    # ------------------------------------------------------------------ logic
    def refresh(self):
        self.an = sk.analyze(self.puzzle, self.grid)
        if self.mode == "play" and self.an["solved"]:
            self.mode = "won"
            self.win_t0 = time.time()
            n = self.n
            self.score = max(100, n * n * 45 - int(self.elapsed) * 2 - self.hints * 80)
            self.msg = (f"Solved in {self.fmt_time(self.elapsed)} - every constraint is satisfied!", R.GOOD)

    @staticmethod
    def fmt_time(t):
        return f"{int(t) // 60:02d}:{int(t) % 60:02d}"

    def set_cell(self, r, c, v):
        if self.mode != "play" or (r, c) in self.puzzle.givens:
            return
        old = self.grid[r][c]
        if old == v:
            return
        self.undo.append((r, c, old))
        self.grid[r][c] = v
        self.moves += 1
        self.refresh()

    def do_undo(self):
        if self.mode != "play" or not self.undo:
            return
        r, c, old = self.undo.pop()
        self.grid[r][c] = old
        self.refresh()

    def do_hint(self):
        if self.mode != "play":
            return
        kind, cell, val = sk.logical_hint(self.puzzle, self.grid)
        if kind == "contradiction":
            self.msg = ("Hint: the towers you placed cannot lead to a solution. Look for red cells or clues.", R.BAD)
            return
        if kind == "forced":
            r, c = cell
            self.set_cell(r, c, val)
            self.sel = cell
            self.hints += 1
            self.msg = (f"Hint: propagating the constraints shows row {r + 1}, column {c + 1} can only be {val}.", R.ACCENT)
            return
        for r in range(self.n):
            for c in range(self.n):
                if self.grid[r][c] == 0:
                    self.set_cell(r, c, self.puzzle.solution[(r, c)])
                    self.sel = (r, c)
                    self.hints += 1
                    self.msg = ("Hint: simple propagation is stuck, so one cell was revealed from the solution.", R.ACCENT)
                    return

    def start_ai(self):
        if self.mode == "ai":
            self.stop_ai()
            return
        trace = []
        _, stats = sk.solve_puzzle(self.puzzle, trace=trace, inference="mac")
        self.ai_stats = stats
        self.trace = trace
        self.trace_i = 0
        self.trace_acc = 0.0
        p = self.puzzle
        self.grid = [[p.givens.get((r, c), 0) for c in range(p.n)] for r in range(p.n)]
        self.ai_cells = set()
        self.mode = "ai"
        self.sel = None
        self.refresh()
        self.msg = ("The CSP solver is searching: it assigns a tower, propagates, and backtracks on dead ends.", R.ACCENT)

    def stop_ai(self):
        self.mode = "ai_done"
        self.finish_ai()

    def finish_ai(self):
        for (r, c), v in self.puzzle.solution.items():
            self.grid[r][c] = v
        self.ai_focus = None
        self.mode = "ai_done"
        s = self.ai_stats
        self.refresh()
        self.msg = (f"Solver finished: {s.nodes} assignments, {s.backtracks} backtracks, {s.prunings} values pruned, {s.time_ms:.1f} ms.", R.GOOD)

    # ------------------------------------------------------------------ input
    def act(self, key):
        kind, val = key
        if kind == "digit":
            if self.sel:
                self.set_cell(self.sel[0], self.sel[1], val)
        elif kind == "size":
            self.new_puzzle(n=val)
        elif kind == "diff":
            self.new_puzzle(diff=val)
        elif kind == "act":
            if val == "new":
                self.new_puzzle()
            elif val == "hint":
                self.do_hint()
            elif val == "undo":
                self.do_undo()
            elif val == "ai":
                self.start_ai()
            elif val == "reset":
                self.reset_grid()
                self.msg = ("Board cleared.", R.MUTED)
            elif val == "help":
                self.show_help = True

    def handle(self, ev):
        if self.show_help:
            if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN):
                self.show_help = False
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for b in self.all_buttons:
                if b.enabled and b.rect.collidepoint(ev.pos):
                    self.act(b.key)
                    return
            if ev.pos[0] < PANEL_X and self.mode == "play":
                self.sel = self.view.pick(ev.pos, self.grid)
            elif ev.pos[0] < PANEL_X and self.mode == "won":
                self.new_puzzle()
        elif ev.type == pygame.KEYDOWN:
            k = ev.key
            if pygame.K_1 <= k <= pygame.K_9 or pygame.K_KP1 <= k <= pygame.K_KP9:
                v = (k - pygame.K_1 + 1) if k <= pygame.K_9 else (k - pygame.K_KP1 + 1)
                if v <= self.n and self.sel:
                    self.set_cell(self.sel[0], self.sel[1], v)
            elif k in (pygame.K_0, pygame.K_KP0, pygame.K_BACKSPACE, pygame.K_DELETE, pygame.K_SPACE):
                if self.sel:
                    self.set_cell(self.sel[0], self.sel[1], 0)
            elif k in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):
                r, c = self.sel or (0, 0)
                dr, dc = {pygame.K_UP: (-1, 0), pygame.K_DOWN: (1, 0), pygame.K_LEFT: (0, -1), pygame.K_RIGHT: (0, 1)}[k]
                self.sel = (max(0, min(self.n - 1, r + dr)), max(0, min(self.n - 1, c + dc)))
            elif k == pygame.K_h:
                self.do_hint()
            elif k == pygame.K_u or (k == pygame.K_z and ev.mod & pygame.KMOD_CTRL):
                self.do_undo()
            elif k == pygame.K_n:
                self.new_puzzle()
            elif k == pygame.K_s:
                self.start_ai()
            elif k in (pygame.K_F1, pygame.K_SLASH, pygame.K_QUESTION):
                self.show_help = True
            elif k == pygame.K_ESCAPE:
                self.sel = None

    # ------------------------------------------------------------------ update
    def update(self, dt):
        if self.mode == "play":
            self.elapsed = time.time() - self.t0
            self.hover = self.view.pick(pygame.mouse.get_pos(), self.grid) if pygame.mouse.get_pos()[0] < PANEL_X else None
        else:
            self.hover = None
        if self.mode == "ai":
            rate = max(10.0, len(self.trace) / 4.0)
            self.trace_acc += dt * rate
            while self.trace_acc >= 1 and self.trace_i < len(self.trace):
                self.trace_acc -= 1
                ev = self.trace[self.trace_i]
                self.trace_i += 1
                r, c = ev[1]
                if ev[0] == "assign":
                    self.grid[r][c] = ev[2]
                    self.ai_cells.add((r, c))
                    self.ai_focus = (r, c)
                else:
                    self.grid[r][c] = 0
                    self.ai_cells.discard((r, c))
                    self.ai_focus = (r, c)
            self.an = sk.analyze(self.puzzle, self.grid)
            if self.trace_i >= len(self.trace):
                self.finish_ai()
        for b in self.btn_actions:
            if b.key == ("act", "ai"):
                b.label = "Stop" if self.mode == "ai" else "AI Solve"
        for b in self.btn_sizes:
            b.active = b.key[1] == self.n
        for b in self.btn_diffs:
            b.active = b.key[1] == self.diff
        busy = self.mode == "ai"
        for b in self.btn_digits + [x for x in self.btn_actions if x.key[1] in ("hint", "undo")]:
            b.enabled = (self.mode == "play") if not busy else False

    # ------------------------------------------------------------------ draw
    def draw(self):
        scr = self.screen
        scr.blit(self.bg, (0, 0))
        if self.busy or not hasattr(self, "view"):
            # the board is being rebuilt (size may have changed): show only a loading card
            t = self.f_big.render("Building puzzle...", True, R.TEXT)
            scr.blit(t, t.get_rect(center=(W // 2, H // 2)))
            s = self.f_body.render("the CSP solver is generating a puzzle with a unique solution", True, R.MUTED)
            scr.blit(s, s.get_rect(center=(W // 2, H // 2 + 46)))
            return
        self.draw_board()
        self.draw_panel()
        if self.show_help:
            self.draw_help()

    def draw_board(self):
        scr, v, n = self.screen, self.view, self.n
        an = self.an
        v.draw_slab(scr)
        for r in range(n):
            for c in range(n):
                v.draw_floor(scr, r, c, "hover" if self.hover == (r, c) and self.grid[r][c] == 0 else None)
        now = time.time()
        order = sorted(((r, c) for r in range(n) for c in range(n)), key=lambda rc: rc[0] + rc[1])
        for r, c in order:
            val = self.grid[r][c]
            if not val:
                continue
            style = "normal"
            if (r, c) in self.puzzle.givens:
                style = "given"
            elif (r, c) in an["conflicts"]:
                style = "conflict"
            elif self.mode in ("ai", "ai_done"):
                style = "ai"
            lift = 0.0
            if self.mode == "won":
                lift = 8 * max(0.0, math.sin((now - self.win_t0) * 5 - (r + c) * 0.8))
            v.draw_building(scr, r, c, val, style, lift)
        for side in ("T", "L", "B", "R"):
            for i in range(n):
                v.draw_clue(scr, side, i, self.puzzle.clues[side][i], an["clue_status"].get((side, i)))
        if self.sel and self.mode == "play":
            r, c = self.sel
            pulse = 0.5 + 0.5 * math.sin(now * 6)
            v.draw_outline(scr, r, c, self.grid[r][c], R.mix(R.ACCENT, (255, 255, 255), pulse * 0.5), 3)
        if self.ai_focus and self.mode == "ai":
            r, c = self.ai_focus
            v.draw_outline(scr, r, c, self.grid[r][c], (120, 255, 200), 3)
        if self.mode == "won":
            t = self.f_big.render("CITY COMPLETE!", True, R.ACCENT)
            scr.blit(t, t.get_rect(center=(PANEL_X // 2, 52)))
            s = self.f_h.render(f"Score {self.score}   -   click the board for a new puzzle", True, R.TEXT)
            scr.blit(s, s.get_rect(center=(PANEL_X // 2, 92)))

    def draw_panel(self):
        scr = self.screen
        pr = pygame.Rect(PANEL_X, 0, W - PANEL_X, H)
        pygame.draw.rect(scr, R.PANEL, pr)
        pygame.draw.line(scr, R.PANEL_EDGE, (PANEL_X, 0), (PANEL_X, H), 2)
        x0 = PANEL_X + 22
        scr.blit(self.f_title.render("SKYSCRAPERS", True, R.ACCENT), (x0, 16))
        scr.blit(self.f_small.render("a constraint-satisfaction puzzle", True, R.MUTED), (x0, 56))
        stats = f"Time {self.fmt_time(self.elapsed)}    Moves {self.moves}    Hints {self.hints}"
        scr.blit(self.f_body.render(stats, True, R.TEXT), (x0, 84))

        # --- constraint box
        an, n = self.an, self.n
        box = pygame.Rect(PANEL_X + 14, 116, W - PANEL_X - 28, 160)
        pygame.draw.rect(scr, (30, 34, 66), box, border_radius=10)
        pygame.draw.rect(scr, R.PANEL_EDGE, box, 2, border_radius=10)
        scr.blit(self.f_h.render("CONSTRAINTS", True, R.TEXT), (x0, 124))
        rows = [
            ("Rows: no repeated height", an["rows_ok"], n, an["rows_bad"]),
            ("Columns: no repeated height", an["cols_ok"], n, an["cols_bad"]),
            ("Clues: towers visible", an["clues_ok"], an["clues_total"], an["clues_bad"]),
        ]
        y = 154
        for label, ok, total, bad in rows:
            col = R.BAD if bad else (R.GOOD if ok == total else R.MUTED)
            pygame.draw.circle(scr, col, (x0 + 8, y + 10), 7)
            scr.blit(self.f_body.render(label, True, R.TEXT), (x0 + 24, y))
            txt = f"{ok}/{total}"
            t = self.f_body.render(txt, True, col)
            scr.blit(t, (box.right - 16 - t.get_width(), y))
            if bad:
                m = self.f_small.render(f"{bad} violated", True, R.BAD)
                scr.blit(m, (x0 + 24, y + 19))
            y += 39
        # --- formulation
        f = self.info
        lines = [f"Variables: {f['variables']} cells    Domain: 1..{f['domain']}",
                 f"{f['neq']} '!=' rules + {f['clue']} visibility rules"]
        for i, ln in enumerate(lines):
            scr.blit(self.f_small.render(ln, True, R.MUTED), (x0, 284 + i * 20))
        scr.blit(self.f_small.render("Place a tower (select a cell first):", True, R.MUTED), (x0, 330))

        mouse = pygame.mouse.get_pos()
        for b in self.all_buttons:
            b.draw(scr, self.f_body, mouse)
        scr.blit(self.f_small.render("Board size", True, R.MUTED), (x0, 506))
        scr.blit(self.f_small.render("Difficulty", True, R.MUTED), (x0, 576))

        # --- message
        text, col = self.msg
        y = 648
        for ln in wrap(self.f_body, text, W - PANEL_X - 44)[:4]:
            scr.blit(self.f_body.render(ln, True, col), (x0, y))
            y += 22

    def draw_help(self):
        scr = self.screen
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((6, 6, 20, 215))
        scr.blit(ov, (0, 0))
        box = pygame.Rect(150, 70, W - 300, H - 140)
        pygame.draw.rect(scr, (28, 32, 64), box, border_radius=16)
        pygame.draw.rect(scr, R.ACCENT, box, 3, border_radius=16)
        scr.blit(self.f_title.render("HOW TO PLAY", True, R.ACCENT), (box.x + 34, box.y + 24))
        paras = [
            ("Goal", "Fill the grid with towers of height 1 to N (N = board size).", R.TEXT),
            ("Constraint 1 - rows", "A height may appear only once in every row.", R.GOOD),
            ("Constraint 2 - columns", "A height may appear only once in every column.", R.GOOD),
            ("Constraint 3 - clues", "A number on the edge says how many towers you can SEE looking along that line. "
                                      "Taller towers hide shorter ones. Clue 1 means the tallest tower is right next to it.", R.GOOD),
            ("Feedback", "Constraint chips turn green when satisfied and red when broken. Duplicate towers glow red.", R.TEXT),
            ("Controls", "Click a slot, then press 1-9 (or use the pad). Arrow keys move, Backspace clears, "
                         "H = hint, U = undo, S = watch the AI solver, N = new puzzle.", R.TEXT),
            ("The CSP", "Every cell is a variable with domain {1..N}; the rules above are constraints. Hint uses "
                        "constraint propagation (AC-3); AI Solve replays the backtracking search.", R.MUTED),
        ]
        y = box.y + 84
        for head, body, col in paras:
            scr.blit(self.f_h.render(head, True, R.ACCENT), (box.x + 34, y))
            y += 26
            for ln in wrap(self.f_body, body, box.w - 70):
                scr.blit(self.f_body.render(ln, True, col), (box.x + 34, y))
                y += 22
            y += 10
        t = self.f_h.render("Click or press any key to start", True, R.TEXT)
        scr.blit(t, t.get_rect(center=(box.centerx, box.bottom - 28)))


async def main():
    pygame.init()
    pygame.display.set_caption("Skyscrapers CSP")
    screen = pygame.display.set_mode((W, H))
    game = Game(screen)
    clock = pygame.time.Clock()
    while True:
        dt = clock.tick(FPS) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            game.handle(event)
        game.update(dt)
        game.draw()
        pygame.display.flip()
        await asyncio.sleep(0)


if __name__ == "__main__":
    asyncio.run(main())
