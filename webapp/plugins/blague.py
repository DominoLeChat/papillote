# -*- coding: utf-8 -*-
"""Blague ou devinette du jour : la question à l'endroit, la réponse imprimée
tête en bas (on retourne le ticket pour la lire). Liste hors ligne, sans
répétition tant que toutes n'ont pas été tirées."""
import json, os, random, textwrap
from pathlib import Path
import tickets
from tickets import txt, INIT, ALIGN_C, BOLD_ON, BOLD_OFF, DOUBLE, NORMAL
from plugins._blagues import CATEGORIES

PLUGIN = {"id": "blague", "name": "Blague du jour", "icon": "😂", "categorie": "quotidien",
          "desc": "Une devinette, la réponse imprimée tête en bas",
          "params": [{"id": "genre", "label": "Genre", "type": "select",
                      "options": ["toutes", *CATEGORIES], "default": "toutes"}]}

VUES = Path(os.environ.get("DATA_DIR", "/data")) / "blagues-vues.json"
TETE_EN_BAS_ON, TETE_EN_BAS_OFF = b"\x1b{\x01", b"\x1b{\x00"


def tirer(genre: str = "toutes") -> tuple[str, str]:
    toutes = [(g, i) for g, l in CATEGORIES.items() if genre in ("toutes", g) for i in range(len(l))]
    if not toutes:
        toutes = [(g, i) for g, l in CATEGORIES.items() for i in range(len(l))]
    try:
        vues = {tuple(x) for x in json.loads(VUES.read_text())}
    except (OSError, ValueError):
        vues = set()
    restantes = [x for x in toutes if x not in vues] or toutes
    if len(restantes) == len(toutes):
        vues -= set(toutes)
    g, i = random.choice(restantes)
    vues.add((g, i))
    try:
        VUES.write_text(json.dumps(sorted(vues)))
    except OSError:
        pass
    return CATEGORIES[g][i]


def build(params: dict) -> bytes:
    q, r = tirer(params.get("genre") or "toutes")
    l = tickets.COLS - 2
    doc = bytearray(INIT + tickets.CP858 + ALIGN_C)
    doc += DOUBLE + txt("Blague du jour") + NORMAL + b"\n\n"
    for ligne in textwrap.wrap(q, l):
        doc += BOLD_ON + txt(ligne) + BOLD_OFF + b"\n"
    doc += b"\n" + txt("(réponse : retournez le ticket)") + b"\n\n\n"
    # Tête en bas : les lignes sortent dans l'ordre inverse pour se lire à l'envers
    doc += TETE_EN_BAS_ON
    for ligne in reversed(textwrap.wrap(r, l)):
        doc += txt(ligne) + b"\n"
    doc += TETE_EN_BAS_OFF + b"\n" + tickets.FEED_CUT
    return bytes(doc)
