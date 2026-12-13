# -*- coding: utf-8 -*-
"""Import d'une recette depuis n'importe quelle page web.

1. recipe-scrapers (plus de 700 sites, dont Marmiton, 750g, CuisineAZ,
   Journal des Femmes, Cookpad, Jow, HelloFresh…), en mode « sauvage »
   pour les sites non listés qui publient du schema.org/Recipe ;
2. repli maison sur le JSON-LD schema.org/Recipe si la lib échoue."""
from __future__ import annotations
import html as htmlmod, io, json, logging, re, urllib.request
from urllib.parse import urlparse
from PIL import Image

from . import db

log = logging.getLogger("recettes.import")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 "
                    "(KHTML, like Gecko) Version/17.5 Safari/605.1.15",
      "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6"}


def telecharger(url: str, timeout: int = 15, cookie: str = "") -> bytes:
    h = dict(UA)
    if cookie:
        h["Cookie"] = cookie
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read()


def page(url: str, cookie: str = "") -> str:
    brut = telecharger(url, cookie=cookie)
    return brut.decode("utf-8", errors="replace")


def source_de(url: str) -> str:
    h = urlparse(url).hostname or ""
    h = re.sub(r"^(www|m|fr)\.", "", h)
    return h


# ------------------------------------------------------------ normalisation
def _propre(s) -> str:
    s = htmlmod.unescape(str(s or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def portions_de(texte) -> int:
    m = re.search(r"\d+", str(texte or ""))
    return int(m.group()) if m else 0


def minutes_iso(iso) -> int:
    """PT1H30M -> 90 ; accepte aussi un entier."""
    if isinstance(iso, (int, float)):
        return int(iso)
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?", str(iso or ""))
    if not m:
        return 0
    j, h, mn = (int(x or 0) for x in m.groups())
    return j * 1440 + h * 60 + mn


def _essai(f, defaut=None):
    try:
        v = f()
        return defaut if v is None else v
    except Exception:
        return defaut


# ------------------------------------------------------------ JSON-LD maison
def _objets(d):
    if isinstance(d, list):
        for x in d:
            yield from _objets(x)
    elif isinstance(d, dict):
        yield d
        for v in d.values():
            yield from _objets(v)


def _jsonld_recipe(page_html: str) -> dict | None:
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>',
                         page_html, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            continue
        for o in _objets(data):
            t = o.get("@type", "")
            if t == "Recipe" or (isinstance(t, list) and "Recipe" in t):
                return o
    return None


def _etapes_jsonld(instr) -> list[str]:
    out = []
    for i in (instr if isinstance(instr, list) else [instr]):
        if isinstance(i, str):
            out += [x for x in re.split(r"\n+", i)]
        elif isinstance(i, dict):
            if i.get("@type") == "HowToSection":
                out += _etapes_jsonld(i.get("itemListElement", []))
            else:
                out.append(i.get("text", ""))
    return [_propre(e) for e in out if _propre(e)]


def _image_jsonld(img) -> str:
    if isinstance(img, list):
        img = img[0] if img else ""
    if isinstance(img, dict):
        img = img.get("url", "")
    return str(img or "")


def depuis_jsonld(r: dict, url: str) -> dict:
    y = r.get("recipeYield")
    y = y[0] if isinstance(y, list) and y else y
    cat = r.get("recipeCategory") or ""
    cat = cat[0] if isinstance(cat, list) and cat else cat
    cui = r.get("recipeCuisine") or ""
    cui = cui[0] if isinstance(cui, list) and cui else cui
    note = r.get("aggregateRating") or {}
    return {
        "url": url, "source": source_de(url),
        "titre": _propre(r.get("name")) or "Recette",
        "description": _propre(r.get("description")),
        "image_url": _image_jsonld(r.get("image")),
        "rendement": _propre(y), "portions": portions_de(y),
        "prep_min": minutes_iso(r.get("prepTime")),
        "cuisson_min": minutes_iso(r.get("cookTime")),
        "total_min": minutes_iso(r.get("totalTime")),
        "ingredients": [_propre(i) for i in r.get("recipeIngredient", []) if _propre(i)],
        "etapes": _etapes_jsonld(r.get("recipeInstructions", [])),
        "categorie": _propre(cat), "cuisine": _propre(cui),
        "note_web": float(_essai(lambda: note.get("ratingValue"), 0) or 0),
    }


# ------------------------------------------------------------ recipe-scrapers
def depuis_scraper(page_html: str, url: str) -> dict:
    from recipe_scrapers import scrape_html
    s = scrape_html(page_html, org_url=url, supported_only=False)
    rendement = re.sub(r"\b(servings?|serves|portions?)\b", "personnes",
                       str(_essai(s.yields, "") or ""), flags=re.I)
    rendement = re.sub(r"\b(items?)\b", "pièces", rendement, flags=re.I)
    etapes = _essai(s.instructions_list, []) or \
        [e for e in re.split(r"\n+", _essai(s.instructions, "")) if e.strip()]
    total = _essai(s.total_time, 0) or 0
    prep = _essai(s.prep_time, 0) or 0
    cuisson = _essai(s.cook_time, 0) or 0
    if not total and (prep or cuisson):
        total = prep + cuisson
    return {
        "url": url, "source": source_de(url),
        "titre": _propre(_essai(s.title, "")) or "Recette",
        "description": _propre(_essai(s.description, "")),
        "image_url": _essai(s.image, "") or "",
        "rendement": _propre(rendement), "portions": portions_de(rendement),
        "prep_min": int(prep), "cuisson_min": int(cuisson), "total_min": int(total),
        "ingredients": [_propre(i) for i in _essai(s.ingredients, []) if _propre(i)],
        "etapes": [_propre(e) for e in etapes if _propre(e)],
        "categorie": _propre(_essai(s.category, "")).split(",")[0].strip(),
        "cuisine": _propre(_essai(s.cuisine, "")).split(",")[0].strip(),
        "note_web": float(_essai(s.ratings, 0) or 0),
    }


def analyser(page_html: str, url: str) -> dict:
    """Extrait une recette normalisée d'une page HTML."""
    rec = None
    try:
        rec = depuis_scraper(page_html, url)
    except Exception as exc:
        log.info("recipe-scrapers a échoué sur %s : %s", url, exc)
    if not rec or not rec["ingredients"]:
        brut = _jsonld_recipe(page_html)
        if brut:
            rec = depuis_jsonld(brut, url)
    if not rec or not (rec["ingredients"] or rec["etapes"]):
        raise ValueError("Aucune recette trouvée sur cette page "
                         "(le site ne publie pas de recette structurée)")
    return rec


# ------------------------------------------------------------ image locale
def enregistrer_image(rid: int, image_url: str) -> str:
    if not image_url:
        return ""
    try:
        brut = telecharger(image_url, timeout=20)
        img = Image.open(io.BytesIO(brut)).convert("RGB")
        img.thumbnail((900, 900))
        nom = f"{rid}.jpg"
        img.save(db.IMG_DIR / nom, "JPEG", quality=84, optimize=True)
        db.definir_image(rid, nom)
        return nom
    except Exception as exc:
        log.warning("Image non récupérée (%s) : %s", image_url, exc)
        return ""


def importer_url(url: str, marmiton: bool = False, cookie: str = "") -> dict:
    url = url.strip()
    if not re.match(r"https?://", url):
        raise ValueError("Collez une adresse complète (https://…)")
    deja = db.par_url(url)
    if deja and not marmiton:
        return deja
    rec = analyser(page(url, cookie=cookie), url)
    if marmiton:
        rec["marmiton"] = True
    r = db.ajouter(rec)
    if not r.get("image") and rec.get("image_url"):
        enregistrer_image(r["id"], rec["image_url"])
        r = db.obtenir(r["id"])
    return r


def apercu_url(url: str) -> dict:
    """Analyse sans enregistrer (pour imprimer un résultat web directement)."""
    return analyser(page(url), url)
