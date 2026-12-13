# -*- coding: utf-8 -*-
"""Synchronisation du carnet de recettes Marmiton (favoris).

Marmiton n'a pas d'API publique : on lit la page du carnet avec le cookie de
session du navigateur (copié une fois dans les réglages), on y repère tous
les liens de fiches recettes, page après page, puis on importe chaque recette
en la marquant ❤ favorite. Les recettes déjà présentes gardent la note et
les commentaires de l'utilisateur.

Si le cookie expire, la page renvoie l'écran de connexion : 0 lien trouvé,
l'interface demande alors de recoller le cookie."""
from __future__ import annotations
import logging, re, threading, time
from urllib.parse import urlencode, urlparse, parse_qsl, urlunparse

from . import db
from .importer import page, importer_url

log = logging.getLogger("recettes.marmiton")
LIEN = re.compile(r"https?://www\.marmiton\.org/recettes/recette_[\w\-]+_\d+\.aspx", re.I)
LIEN_REL = re.compile(r'href=["\'](/recettes/recette_[\w\-]+_\d+\.aspx)', re.I)
MAX_PAGES = 40

ETAT = {"en_cours": False, "total": 0, "fait": 0, "nouvelles": 0,
        "erreurs": [], "message": "", "fin": 0}


def _page_n(url: str, n: int) -> str:
    if n == 1:
        return url
    p = urlparse(url)
    q = dict(parse_qsl(p.query))
    q["page"] = str(n)
    return urlunparse(p._replace(query=urlencode(q)))


def liens_du_carnet(url: str, cookie: str) -> list[str]:
    liens: list[str] = []
    for n in range(1, MAX_PAGES + 1):
        html = page(_page_n(url, n), cookie=cookie)
        trouves = LIEN.findall(html) + \
            ["https://www.marmiton.org" + x for x in LIEN_REL.findall(html)]
        neufs = [l for l in dict.fromkeys(trouves) if l not in liens]
        if not neufs:
            break
        liens += neufs
    return liens


def _travail(url: str, cookie: str) -> None:
    try:
        ETAT["message"] = "Lecture du carnet…"
        liens = liens_du_carnet(url, cookie)
        if not liens:
            ETAT["message"] = ("Aucune recette trouvée : le cookie a sans doute expiré "
                               "ou l'adresse du carnet n'est pas la bonne.")
            return
        connues = db.urls_connues(liens)
        ETAT.update(total=len(liens), message="Import des recettes…")
        for l in liens:
            try:
                importer_url(l, marmiton=True)
                if l not in connues:
                    ETAT["nouvelles"] += 1
            except Exception as exc:
                ETAT["erreurs"].append(f"{l} : {exc}")
            ETAT["fait"] += 1
            time.sleep(0.4)                 # courtoisie envers le site
        db.definir_reglage("marmiton_derniere_synchro", str(int(time.time())))
        ETAT["message"] = (f"{ETAT['total']} recettes dans le carnet, "
                           f"{ETAT['nouvelles']} nouvelles.")
    except Exception as exc:
        log.exception("Synchro Marmiton")
        ETAT["message"] = f"Erreur : {exc}"
    finally:
        ETAT["en_cours"] = False
        ETAT["fin"] = int(time.time())


def lancer() -> dict:
    url = db.reglage("marmiton_carnet_url").strip()
    cookie = db.reglage("marmiton_cookie").strip()
    if not url or not cookie:
        raise ValueError("Renseignez d'abord l'adresse du carnet et le cookie Marmiton")
    if ETAT["en_cours"]:
        return ETAT
    ETAT.update(en_cours=True, total=0, fait=0, nouvelles=0, erreurs=[],
                message="Démarrage…", fin=0)
    threading.Thread(target=_travail, args=(url, cookie), daemon=True).start()
    return ETAT


def boucle_auto() -> None:
    """Synchro périodique si MARMITON_SYNC_HEURES > 0 (thread démon)."""
    import imprimantes

    def _boucle():
        while True:
            heures = float(imprimantes.charger().get("marmiton_sync_heures") or 0)
            time.sleep(max(1.0, heures or 1.0) * 3600)
            if heures > 0:
                try:
                    lancer()
                except ValueError:
                    pass
    threading.Thread(target=_boucle, daemon=True).start()
