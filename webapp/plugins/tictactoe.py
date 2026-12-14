# -*- coding: utf-8 -*-
"""Tic-tac-toe : imprime des grilles vierges à jouer au stylo (2 par rangée)."""
from PIL import Image, ImageDraw
import tickets
from tickets import txt, INIT, CP858, ALIGN_C, BOLD_ON, BOLD_OFF, DOUBLE, \
                    NORMAL, FEED_CUT

PLUGIN = {"id": "tictactoe", "categorie": "jeu", "name": "Morpion", "icon": "⭕",
          "desc": "Grilles vierges à jouer au stylo",
          "params": [{"id": "grilles", "label": "Nombre", "type": "number",
                      "default": 6}]}

def build(params: dict) -> bytes:
    n = max(1, min(12, int(params.get("grilles") or 6)))
    taille, marge = 220, 24
    rangees = (n + 1) // 2
    img = Image.new("L", (tickets.WIDTH, rangees * (taille + marge)), 255)
    d = ImageDraw.Draw(img)
    for i in range(n):
        x0 = 16 + (i % 2) * (taille + 40)
        y0 = (i // 2) * (taille + marge)
        for k in (1, 2):                        # 2 traits verticaux + 2 horizontaux
            d.line((x0 + k*taille//3, y0, x0 + k*taille//3, y0 + taille), fill=0, width=5)
            d.line((x0, y0 + k*taille//3, x0 + taille, y0 + k*taille//3), fill=0, width=5)
    doc = bytearray(INIT + tickets.CP858 + ALIGN_C)
    doc += BOLD_ON + DOUBLE + txt("MORPION") + b"\n" + NORMAL + BOLD_OFF
    doc += txt("X commence. Bonne chance !") + b"\n\n"
    doc += tickets._raster(img) + b"\n" + tickets.FEED_CUT
    return bytes(doc)
