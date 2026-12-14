# -*- coding: utf-8 -*-
"""Suggestions : « qu'est-ce que je cuisine ? »

- Frigo et placard : ce qu'il reste à la maison -> recettes du carnet
  faisables, avec ce qu'il manque.
- Goûts : un profil tiré des favoris, des notes et des recettes cuisinées
  (ingrédients, catégories, étiquettes) classe le carnet et oriente la
  recherche d'idées nouvelles sur le web.
- Saison : fruits et légumes du mois en France.
- Planning : remplir les repas libres de la semaine."""
from __future__ import annotations
import datetime as dt, math, random, re, time

from . import db, courses

# Les basiques du placard ne comptent pas pour savoir si une recette est faisable
BASIQUES = {"sel", "poivre", "eau", "huile", "vinaigre", "sucre", "farine", "levure", "fleur de sel",
            "herbes de provence", "thym", "laurier", "muscade", "paprika", "cumin", "curry", "cannelle",
            "piment", "origan", "noix de muscade", "romarin", "persil", "ciboulette", "moutarde", "bouillon", "glacons",
            "sucre glace", "sucre vanille", "extrait de vanille", "maizena"}
ALIAS = {"creme fraiche": "creme", "thym frais": "thym", "romarin frais": "romarin", "lime": "citron vert",
         "volaille": "poulet", "patate douce": "patate douce", "petits pois surgeles": "petit pois"}

SAISON = {  # fruits et légumes de saison en France métropolitaine
    1: "poireau chou chou-fleur carotte navet endive potiron courge celeri panais topinambour betterave mache "
       "epinard orange clementine mandarine kiwi pomme poire pamplemousse citron",
    2: "poireau chou chou-fleur carotte navet endive celeri panais topinambour betterave mache epinard "
       "orange clementine kiwi pomme poire pamplemousse citron",
    3: "poireau chou carotte endive epinard radis navet betterave mache pomme poire kiwi citron pamplemousse orange",
    4: "asperge radis epinard petit pois artichaut carotte poireau laitue rhubarbe pomme kiwi",
    5: "asperge artichaut petit pois radis fraise rhubarbe laitue epinard feve concombre cerise",
    6: "courgette tomate concombre haricot vert petit pois artichaut fraise cerise abricot melon framboise "
       "feve aubergine poivron laitue radis",
    7: "tomate courgette aubergine poivron concombre haricot vert melon pasteque peche nectarine abricot "
       "framboise myrtille cassis groseille cerise prune fenouil",
    8: "tomate courgette aubergine poivron concombre haricot vert melon pasteque peche nectarine prune "
       "mirabelle mure figue myrtille fenouil",
    9: "tomate courgette aubergine poivron haricot vert raisin figue prune mirabelle pomme poire champignon "
       "potiron mure fenouil brocoli",
    10: "potiron potimarron courge butternut champignon pomme poire raisin chou brocoli poireau carotte celeri "
        "epinard betterave panais",
    11: "potiron potimarron courge butternut chou chou-fleur brocoli poireau carotte celeri endive panais "
        "topinambour betterave mache pomme poire kiwi clementine mandarine",
    12: "potiron potimarron courge chou chou-fleur brocoli poireau carotte celeri endive panais topinambour "
        "betterave mache epinard pomme poire kiwi clementine mandarine orange pamplemousse",
}
# les entrées à deux mots sont écrites avec un tiret ou en clair ci-dessus
_SAISON = {m: set(re.findall(r"[a-z-]+(?: vert| pois| douce)?", v)) for m, v in SAISON.items()}
_CONNUS = {m for m, _ in courses._INDEX}


def canon(nom: str) -> str:
    p = courses.produit(nom)
    return ALIAS.get(p, p)


def de_saison(mois: int | None = None) -> list[str]:
    return sorted(_SAISON[mois or dt.date.today().month])


_CACHE: dict = {}


def _ingredients(r: dict) -> list[tuple[str, str]]:
    """[(produit, libellé)] des ingrédients qui comptent (sans les basiques), mémorisés
    par recette et date de modification : le carnet entier s'analyse une seule fois."""
    k = (r.get("id"), r.get("maj_le"), len(r.get("ingredients", [])))
    if k[0] and k in _CACHE:
        return _CACHE[k]
    out = _analyser_ingredients(r)
    if k[0]:
        if len(_CACHE) > 20000:
            _CACHE.clear()
        _CACHE[k] = out
    return out


def _analyser_ingredients(r: dict) -> list[tuple[str, str]]:
    out, vus = [], set()
    for ligne in r.get("ingredients", []):
        for morceau in re.split(r",\s*(?=(?:sel|poivre)\b)", ligne):
            a = courses.analyser(morceau)
            if not a["nom"]:
                continue
            p = canon(a["nom"])
            if p in BASIQUES or p in vus or courses.cle(a["nom"]) in courses._IGNORES:
                continue
            vus.add(p)
            out.append((p, a["nom"]))
    return out


def _correspond(stock: set[str], p: str) -> bool:
    if p in stock:
        return True
    if p in _CONNUS:                    # produit reconnu : il faut le même (pomme ≠ pomme de terre)
        return False
    mots = set(p.split())                # produit inconnu : « mélange de graines » ⊂ « graines »
    return any(len(s) > 3 and s not in _CONNUS and set(s.split()) <= mots for s in stock)


def _toutes() -> list[dict]:
    return [db._ligne(r) for r in db.conn().execute("SELECT * FROM recettes")]


# ════════════════════════════════════════════════════════════ frigo
def stock() -> list[dict]:
    return [dict(r) for r in db.conn().execute("SELECT * FROM frigo ORDER BY ajoute_le DESC, id DESC")]


def ajouter_stock(texte: str) -> list[dict]:
    with db._LOCK:
        c = db.conn()
        for morceau in re.split(r"[,;\n]+", texte or ""):
            a = courses.analyser(morceau)
            nom = a["nom"].strip()
            if not nom:
                continue
            p = canon(nom)
            if c.execute("SELECT 1 FROM frigo WHERE produit=?", (p,)).fetchone():
                continue
            c.execute("INSERT INTO frigo (texte, produit, ajoute_le) VALUES (?,?,?)",
                      (nom[0].upper() + nom[1:], p, int(time.time())))
        c.commit()
    return stock()


def retirer_stock(iid: int | None = None, tout: bool = False) -> list[dict]:
    with db._LOCK:
        c = db.conn()
        c.execute("DELETE FROM frigo" + ("" if tout else " WHERE id=?"), () if tout else (iid,))
        c.commit()
    return stock()


def ranger_courses() -> dict:
    """Articles cochés de la liste de courses -> frigo, puis retirés de la liste."""
    faits = [a for a in courses.lister() if a["coche"]]
    ajouter_stock("\n".join(a["texte"] for a in faits))
    courses.supprimer(coches=True)
    return {"ranges": len(faits), "frigo": stock()}


def avec_le_frigo(limite: int = 24) -> list[dict]:
    st = {s["produit"] for s in stock()}
    if not st:
        return []
    out = []
    for r in _toutes():
        ings = _ingredients(r)
        if not ings:
            continue
        ont = [lib for p, lib in ings if _correspond(st, p)]
        if not ont:
            continue
        manque = [lib for p, lib in ings if not _correspond(st, p)]
        score = 0.6 * len(ont) / len(ings) + 0.2 * len(ont) + (0.1 if r["favori"] else 0) + 0.03 * r["note"]
        out.append({**_resume(r), "utilises": ont, "manquants": manque, "score": round(score, 3)})
    out.sort(key=lambda x: (-x["score"], len(x["manquants"])))
    return out[:limite]


# ════════════════════════════════════════════════════════════ goûts
def _poids(r: dict) -> float:
    w = (2.0 if r["favori"] else 0) + {0: 0, 1: -2, 2: -1, 3: 0.5, 4: 1.5, 5: 2.5}[r["note"]]
    return w + min(3, r.get("cuisinee") or 0) * 0.8


def profil(recettes: list[dict] | None = None) -> dict:
    recettes = recettes if recettes is not None else _toutes()
    ing, cat, tags, df = {}, {}, {}, {}
    for r in recettes:
        for p in {p for p, _ in _ingredients(r)}:
            df[p] = df.get(p, 0) + 1
    n = max(1, len(recettes))
    # Un ingrédient présent partout (beurre, œufs, ail…) en dit peu sur les goûts
    rarete = {p: math.log(1 + n / d) for p, d in df.items()}
    for r in recettes:
        w = _poids(r)
        if not w:
            continue
        for p, _ in _ingredients(r):
            ing[p] = ing.get(p, 0) + w * rarete.get(p, 1)
        if r.get("categorie"):
            cat[r["categorie"]] = cat.get(r["categorie"], 0) + w
        for t in r.get("tags", []):
            tags[t] = tags.get(t, 0) + w
    top = lambda d, n: [k for k, v in sorted(d.items(), key=lambda x: -x[1]) if v > 0][:n]
    courants = {"beurre", "ail", "oignon", "oeuf", "lait", "creme", "echalote", "citron"}
    return {"ingredients": ing, "categories": cat, "tags": tags,
            "aime": [p for p in top(ing, 14) if p not in courants][:8], "categories_aimees": top(cat, 4)}


def _affinite(r: dict, pr: dict) -> float:
    ings = [p for p, _ in _ingredients(r)]
    s = sum(pr["ingredients"].get(p, 0) for p in ings) / math.sqrt(len(ings) or 1)
    s += 0.6 * pr["categories"].get(r.get("categorie") or "", 0)
    s += 0.4 * sum(pr["tags"].get(t, 0) for t in r.get("tags", []))
    return s


def _resume(r: dict) -> dict:
    return {k: r.get(k) for k in ("id", "titre", "image", "maj_le", "total_min", "note", "favori", "categorie",
                                  "source", "portions", "cuisinee", "cuisinee_le", "note_web")}


def idees(mois: int | None = None) -> dict:
    """Sélections pour la page Idées (carnet uniquement, instantané)."""
    rs = _toutes()
    pr = profil(rs)
    saison = _SAISON[mois or dt.date.today().month]
    maint = time.time()
    notes = []
    for r in rs:
        ings = {p for p, _ in _ingredients(r)}
        de_s = sorted(ings & saison)
        aff = _affinite(r, pr)
        jours = (maint - r["cuisinee_le"]) / 86400 if r.get("cuisinee_le") else None
        notes.append((r, aff, de_s, jours))
    aimees = lambda r: r["favori"] or r["note"] >= 4
    a_refaire = sorted([x for x in notes if aimees(x[0]) and (x[3] is None or x[3] > 21)],
                       key=lambda x: -(x[1] + (min(x[3], 180) / 30 if x[3] else 2)))
    deja = {x[0]["id"] for x in a_refaire[:12]}
    jamais = sorted([x for x in notes if not x[0].get("cuisinee") and not (0 < x[0]["note"] <= 2)
                     and x[0]["id"] not in deja], key=lambda x: -x[1])
    saison_l = sorted([x for x in notes if x[2] and not (0 < x[0]["note"] <= 2)],
                      key=lambda x: -(x[1] + 2 * len(x[2])))
    fmt = lambda l, n: [{**_resume(r), "saison": s, "depuis_jours": round(j) if j else None}
                        for r, _, s, j in l[:n]]
    return {"a_refaire": fmt(a_refaire, 12), "jamais": fmt(jamais, 12), "saison": fmt(saison_l, 12),
            "produits_saison": sorted(saison), "aime": pr["aime"], "aime_libelles": [libelle(a) for a in pr["aime"]], "categories_aimees": pr["categories_aimees"],
            "total": len(rs)}


_ACCENTS = {"celeri": "céleri", "epinard": "épinard", "clementine": "clémentine", "mache": "mâche",
            "feve": "fève", "peche": "pêche", "pasteque": "pastèque", "mure": "mûre", "creme": "crème",
            "oeuf": "œuf", "boeuf": "bœuf", "echalote": "échalote", "gruyere": "gruyère", "comte": "comté",
            "chevre": "chèvre", "petit pois": "petits pois", "pate brisee": "pâte brisée",
            "pate feuilletee": "pâte feuilletée", "pate": "pâtes"}


def libelle(p: str) -> str:
    return _ACCENTS.get(p, p)


def requetes_web(mois: int | None = None, n: int = 3) -> list[str]:
    """Recherches web : un ingrédient que vous aimez, puis des produits de saison
    (de préférence ceux que vous aimez aussi), pour des recettes nouvelles."""
    pr = profil()
    saison = sorted(_SAISON[mois or dt.date.today().month],
                    key=lambda x: (-pr["ingredients"].get(x, 0), random.random()))
    aime = [a for a in pr["aime"] if a not in BASIQUES and a not in saison]
    out = []
    if aime:
        out.append(libelle(random.choice(aime[:3])))
    for x in saison:
        if len(out) >= n:
            break
        if libelle(x) not in out:
            out.append(libelle(x))
    return out[:n]


def surprise() -> dict | None:
    rs = [r for r in _toutes() if not (0 < r["note"] <= 2)]
    if not rs:
        return None
    pr = profil(rs)
    saison = _SAISON[dt.date.today().month]
    poids = []
    for r in rs:
        w = 1 + max(0, _affinite(r, pr)) ** 0.5 + 0.5 * len({p for p, _ in _ingredients(r)} & saison)
        if r.get("cuisinee_le") and time.time() - r["cuisinee_le"] < 10 * 86400:
            w *= 0.2                               # faite il y a peu
        poids.append(w)
    return _resume(random.choices(rs, weights=poids, k=1)[0])


# ════════════════════════════════════════════════════════════ planning
def remplir_semaine(debut: str, moments: list[str], depuis: str | None = None) -> list[dict]:
    """Complète les créneaux libres (à partir d'aujourd'hui) avec des recettes variées."""
    from . import planning
    d0 = dt.date.fromisoformat(debut)
    depuis = depuis or dt.date.today().isoformat()
    prevus = planning.lister(debut, 7)
    pris = {(p["jour"], p["moment"]) for p in prevus}
    deja = {p["recette_id"] for p in prevus if p["recette_id"]}
    rs = [r for r in _toutes() if r["id"] not in deja and not (0 < r["note"] <= 2)
          and (r.get("categorie") or "").lower() not in ("dessert", "desserts", "boisson", "boissons", "apéritif")]
    if not rs:
        return []
    pr = profil()
    saison = _SAISON[d0.month]

    def score(r):
        s = _affinite(r, pr) + 1.5 * len({p for p, _ in _ingredients(r)} & saison)
        if r.get("cuisinee_le"):
            s += min(60, (time.time() - r["cuisinee_le"]) / 86400) / 15
        if 0 < (r.get("total_min") or 0) <= 30:
            s += 0.5                                # en semaine, le rapide passe mieux
        return s + random.random() * 2             # un peu de hasard : deux clics, deux menus
    candidats = sorted(rs, key=score, reverse=True)
    ajoutes, derniere_cat = [], None
    for i in range(7):
        jour = (d0 + dt.timedelta(days=i)).isoformat()
        if jour < depuis:
            continue
        for m in moments:
            if (jour, m) in pris or not candidats:
                continue
            r = next((c for c in candidats if (c.get("categorie") or None) != derniere_cat or not derniere_cat),
                     candidats[0])
            candidats.remove(r)
            derniere_cat = r.get("categorie") or None
            ajoutes.append(planning.ajouter(jour, m, r["id"]))
    return ajoutes
