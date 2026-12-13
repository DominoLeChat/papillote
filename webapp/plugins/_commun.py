# -*- coding: utf-8 -*-
"""Utilitaires partagés par les plugins (préfixe _ : ignoré par le chargeur)."""
import json, urllib.request
from PIL import Image, ImageDraw, ImageFont

UA = {"User-Agent": "Mozilla/5.0 (compatible; print-server-domino/1.0)"}

def http_json(url, timeout=12):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                timeout=timeout) as r:
        return json.load(r)

def http_bytes(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                timeout=timeout) as r:
        return r.read()

def http_text(url, timeout=15):
    return http_bytes(url, timeout).decode("utf-8", errors="replace")

def police(taille=22):
    return ImageFont.load_default(size=taille)

def tableau(entetes, lignes, largeur=None, h_ligne=42, l_col0=None):
    """Dessine un tableau PIL : entetes = colonnes, lignes = liste de listes
    (cellules texte, '' = case vide à remplir au stylo)."""
    import tickets
    largeur = largeur or tickets.WIDTH
    nc = len(entetes)
    l_col0 = l_col0 or (largeur // nc)
    l_autres = (largeur - l_col0) // max(1, nc - 1)
    h = h_ligne * (len(lignes) + 1) + 4
    img = Image.new("L", (largeur, h), 255)
    d = ImageDraw.Draw(img)
    f = police(20)
    xs = [0, l_col0] + [l_col0 + i * l_autres for i in range(1, nc)]
    xs.append(largeur - 1)
    for r, cellules in enumerate([entetes] + lignes):
        y = r * h_ligne
        for c, val in enumerate(cellules[:nc]):
            cx = (xs[c] + xs[c + 1]) // 2
            if val:
                d.text((cx, y + h_ligne // 2), str(val), fill=0, font=f, anchor="mm")
        d.line((0, y, largeur, y), fill=0, width=3 if r <= 1 else 1)
    d.line((0, h - 2, largeur, h - 2), fill=0, width=3)
    for x in xs:
        d.line((x, 0, x, h - 2), fill=0, width=2)
    return img
