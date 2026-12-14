# -*- coding: utf-8 -*-
"""Ticket sudoku : grille générée (solution unique garantie), rendue en PIL.
La solution est imprimée en petit, tête en bas, à découper."""
import random
from PIL import Image, ImageDraw, ImageFont
import tickets
from tickets import txt, INIT, CP858, ALIGN_C, BOLD_ON, BOLD_OFF, \
                    DOUBLE, NORMAL, FEED_CUT

PLUGIN = {"id": "sudoku", "categorie": "jeu", "name": "Sudoku", "icon": "🧩",
          "desc": "Grille à solution unique",
          "params": [{"id": "niveau", "label": "Niveau", "type": "select",
                      "options": ["facile", "moyen", "difficile"],
                      "default": "moyen"}]}
TROUS = {"facile": 38, "moyen": 46, "difficile": 52}

def _complete():
    g = [[0]*9 for _ in range(9)]
    def ok(r, c, v):
        if v in g[r] or v in (g[i][c] for i in range(9)): return False
        br, bc = r - r % 3, c - c % 3
        return all(g[br+i][bc+j] != v for i in range(3) for j in range(3))
    def fill(i=0):
        if i == 81: return True
        r, c = divmod(i, 9)
        for v in random.sample(range(1, 10), 9):
            if ok(r, c, v):
                g[r][c] = v
                if fill(i + 1): return True
                g[r][c] = 0
        return False
    fill()
    return g

def _nb_solutions(g, limite=2):
    n = 0
    def ok(r, c, v):
        if v in g[r] or v in (g[i][c] for i in range(9)): return False
        br, bc = r - r % 3, c - c % 3
        return all(g[br+i][bc+j] != v for i in range(3) for j in range(3))
    def solve(i=0):
        nonlocal n
        if n >= limite: return
        if i == 81: n += 1; return
        r, c = divmod(i, 9)
        if g[r][c]: solve(i + 1); return
        for v in range(1, 10):
            if ok(r, c, v):
                g[r][c] = v; solve(i + 1); g[r][c] = 0
    solve()
    return n

def _creuser(sol, trous):
    g = [ligne[:] for ligne in sol]
    cases = random.sample(range(81), 81)
    enleves = 0
    for i in cases:
        if enleves >= trous: break
        r, c = divmod(i, 9)
        sauve, g[r][c] = g[r][c], 0
        if _nb_solutions([l[:] for l in g]) != 1:
            g[r][c] = sauve            # retrait annulé : unicité perdue
        else:
            enleves += 1
    return g

def _dessiner(g, cell=52):
    t = cell * 9 + 8
    img = Image.new("L", (t, t), 255)
    d = ImageDraw.Draw(img)
    police = ImageFont.load_default(size=int(cell * 0.62))
    for i in range(10):                           # traits fins + gras (blocs)
        w = 5 if i % 3 == 0 else 1
        d.line((i*cell+4, 4, i*cell+4, t-4), fill=0, width=w)
        d.line((4, i*cell+4, t-4, i*cell+4), fill=0, width=w)
    for r in range(9):
        for c in range(9):
            if g[r][c]:
                d.text((c*cell+4+cell/2, r*cell+4+cell/2), str(g[r][c]),
                       fill=0, font=police, anchor="mm")
    return img

def build(params: dict) -> bytes:
    niveau = params.get("niveau", "moyen")
    solution = _complete()
    grille = _creuser(solution, TROUS.get(niveau, 46))
    doc = bytearray(INIT + tickets.CP858 + ALIGN_C)
    doc += BOLD_ON + DOUBLE + txt("SUDOKU") + b"\n" + NORMAL + BOLD_OFF
    doc += txt(f"Niveau : {niveau}") + b"\n\n"
    doc += tickets._raster(tickets._centrer_512(_dessiner(grille))) + b"\n"
    doc += txt("Solution (tête en bas) :") + b"\n"
    mini = _dessiner(solution, cell=20).transpose(Image.Transpose.ROTATE_180)
    doc += tickets._raster(tickets._centrer_512(mini)) + tickets.FEED_CUT
    return bytes(doc)
