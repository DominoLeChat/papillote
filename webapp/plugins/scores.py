# -*- coding: utf-8 -*-
"""Feuilles de score à remplir au stylo : générique, Yams, Tarot, Belote."""
import tickets
from tickets import txt, INIT, CP858, ALIGN_C, BOLD_ON, BOLD_OFF, DOUBLE, \
                    NORMAL, FEED_CUT
from plugins._commun import tableau

PLUGIN = {"id": "scores", "categorie": "jeu", "name": "Feuille de score", "icon": "🎲",
          "desc": "Grilles à remplir pour vos jeux de société",
          "params": [
    {"id": "style", "label": "Jeu", "type": "select",
     "options": ["générique", "yams", "tarot", "belote"], "default": "générique"},
    {"id": "joueurs", "label": "Joueurs", "type": "number", "default": 4},
    {"id": "manches", "label": "Manches", "type": "number", "default": 10}]}

YAMS = ["As", "Deux", "Trois", "Quatre", "Cinq", "Six", "TOTAL I", "Bonus +35",
        "Brelan", "Carré", "Full", "Pte suite", "Gde suite", "Yams", "Chance", "TOTAL"]

def build(params: dict) -> bytes:
    style = params.get("style", "générique")
    nj = max(2, min(6, int(params.get("joueurs") or 4)))
    nm = max(3, min(25, int(params.get("manches") or 10)))
    entetes = [""] + [f"J{i+1}" for i in range(nj)]

    if style == "yams":
        lignes = [[cat] + [""] * nj for cat in YAMS]
    elif style == "belote":
        entetes = ["", "NOUS", "EUX"]
        lignes = [[str(i + 1)] + ["", ""] for i in range(nm)] + [["TOTAL", "", ""]]
    else:                                   # générique et tarot
        lignes = [[str(i + 1)] + [""] * nj for i in range(nm)] + [["TOTAL"] + [""] * nj]

    img = tableau(entetes, lignes, l_col0=150 if style == "yams" else 90)
    doc = bytearray(INIT + tickets.CP858 + ALIGN_C)
    doc += BOLD_ON + DOUBLE + txt(style.upper()) + b"\n" + NORMAL + BOLD_OFF
    doc += txt("Joueurs : " + " / ".join(["............"] * min(nj, 3))) + b"\n\n"
    doc += tickets._raster(tickets._centrer_512(img)) + b"\n" + tickets.FEED_CUT
    return bytes(doc)
