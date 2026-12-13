# -*- coding: utf-8 -*-
"""Recherche de recettes sur le web, en parallèle sur plusieurs sites.

Chaque source = une URL de recherche + une expression qui reconnaît les liens
de fiches recettes dans la page de résultats. Le titre vient du texte du lien
(ou, à défaut, du nom de la page dans l'URL) et la vignette de la balise <img>
voisine. Une source qui change de structure renvoie simplement 0 résultat ;
les autres continuent de fonctionner.

Les sources sont surchargeables sans recompiler via RECETTES_SOURCES (JSON)."""
from __future__ import annotations
import html as htmlmod, json, logging, os, re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus, urljoin, unquote, urlparse, parse_qs

from .importer import page

log = logging.getLogger("recettes.web")

SOURCES = [
    {"id": "marmiton", "nom": "Marmiton",
     "recherche": "https://www.marmiton.org/recettes/recherche.aspx?aqt={q}",
     "lien": r"https?://www\.marmiton\.org/recettes/recette_[\w\-]+_\d+\.aspx"},
    {"id": "750g", "nom": "750g",
     "recherche": "https://www.750g.com/recherche?q={q}",
     "lien": r"https?://www\.750g\.com/[\w\-]+-r\d+\.htm"},
    {"id": "cuisineaz", "nom": "CuisineAZ",
     "recherche": "https://www.cuisineaz.com/recettes/recherche_terme.aspx?recherche={q}",
     "lien": r"https?://www\.cuisineaz\.com/recettes/[\w\-]+-\d+\.aspx"},
    {"id": "jdf", "nom": "Journal des Femmes",
     "recherche": "https://cuisine.journaldesfemmes.fr/s/?f_libelle={q}",
     "lien": r"https?://cuisine\.journaldesfemmes\.fr/recette/\d+-[\w\-]+"},
    {"id": "cookpad", "nom": "Cookpad",
     "recherche": "https://cookpad.com/fr/recherche/{q}",
     "lien": r"https?://cookpad\.com/fr/recettes/\d+-[\w\-]+"},
]

try:
    if os.environ.get("RECETTES_SOURCES"):
        SOURCES = json.loads(os.environ["RECETTES_SOURCES"])
except json.JSONDecodeError:
    log.error("RECETTES_SOURCES n'est pas un JSON valide, sources par défaut utilisées")

PAR_SOURCE = int(os.environ.get("RECETTES_RESULTATS_PAR_SOURCE", "12"))

_A = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.S | re.I)
_HREF = re.compile(r'href\s*=\s*["\']([^"\']+)["\']', re.I)
_IMG = re.compile(r'<img\b[^>]*?(?:data-src|data-lazy-src|src)\s*=\s*["\']([^"\']+)["\']', re.I)
_ALT = re.compile(r'\balt\s*=\s*["\']([^"\']*)["\']', re.I)
_TITLE = re.compile(r'\btitle\s*=\s*["\']([^"\']*)["\']', re.I)


def _texte(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", htmlmod.unescape(s)).strip()


def _titre_depuis_url(url: str) -> str:
    seg = urlparse(url).path.rstrip("/").split("/")[-1]
    seg = re.sub(r"\.(aspx|htm|html)$", "", seg)
    seg = re.sub(r"^recette_", "", seg)
    seg = re.sub(r"(_\d+|-r\d+|-\d+)$", "", seg)
    seg = re.sub(r"^\d+-", "", seg)
    t = unquote(seg).replace("-", " ").replace("_", " ").strip()
    return t[:1].upper() + t[1:]


def extraire_resultats(page_html: str, base: str, motif: str, limite: int) -> list[dict]:
    rx = re.compile(motif, re.I)
    vus: dict[str, dict] = {}
    for attrs, contenu in _A.findall(page_html):
        m = _HREF.search(attrs)
        if not m:
            continue
        url = urljoin(base, htmlmod.unescape(m.group(1))).split("#")[0].split("?")[0]
        if not rx.fullmatch(url):
            continue
        r = vus.setdefault(url, {"url": url, "titre": "", "image": ""})
        # Titre : le texte du lien le plus long, sinon alt/title
        t = _texte(contenu)
        if not t:
            t = next((x.group(1) for x in (_TITLE.search(attrs), _ALT.search(contenu)) if x), "")
            t = htmlmod.unescape(t).strip()
        if len(t) > len(r["titre"]) and len(t) < 160:
            r["titre"] = t
        if not r["image"]:
            im = _IMG.search(contenu)
            if im and not im.group(1).startswith("data:"):
                r["image"] = urljoin(base, htmlmod.unescape(im.group(1)))
        if len(vus) >= limite and r["titre"]:
            break
    out = []
    for r in list(vus.values())[:limite]:
        if len(r["titre"]) < 6 or r["titre"].lower() in ("voir la recette", "lire la suite", "découvrir"):
            r["titre"] = _titre_depuis_url(r["url"])
        out.append(r)
    return out


def chercher_source(src: dict, q: str) -> list[dict]:
    url = src["recherche"].format(q=quote_plus(q))
    try:
        html = page(url)
    except Exception as exc:
        log.warning("Recherche %s indisponible : %s", src["nom"], exc)
        return []
    res = extraire_resultats(html, url, src["lien"], PAR_SOURCE)
    for r in res:
        r["source"] = src["nom"]
    return res


def chercher(q: str, sources: list[str] | None = None) -> dict:
    q = (q or "").strip()
    if len(q) < 2:
        return {"resultats": [], "sources": []}
    actives = [s for s in SOURCES if not sources or s["id"] in sources]
    with ThreadPoolExecutor(max_workers=len(actives) or 1) as ex:
        listes = list(ex.map(lambda s: chercher_source(s, q), actives))
    # Entrelace les sources pour ne pas avoir 12 Marmiton d'affilée
    resultats, i = [], 0
    while any(i < len(l) for l in listes):
        for l in listes:
            if i < len(l):
                resultats.append(l[i])
        i += 1
    bilan = [{"id": s["id"], "nom": s["nom"], "n": len(l)} for s, l in zip(actives, listes)]
    return {"resultats": resultats, "sources": bilan}
