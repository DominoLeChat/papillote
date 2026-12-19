# -*- coding: utf-8 -*-
"""Courses en ligne : remplir son panier Intermarché, E.Leclerc ou Auchan Drive.

Ces enseignes n'offrent pas d'API publique (Jow passe par des partenariats
commerciaux) et leurs sites bloquent les robots. Papillote ne se connecte donc
jamais à votre compte : chaque article de la liste ouvre la recherche du drive
dans votre navigateur, où vous êtes déjà connecté, avec un terme de recherche
nettoyé (« 4 tomates bien mûres » -> « tomates »). Un clic sur « ajouter au
panier » chez le drive, retour à Papillote, l'article est coché.

Quand vous collez l'adresse d'un produit précis (« ce lait-là »), Papillote
la retient : la fois suivante, le lien ouvre directement ce produit.

Les adresses de recherche sont des modèles modifiables ({q} = le terme), au cas
où un site changerait les siennes."""
from __future__ import annotations
import json, re, time
from urllib.parse import quote, urlparse

from . import db, courses, suggestions as S

ENSEIGNES = {
    "intermarche": {"nom": "Intermarché", "recherche": "https://www.intermarche.com/recherche/{q}",
                    "accueil": "https://www.intermarche.com/", "mail": "intermarche"},
    "leclerc": {"nom": "E.Leclerc Drive", "recherche": "{magasin}/recherche.aspx?TexteRecherche={q}",
                "accueil": "{magasin}", "mail": "leclerc",
                "magasin": True},
    "auchan": {"nom": "Auchan", "recherche": "https://www.auchan.fr/recherche?text={q}",
               "accueil": "https://www.auchan.fr/", "mail": "auchan"},
}

# Précisions de recette inutiles pour chercher un produit
_COUPE = re.compile(r"\s+(?:en |coupée?s?|émincée?s?|hachée?s?|râpée?s?|pelée?s?|épépinée?s?|bien |très |"
                    r"de préférence|ou |pour |à température|tiède|ramollie?s?|fondue?s?|battue?s?|"
                    r"finement|grossièrement|environ)", re.I)
_ADJ = re.compile(r"\b(?:gros(?:se)?s?|petite?s?|moyenne?s?|belles?|beaux?|beau|frais|fraîches?|mûre?s?|"
                  r"entière?s?|bio)\b", re.I)


def reglages() -> dict:
    try:
        d = json.loads(db.reglage("drive") or "{}")
    except json.JSONDecodeError:
        d = {}
    d.setdefault("enseigne", "")
    d.setdefault("magasin", "")
    d.setdefault("modeles", {})
    return d


def definir(champs: dict) -> dict:
    d = reglages()
    if "enseigne" in champs:
        if champs["enseigne"] and champs["enseigne"] not in ENSEIGNES:
            raise ValueError("Enseigne inconnue")
        d["enseigne"] = champs["enseigne"]
    if "magasin" in champs:
        d["magasin"] = magasin(champs["magasin"] or "")
    if isinstance(champs.get("modeles"), dict):
        for k, v in champs["modeles"].items():
            if k in ENSEIGNES:
                v = (v or "").strip()
                if v and "{q}" not in v:
                    raise ValueError("Le modèle d'adresse doit contenir {q} à la place du produit")
                if v:
                    d["modeles"][k] = v
                else:
                    d["modeles"].pop(k, None)
    db.definir_reglage("drive", json.dumps(d, ensure_ascii=False))
    return d


def magasin(url: str) -> str:
    """Adresse d'un magasin Leclerc Drive, réduite à sa racine :
    https://fd5-courses.leclercdrive.fr/magasin-063101-063101-Clermont/rayon-…  ->  …/magasin-063101-063101-Clermont"""
    url = url.strip()
    if not url:
        return ""
    if not re.match(r"https?://", url):
        url = "https://" + url
    m = re.match(r"(https?://[^/]+/magasin-[^/?#]+)", url, re.I)
    if m:
        return m.group(1)
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def terme(texte: str) -> str:
    """Ce qu'on tape dans la recherche du drive."""
    a = courses.analyser(texte)
    nom = re.sub(r"\(.*?\)", " ", a["nom"] or texte)
    nom = _COUPE.split(nom)[0]
    nom = _ADJ.sub(" ", nom)
    nom = re.sub(r"\s+", " ", nom).strip(" ,.-") or (a["nom"] or texte).strip()
    if len(nom.split()) > 4:                     # description trop longue : le produit de base
        nom = S.libelle(courses.produit(nom))
    return nom[:1].upper() + nom[1:]


def lien_recherche(q: str, d: dict | None = None) -> str:
    d = d or reglages()
    e = d.get("enseigne")
    if e not in ENSEIGNES:
        return ""
    modele = d["modeles"].get(e) or ENSEIGNES[e]["recherche"]
    if "{magasin}" in modele:
        if not d.get("magasin"):
            return ""
        modele = modele.replace("{magasin}", d["magasin"].rstrip("/"))
    return modele.replace("{q}", quote(q))


def lien_accueil(d: dict | None = None) -> str:
    d = d or reglages()
    e = ENSEIGNES.get(d.get("enseigne") or "")
    if not e:
        return ""
    if "{magasin}" in e["accueil"]:
        return e["accueil"].replace("{magasin}", d["magasin"].rstrip("/")) if d.get("magasin") else ""
    return e["accueil"]


# ------------------------------------------------------------ produits retenus
def _produits() -> dict:
    try:
        return json.loads(db.reglage("drive_produits") or "{}")
    except json.JSONDecodeError:
        return {}


def retenir(enseigne: str, cle: str, url: str, nom: str = "") -> None:
    if enseigne not in ENSEIGNES or not cle:
        raise ValueError("Article inconnu")
    url = (url or "").strip()
    if url and not re.match(r"https?://", url):
        raise ValueError("Collez l'adresse complète du produit (https://…)")
    p = _produits()
    k = f"{enseigne}:{cle}"
    if url:
        p[k] = {"url": url, "nom": (nom or "").strip()[:80], "le": int(time.time())}
    else:
        p.pop(k, None)
    db.definir_reglage("drive_produits", json.dumps(p, ensure_ascii=False))


def articles() -> list[dict]:
    d = reglages()
    retenus = _produits()
    out = []
    for a in courses.lister():
        t = terme(a["texte"])
        r = retenus.get(f"{d['enseigne']}:{a['cle']}")
        out.append({"id": a["id"], "texte": a["texte"], "quantite": a["quantite"], "rayon": a["rayon"],
                    "coche": a["coche"], "cle": a["cle"], "terme": t, "lien": lien_recherche(t, d),
                    "produit": r})
    return out


def etat() -> dict:
    d = reglages()
    return {"enseignes": [{"id": k, "nom": v["nom"], "magasin": bool(v.get("magasin")),
                           "modele": d["modeles"].get(k) or v["recherche"]} for k, v in ENSEIGNES.items()],
            "reglages": d, "accueil": lien_accueil(d), "articles": articles()}
