# -*- coding: utf-8 -*-
"""Routes : recherche par envies, panier drive, dernières courses -> frigo."""
from __future__ import annotations
from flask import jsonify, request

from . import bp, db, envies, drive, achats, recherche_web, suggestions


def _err(exc, code=400):
    return jsonify(ok=False, error=str(exc)), code


# ════════════════════════════════════════════════════════════ envies
@bp.get("/api/envies")
def envies_chercher():
    from .organisation import aujourdhui
    q = request.args.get("q", "")
    return jsonify(ok=True, **envies.chercher(q, limite=int(request.args.get("n") or 24), mois=aujourdhui().month))


@bp.get("/api/envies/web")
def envies_web():
    """Recettes nouvelles sur le web pour la même envie (exclusions respectées)."""
    c = envies.comprendre(request.args.get("q", ""))
    q = envies.requete_web(c)
    res = envies.filtrer_web(c, recherche_web.chercher(q)["resultats"])
    connues = db.urls_connues([r["url"] for r in res])
    res = [r for r in res if r["url"] not in connues]
    return jsonify(ok=True, requete=q, resultats=res[:24])


# ════════════════════════════════════════════════════════════ drive
@bp.get("/api/drive")
def drive_etat():
    return jsonify(ok=True, **drive.etat())


@bp.post("/api/drive/reglages")
def drive_reglages():
    try:
        drive.definir(request.get_json(force=True) or {})
        return jsonify(ok=True, **drive.etat())
    except ValueError as exc:
        return _err(exc)


@bp.post("/api/drive/produit")
def drive_produit():
    d = request.get_json(force=True) or {}
    try:
        drive.retenir(d.get("enseigne") or drive.reglages()["enseigne"], d.get("cle", ""), d.get("url", ""), d.get("nom", ""))
        return jsonify(ok=True, **drive.etat())
    except ValueError as exc:
        return _err(exc)


# ════════════════════════════════════════════════════════════ dernières courses
@bp.post("/api/achats/lire")
def achats_lire():
    """Texte collé ou fichier (PDF, e-mail .eml, page HTML) -> produits reconnus (aperçu)."""
    try:
        f = request.files.get("file")
        texte = achats.texte_fichier(f.filename, f.read()) if f else (request.get_json(force=True) or {}).get("texte", "")
        prods = achats.lire(texte)
        st = {s["produit"] for s in suggestions.stock()}
        for p in prods:
            p["deja"] = p["produit"] in st
        return jsonify(ok=True, produits=prods)
    except ValueError as exc:
        return _err(exc)


@bp.post("/api/achats/ranger")
def achats_ranger():
    d = request.get_json(force=True) or {}
    n = achats.ranger(d.get("produits") or [], d.get("origine", ""))
    return jsonify(ok=True, ajoutes=n, frigo=suggestions.stock())


@bp.get("/api/achats/mail")
def achats_mail():
    return jsonify(ok=True, reglages=achats.reglages_mail(public=True), etat=achats.ETAT,
                   dernier=int(db.reglage("courses_mail_dernier", "0") or 0))


@bp.post("/api/achats/mail")
def achats_mail_definir():
    d = request.get_json(force=True) or {}
    r = achats.definir_mail(d)
    if d.get("relever"):
        try:
            achats.reglages_mail() and achats.relever_en_fond()
        except ValueError as exc:
            return _err(exc)
    return jsonify(ok=True, reglages=r, etat=achats.ETAT)
