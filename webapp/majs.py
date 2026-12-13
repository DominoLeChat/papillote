# -*- coding: utf-8 -*-
"""Recherche discrète de mises à jour.

L'image Docker connaît le commit dont elle est issue (PAPILLOTE_VERSION,
fixé par la CI). Toutes les 12 h, on demande à GitHub quel est le dernier
commit de main dont les images ont été construites avec succès, puis la liste
des nouveautés entre les deux. Deux requêtes anonymes, sans aucune donnée
envoyée : l'API publique de GitHub suffit (dépôt public).

Rien n'est installé automatiquement : l'interface affiche une pastille et la
marche à suivre (Dockhand : Pull & redeploy)."""
from __future__ import annotations
import json, logging, os, threading, time, urllib.request

log = logging.getLogger("majs")
DEPOT = os.environ.get("PAPILLOTE_DEPOT", "DominoLeChat/papillote")
VERSION = os.environ.get("PAPILLOTE_VERSION", "")          # sha du commit, vide en dev
DATE_VERSION = os.environ.get("PAPILLOTE_DATE", "")
INTERVALLE = 12 * 3600
API = "https://api.github.com"

ETAT: dict = {"verifie_le": 0, "disponible": False, "erreur": "", "derniere": "",
              "date": "", "nouveautes": [], "nombre": 0}
_VERROU = threading.Lock()


def _get(url: str):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "papillote-maj"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def active() -> bool:
    import imprimantes
    return bool(imprimantes.charger().get("verifier_majs", True))


def verifier(forcer: bool = False) -> dict:
    """Met à jour ETAT. Ne lève jamais : une erreur réseau est juste notée."""
    with _VERROU:
        if not VERSION:
            ETAT.update(erreur="Version de développement : pas de recherche de mise à jour")
            return ETAT
        if not forcer and time.time() - ETAT["verifie_le"] < INTERVALLE:
            return ETAT
        try:
            runs = _get(f"{API}/repos/{DEPOT}/actions/workflows/images.yml/runs"
                        "?branch=main&event=push&status=success&per_page=1")["workflow_runs"]
            if not runs:
                raise ValueError("aucune image publiée")
            derniere = runs[0]["head_sha"]
            ETAT.update(derniere=derniere, date=runs[0].get("updated_at", ""), erreur="")
            if derniere.startswith(VERSION) or VERSION.startswith(derniere):
                ETAT.update(disponible=False, nouveautes=[], nombre=0)
            else:
                cmp = _get(f"{API}/repos/{DEPOT}/compare/{VERSION}...{derniere}")
                commits = [c for c in cmp.get("commits", [])
                           if not c["commit"]["message"].startswith("Merge ")]
                ETAT.update(
                    disponible=cmp.get("ahead_by", 0) > 0 and cmp.get("status") != "behind",
                    nombre=len(commits),
                    nouveautes=[c["commit"]["message"].split("\n")[0][:120]
                                for c in reversed(commits)][:8])
        except Exception as exc:
            log.info("Recherche de mise à jour impossible : %s", exc)
            ETAT["erreur"] = "GitHub injoignable pour l'instant"
        ETAT["verifie_le"] = time.time()
        return ETAT


def etat() -> dict:
    return {**ETAT, "version": VERSION[:7] or "dev", "date_version": DATE_VERSION,
            "active": active(), "depot": DEPOT}


def boucle() -> None:
    time.sleep(60)                        # laisser démarrer le reste
    while True:
        try:
            if active():
                verifier()
        except Exception:
            log.exception("Boucle de mise à jour")
        time.sleep(3600)
