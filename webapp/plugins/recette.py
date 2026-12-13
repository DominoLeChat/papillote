# -*- coding: utf-8 -*-
"""Recette depuis une URL (Marmiton et tout site utilisant schema.org/Recipe
en JSON-LD : 750g, CuisineAZ…). Coller l'URL de la recette dans le champ."""
import re, json, html, textwrap
from tickets import txt, INIT, CP858, ALIGN_C, ALIGN_L, BOLD_ON, BOLD_OFF, \
                    DOUBLE, NORMAL, FEED_CUT, COLS
from plugins._commun import http_text

PLUGIN = {"id": "recette", "name": "Recette", "icon": "👨‍🍳",
          "desc": "Imprime une recette depuis son URL (Marmiton, 750g…)",
          "params": [{"id": "url", "label": "URL", "type": "text",
                      "default": "", "placeholder": "https://www.marmiton.org/..."}]}

def _objets(d):
    if isinstance(d, list):
        for x in d: yield from _objets(x)
    elif isinstance(d, dict):
        yield d
        for v in d.values(): yield from _objets(v)

def _recipe(page: str) -> dict:
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>',
                         page, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            continue
        for o in _objets(data):
            t = o.get("@type", "")
            if t == "Recipe" or (isinstance(t, list) and "Recipe" in t):
                return o
    raise ValueError("Pas de recette structurée sur cette page "
                     "(le site doit exposer schema.org/Recipe)")

def _etapes(instr):
    out = []
    for i in (instr if isinstance(instr, list) else [instr]):
        if isinstance(i, str):
            out.append(i)
        elif isinstance(i, dict):
            if i.get("@type") == "HowToSection":
                out += _etapes(i.get("itemListElement", []))
            else:
                out.append(i.get("text", ""))
    return [re.sub(r"<[^>]+>", "", html.unescape(e)).strip() for e in out if e]

def _duree(iso):
    if not iso: return ""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?", str(iso))
    if not m: return ""
    h, mn = int(m.group(1) or 0), int(m.group(2) or 0)
    return (f"{h}h{mn:02d}" if h else f"{mn} min")

def build(params: dict) -> bytes:
    url = (params.get("url") or "").strip()
    if not url.startswith("http"):
        raise ValueError("Collez l'URL complète de la recette")
    r = _recipe(http_text(url))

    doc = bytearray(INIT + CP858 + ALIGN_C + BOLD_ON + DOUBLE)
    for l in textwrap.wrap(html.unescape(r.get("name", "Recette")), COLS // 2):
        doc += txt(l) + b"\n"
    doc += NORMAL + BOLD_OFF
    infos = []
    if r.get("recipeYield"):
        y = r["recipeYield"]
        infos.append(str(y[0] if isinstance(y, list) else y))
    if _duree(r.get("totalTime")): infos.append("Total " + _duree(r.get("totalTime")))
    if _duree(r.get("prepTime")):  infos.append("Prep " + _duree(r.get("prepTime")))
    doc += txt(" - ".join(infos)) + b"\n" + ALIGN_L + txt("-" * COLS) + b"\n"

    doc += BOLD_ON + txt("INGREDIENTS") + BOLD_OFF + b"\n"
    for ing in r.get("recipeIngredient", []):
        for l in textwrap.wrap("[] " + html.unescape(ing), COLS):
            doc += txt(l) + b"\n"
    doc += txt("-" * COLS) + b"\n" + BOLD_ON + txt("PREPARATION") + BOLD_OFF + b"\n"
    for n, etape in enumerate(_etapes(r.get("recipeInstructions", [])), 1):
        for j, l in enumerate(textwrap.wrap(f"{n}. {etape}", COLS)):
            doc += txt(l) + b"\n"
        doc += b"\n"
    doc += FEED_CUT
    return bytes(doc)
