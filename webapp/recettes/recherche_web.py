# -*- coding: utf-8 -*-
"""Recherche de recettes sur le web, en parallèle sur plusieurs sites.

Chaque source = une URL de recherche + une expression qui reconnaît les liens
de fiches recettes dans la page de résultats. Le titre vient du texte du lien
(ou, à défaut, du nom de la page dans l'URL) et la vignette de la balise <img>
voisine. Une source qui change de structure renvoie simplement 0 résultat ;
les autres continuent de fonctionner.

Les sources sont surchargeables sans recompiler via RECETTES_SOURCES (JSON)."""
from __future__ import annotations
import hashlib, html as htmlmod, io, json, logging, os, re, threading, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus, urljoin, unquote, urlparse, parse_qs

from . import db
from .importer import page, telecharger, _jsonld_recipe, _image_jsonld, minutes_iso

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
_IMG = re.compile(r'<img\b[^>]*>', re.I)
_SOURCE = re.compile(r'<source\b[^>]*>', re.I)
_ATTR_IMG = ("data-src", "data-lazy-src", "data-original", "data-srcset", "srcset", "src")
_ALT = re.compile(r'\balt\s*=\s*["\']([^"\']*)["\']', re.I)
_TITLE = re.compile(r'\btitle\s*=\s*["\']([^"\']*)["\']', re.I)


def _texte(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", htmlmod.unescape(s)).strip()


def _url_image(balise: str, base: str) -> str:
    """Meilleure URL d'image d'une balise <img>/<source> (lazy-load et srcset compris)."""
    for a in _ATTR_IMG:
        m = re.search(r'\b' + a + r'\s*=\s*["\']([^"\']+)["\']', balise, re.I)
        if not m:
            continue
        v = htmlmod.unescape(m.group(1)).strip()
        if "srcset" in a:
            # Plus grande variante : « url 320w, url 640w »
            parts = [x.strip().split() for x in v.split(",") if x.strip()]
            v = parts[-1][0] if parts else ""
        if v and not v.startswith("data:") and not v.endswith(".svg"):
            return urljoin(base, v)
    return ""


def _image_dans(fragment: str, base: str) -> str:
    for rx in (_SOURCE, _IMG):
        for b in rx.findall(fragment):
            u = _url_image(b, base)
            if u:
                return u
    return ""


def _sans_accents(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


_VIDES = {"les", "des", "aux", "avec", "pour", "une", "sans", "recette", "recettes",
          "facile", "rapide", "maison", "the", "and"}


def mots_cles(q: str) -> list[str]:
    mots = re.findall(r"[a-z0-9]+", _sans_accents(q))
    return [m for m in mots if len(m) >= 3 and m not in _VIDES]


def pertinent(r: dict, mots: list[str]) -> bool:
    """Au moins un mot de la recherche (au pluriel près) dans le titre ou l'URL."""
    if not mots:
        return True
    texte = _sans_accents(r.get("titre", "") + " " + unquote(r.get("url", "")))
    texte = re.sub(r"[^a-z0-9]+", " ", texte)
    return any(re.search(r"\b" + re.escape(m.rstrip("sx")[:max(3, len(m) - 1)]), texte)
               for m in mots)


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
    for lien in _A.finditer(page_html):
        attrs, contenu = lien.group(1), lien.group(2)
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
            r["image"] = _image_dans(contenu, base)
        if not r["image"]:
            # Carte où l'image est à côté du lien plutôt que dedans
            debut = max(0, lien.start() - 1500)
            avant = page_html[debut:lien.start()]
            coupe = max(avant.rfind("</a>"), avant.rfind("<article"), avant.rfind("<li"))
            r["image"] = _image_dans(avant[coupe + 1:] if coupe >= 0 else avant, base)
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
    mots = mots_cles(q)
    res = [r for r in extraire_resultats(html, url, src["lien"], PAR_SOURCE * 2)
           if pertinent(r, mots)][:PAR_SOURCE]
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


# ------------------------------------------------------------ vignettes
# Les sites bloquent souvent l'affichage direct de leurs photos (hotlink,
# lazy-load en JS). On récupère donc la photo côté serveur, depuis la fiche
# elle-même (og:image ou JSON-LD), avec le temps et la note, et on la garde
# en cache dans /data/cache/vignettes.
#
# Le cache a une taille maximale (Réglages, 1 Go par défaut). Quand elle est
# dépassée, on supprime d'abord les photos les moins précieuses : on garde en
# priorité les recettes en favoris, puis celles du carnet, puis les plus
# consultées, puis les plus récentes.
CACHE_DIR = os.path.join(os.environ.get("DATA_DIR", "/data"), "cache", "vignettes")
_INFOS: dict[str, dict] = {}
_VERROU = threading.Semaphore(6)
_BASE = threading.Lock()
_OG = re.compile(r'<meta[^>]+(?:property|name)\s*=\s*["\'](?:og:image|twitter:image)["\'][^>]*>', re.I)
_CONTENT = re.compile(r'\bcontent\s*=\s*["\']([^"\']+)["\']', re.I)


def cle(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:20]


def infos_page(page_html: str, url: str) -> dict:
    """Photo, durée totale et note d'une fiche recette."""
    out = {"image_url": "", "total_min": 0, "note": 0.0, "avis": 0}
    rec = _jsonld_recipe(page_html) or {}
    if rec:
        out["image_url"] = _image_jsonld(rec.get("image")) or ""
        out["total_min"] = (minutes_iso(rec.get("totalTime"))
                            or minutes_iso(rec.get("prepTime")) + minutes_iso(rec.get("cookTime")))
        n = rec.get("aggregateRating") or {}
        if isinstance(n, dict):
            try:
                out["note"] = round(float(str(n.get("ratingValue") or 0).replace(",", ".")), 1)
                out["avis"] = int(float(str(n.get("ratingCount") or n.get("reviewCount") or 0)))
            except ValueError:
                pass
    if not out["image_url"]:
        m = _OG.search(page_html)
        c = _CONTENT.search(m.group(0)) if m else None
        if c:
            out["image_url"] = htmlmod.unescape(c.group(1))
    if out["image_url"]:
        out["image_url"] = urljoin(url, out["image_url"])
    return out


def compter(url: str, poids: int = 1) -> None:
    """Une recette vue de plus (affichée dans les résultats, ouverte…)."""
    with _BASE:
        db.conn().execute(
            "INSERT INTO vignettes (cle, url, vues, dernier) VALUES (?,?,?,?) "
            "ON CONFLICT(cle) DO UPDATE SET vues = vues + excluded.vues, dernier = excluded.dernier",
            (cle(url), url, poids, time.time()))
        db.conn().commit()


def _vignette(image_url: str, url: str) -> str:
    from PIL import Image
    k = cle(url)
    chemin = os.path.join(CACHE_DIR, k + ".jpg")
    if not os.path.exists(chemin):
        brut = telecharger(image_url, timeout=15)
        img = Image.open(io.BytesIO(brut)).convert("RGB")
        img.thumbnail((480, 480))
        os.makedirs(CACHE_DIR, exist_ok=True)
        img.save(chemin + ".tmp", "JPEG", quality=80, optimize=True)
        os.replace(chemin + ".tmp", chemin)
        with _BASE:
            db.conn().execute("UPDATE vignettes SET taille = ? WHERE cle = ?",
                              (os.path.getsize(chemin), k))
            db.conn().commit()
        ranger()
    return k + ".jpg"


def infos(url: str, image_liste: str = "") -> dict:
    compter(url)
    k = cle(url)
    if k in _INFOS and (not _INFOS[k]["image"] or os.path.exists(os.path.join(CACHE_DIR, _INFOS[k]["image"]))):
        return _INFOS[k]
    res = {"image": "", "total_min": 0, "note": 0.0, "avis": 0}
    with _VERROU:
        try:
            i = infos_page(page(url), url)
            res.update({x: i[x] for x in ("total_min", "note", "avis")})
            images = (i["image_url"], image_liste)
        except Exception as exc:
            log.info("Fiche %s indisponible : %s", url, exc)
            images = (image_liste,)
        for img in images:
            if img:
                try:
                    res["image"] = _vignette(img, url)
                    break
                except Exception as exc:
                    log.info("Vignette %s : %s", img, exc)
    if len(_INFOS) > 2000:
        _INFOS.clear()
    _INFOS[k] = res
    return res


def limite_octets() -> int:
    import imprimantes
    try:
        mo = float(imprimantes.charger().get("cache_vignettes_mo") or 1024)
    except (TypeError, ValueError):
        mo = 1024
    return int(max(50, mo) * 1024 * 1024)


def ranger(limite: int | None = None) -> int:
    """Ramène le cache sous sa taille maximale (à 90 %, pour ne pas ranger
    à chaque photo). Renvoie le nombre de photos supprimées."""
    limite = limite_octets() if limite is None else limite
    with _BASE:
        c = db.conn()
        total = c.execute("SELECT COALESCE(SUM(taille), 0) FROM vignettes").fetchone()[0]
        if total <= limite:
            return 0
        lignes = c.execute("""
            SELECT v.cle, v.taille FROM vignettes v LEFT JOIN recettes r ON r.url = v.url
            WHERE v.taille > 0
            ORDER BY COALESCE(r.favori, 0) ASC, (r.id IS NOT NULL) ASC, v.vues ASC, v.dernier ASC
        """).fetchall()
        n, cible = 0, limite * 0.9
        for k, taille in lignes:
            if total <= cible:
                break
            try:
                os.remove(os.path.join(CACHE_DIR, k + ".jpg"))
            except FileNotFoundError:
                pass
            c.execute("UPDATE vignettes SET taille = 0 WHERE cle = ?", (k,))
            _INFOS.pop(k, None)
            total -= taille; n += 1
        # On oublie les recettes jamais revues et sans photo
        c.execute("DELETE FROM vignettes WHERE taille = 0 AND vues <= 1 AND dernier < ?",
                  (time.time() - 90 * 86400,))
        c.commit()
    log.info("Cache des vignettes : %d photo(s) supprimée(s)", n)
    return n


def etat() -> dict:
    with _BASE:
        t, n = db.conn().execute(
            "SELECT COALESCE(SUM(taille), 0), COUNT(*) FROM vignettes WHERE taille > 0").fetchone()
    return {"octets": t, "photos": n, "limite": limite_octets()}


def vider() -> None:
    with _BASE:
        for f in os.listdir(CACHE_DIR) if os.path.isdir(CACHE_DIR) else []:
            os.remove(os.path.join(CACHE_DIR, f))
        db.conn().execute("UPDATE vignettes SET taille = 0")
        db.conn().commit()
    _INFOS.clear()


def demarrage() -> None:
    """Recale la base sur les fichiers présents, puis range."""
    try:
        presents = {f[:-4]: os.path.getsize(os.path.join(CACHE_DIR, f))
                    for f in os.listdir(CACHE_DIR) if f.endswith(".jpg")}
    except FileNotFoundError:
        presents = {}
    with _BASE:
        c = db.conn()
        c.execute("UPDATE vignettes SET taille = 0")
        for k, t in presents.items():
            c.execute("INSERT INTO vignettes (cle, taille, dernier) VALUES (?,?,?) "
                      "ON CONFLICT(cle) DO UPDATE SET taille = excluded.taille", (k, t, time.time()))
        c.commit()
    ranger()
