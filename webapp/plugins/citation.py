# -*- coding: utf-8 -*-
"""Citations 100% en ligne, 3 styles : Kaamelott (FR, humour),
Inspiration (ZenQuotes, EN), Sagesse (Quotable, EN)."""
import textwrap
import tickets
from tickets import txt, INIT, CP858, ALIGN_C, BOLD_ON, BOLD_OFF, \
                    DOUBLE, NORMAL, FEED_CUT, COLS
from plugins._commun import http_json

PLUGIN = {"id": "citation", "categorie": "quotidien", "name": "Citation", "icon": "💬",
          "desc": "Kaamelott (FR), inspiration ou sagesse (EN) — en ligne",
          "params": [{"id": "style", "label": "Style", "type": "select",
                      "options": ["kaamelott", "inspiration", "sagesse"],
                      "default": "kaamelott"}]}

def _kaamelott():
    c = http_json("https://kaamelott.chaudie.re/api/random")["citation"]
    return c["citation"], c["infos"]["personnage"]

def _zenquotes():
    q = http_json("https://zenquotes.io/api/random")[0]
    return q["q"], q["a"]

def _quotable():
    q = http_json("https://api.quotable.io/random")
    return q["content"], q["author"]

SOURCES = {"kaamelott": [_kaamelott, _zenquotes],
           "inspiration": [_zenquotes, _quotable, _kaamelott],
           "sagesse": [_quotable, _zenquotes, _kaamelott]}

def build(params: dict) -> bytes:
    derniere_erreur = None
    for source in SOURCES.get(params.get("style", "kaamelott"), [_kaamelott]):
        try:
            texte, auteur = source()
            break
        except Exception as exc:           # source HS -> suivante
            derniere_erreur = exc
    else:
        raise RuntimeError(f"Toutes les sources sont injoignables ({derniere_erreur})")

    doc = bytearray(INIT + tickets.CP858 + ALIGN_C)
    doc += DOUBLE + txt('"') + b"\n" + NORMAL + b"\n"
    for ligne in textwrap.wrap(texte, tickets.COLS - 4):
        doc += BOLD_ON + txt(ligne) + BOLD_OFF + b"\n"
    doc += b"\n" + txt(f"- {auteur}") + b"\n\n" + tickets.FEED_CUT
    return bytes(doc)
