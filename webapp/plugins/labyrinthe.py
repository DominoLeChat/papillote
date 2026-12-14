# -*- coding: utf-8 -*-
"""Labyrinthe généré (parfait : une seule solution), entrée en haut à gauche,
sortie en bas à droite. Solution imprimée en petit, tête en bas."""
import random
from collections import deque
from PIL import Image, ImageDraw
import tickets
from tickets import txt, INIT, CP858, ALIGN_C, BOLD_ON, BOLD_OFF, DOUBLE, \
                    NORMAL, FEED_CUT

PLUGIN = {"id": "labyrinthe", "categorie": "jeu", "name": "Labyrinthe", "icon": "🌀",
          "desc": "Jeu pour petits et grands, solution incluse",
          "params": [{"id": "niveau", "label": "Niveau", "type": "select",
                      "options": ["facile", "moyen", "difficile"],
                      "default": "moyen"}]}
TAILLES = {"facile": (11, 14), "moyen": (17, 22), "difficile": (25, 33)}

def _generer(cols, rows):
    """Recursive backtracker -> murs horizontaux/verticaux."""
    wh = [[True] * cols for _ in range(rows + 1)]
    wv = [[True] * (cols + 1) for _ in range(rows)]
    vus = [[False] * cols for _ in range(rows)]
    pile, vus[0][0] = [(0, 0)], True
    while pile:
        r, c = pile[-1]
        voisins = [(dr, dc) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if 0 <= r + dr < rows and 0 <= c + dc < cols
                   and not vus[r + dr][c + dc]]
        if not voisins:
            pile.pop(); continue
        dr, dc = random.choice(voisins)
        if dr == 1:    wh[r + 1][c] = False
        elif dr == -1: wh[r][c] = False
        elif dc == 1:  wv[r][c + 1] = False
        else:          wv[r][c] = False
        vus[r + dr][c + dc] = True
        pile.append((r + dr, c + dc))
    wh[0][0] = False                    # entrée
    wh[rows][cols - 1] = False          # sortie
    return wh, wv

def _resoudre(wh, wv, cols, rows):
    prev, file_ = {(0, 0): None}, deque([(0, 0)])
    while file_:
        r, c = file_.popleft()
        if (r, c) == (rows - 1, cols - 1): break
        for (nr, nc), libre in [((r-1, c), not wh[r][c]), ((r+1, c), not wh[r+1][c]),
                                ((r, c-1), not wv[r][c]), ((r, c+1), not wv[r][c+1])]:
            if libre and 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in prev:
                prev[(nr, nc)] = (r, c); file_.append((nr, nc))
    chemin, cell = [], (rows - 1, cols - 1)
    while cell: chemin.append(cell); cell = prev[cell]
    return chemin

def _dessiner(wh, wv, cols, rows, cell, chemin=None):
    img = Image.new("L", (cols * cell + 6, rows * cell + 6), 255)
    d = ImageDraw.Draw(img)
    e = max(3, cell // 8)
    for r in range(rows + 1):
        for c in range(cols):
            if wh[r][c]:
                d.line((c*cell+3, r*cell+3, (c+1)*cell+3, r*cell+3), fill=0, width=e)
    for r in range(rows):
        for c in range(cols + 1):
            if wv[r][c]:
                d.line((c*cell+3, r*cell+3, c*cell+3, (r+1)*cell+3), fill=0, width=e)
    if chemin:
        pts = [(c*cell+3+cell//2, r*cell+3+cell//2) for r, c in reversed(chemin)]
        d.line(pts, fill=0, width=max(2, cell // 4))
    return img

def build(params: dict) -> bytes:
    niveau = params.get("niveau", "moyen")
    cols, rows = TAILLES.get(niveau, TAILLES["moyen"])
    wh, wv = _generer(cols, rows)
    cell = (tickets.WIDTH - 8) // cols
    doc = bytearray(INIT + tickets.CP858 + ALIGN_C)
    doc += BOLD_ON + DOUBLE + txt("LABYRINTHE") + b"\n" + NORMAL + BOLD_OFF
    doc += txt(f"Niveau : {niveau} - de la fleche du haut a celle du bas") + b"\n\n"
    doc += tickets._raster(tickets._centrer_512(
        _dessiner(wh, wv, cols, rows, cell))) + b"\n"
    doc += txt("Solution (tete en bas) :") + b"\n"
    mini = _dessiner(wh, wv, cols, rows, max(6, 220 // cols),
                     _resoudre(wh, wv, cols, rows))
    doc += tickets._raster(tickets._centrer_512(
        mini.transpose(Image.Transpose.ROTATE_180))) + tickets.FEED_CUT
    return bytes(doc)
