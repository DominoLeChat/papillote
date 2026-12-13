# -*- coding: utf-8 -*-
"""Mise à l'échelle des quantités d'ingrédients ("200 g de farine" x1,5)."""
from __future__ import annotations
import re
from fractions import Fraction

_UNI = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3", "⅛": "1/8"}
_NOMBRE = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?)"
# Quantité en tête de ligne, éventuellement une fourchette "2 à 3" / "2-3"
_TETE = re.compile(rf"^\s*({_NOMBRE})(?:\s*(?:à|-|–)\s*({_NOMBRE}))?")


def _lire(s: str) -> Fraction:
    s = s.strip().replace(",", ".")
    if " " in s:
        e, f = s.split(None, 1)
        return Fraction(e) + Fraction(f)
    return Fraction(s)


def formater(x: Fraction) -> str:
    if x.denominator == 1:
        return str(x.numerator)
    v = float(x)
    # Arrondis « de cuisine » : 1,33 gousse -> 1,5 ; 333 g -> 335 g
    if v >= 100:
        v = round(v / 5) * 5
    elif v >= 10:
        v = round(v)
    elif v >= 1:
        v = round(v * 2) / 2
    else:
        v = max(0.25, round(v * 4) / 4)
    if v == int(v):
        return str(int(v))
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def echelle(ligne: str, facteur: float) -> str:
    if not facteur or abs(facteur - 1) < 1e-9:
        return ligne
    l = ligne
    for k, v in _UNI.items():
        l = l.replace(k, v)
    m = _TETE.match(l)
    if not m:
        return ligne
    f = Fraction(facteur).limit_denominator(100)
    a = formater(_lire(m.group(1)) * f)
    if m.group(2):
        a += " à " + formater(_lire(m.group(2)) * f)
    return l[:m.start(1)] + a + l[m.end():]
