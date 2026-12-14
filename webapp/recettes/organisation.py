# -*- coding: utf-8 -*-
"""Routes du planning des repas, de la liste de courses et du mode cuisine."""
from __future__ import annotations
import datetime as dt, io
from flask import jsonify, request, send_file

from . import bp, db, courses, planning, impression


def _err(exc, code=400):
    return jsonify(ok=False, error=str(exc)), code


def aujourdhui() -> dt.date:
    """Date du jour dans le fuseau des Réglages (le conteneur tourne souvent en UTC)."""
    import imprimantes
    from zoneinfo import ZoneInfo
    try:
        return dt.datetime.now(ZoneInfo(imprimantes.charger().get("fuseau") or "Europe/Paris")).date()
    except Exception:
        return dt.date.today()


def _debut() -> str:
    d = request.args.get("debut") or (request.get_json(silent=True) or {}).get("debut")
    return d or planning.lundi(aujourdhui()).isoformat()


def _jours() -> int:
    d = request.args.get("jours") or (request.get_json(silent=True) or {}).get("jours") or 7
    return max(1, min(31, int(d)))


# ════════════════════════════════════════════════════════════ planning
@bp.get("/api/planning")
def planning_lister():
    return jsonify(ok=True, debut=_debut(), aujourdhui=aujourdhui().isoformat(),
                   repas=planning.lister(_debut(), _jours()))


@bp.post("/api/planning")
def planning_ajouter():
    d = request.get_json(force=True) or {}
    try:
        return jsonify(ok=True, repas=planning.ajouter(d.get("jour") or aujourdhui().isoformat(),
                                                       d.get("moment", "soir"), d.get("recette_id"),
                                                       d.get("texte", ""), int(d.get("portions") or 0)))
    except (ValueError, TypeError) as exc:
        return _err(exc)


@bp.patch("/api/planning/<int:pid>")
def planning_modifier(pid):
    try:
        return jsonify(ok=True, repas=planning.modifier(pid, request.get_json(force=True) or {}))
    except ValueError as exc:
        return _err(exc)


@bp.delete("/api/planning/<int:pid>")
def planning_supprimer(pid):
    planning.supprimer(pid)
    return jsonify(ok=True)


@bp.post("/api/planning/courses")
def planning_courses():
    return jsonify(ok=True, **planning.vers_courses(_debut(), _jours()))


def _titre_menu(debut: str, jours: int) -> str:
    d0 = dt.date.fromisoformat(debut)
    if jours == 1:
        return "Menu du " + planning.nom_jour(d0, mois=True).lower()
    return "Menu de la semaine du " + planning.nom_jour(d0, mois=True).split(" ", 1)[1]


@bp.post("/api/planning/imprimer")
def planning_imprimer():
    import documents
    debut, jours = _debut(), _jours()
    m, titre = planning.menu(debut, jours), _titre_menu(debut, jours)
    try:
        p = impression.imprimer_document(impression.blocs_menu(m, titre),
                                         lambda f: documents.menu(m, titre, f), titre,
                                         (request.get_json(silent=True) or {}).get("imprimante", ""))
        return jsonify(ok=True, role=p["role"])
    except Exception as exc:
        return _err(exc, 500)


@bp.get("/api/planning/menu.pdf")
def planning_pdf():
    import documents
    debut, jours = _debut(), _jours()
    pdf = documents.menu(planning.menu(debut, jours), _titre_menu(debut, jours))
    return send_file(io.BytesIO(pdf), mimetype="application/pdf", download_name="menu.pdf")


# ════════════════════════════════════════════════════════════ courses
@bp.get("/api/courses")
def courses_lister():
    return jsonify(ok=True, articles=courses.lister(), rayons=courses.RAYONS)


@bp.post("/api/courses")
def courses_ajouter():
    d = request.get_json(force=True) or {}
    ajoutes = [a for l in str(d.get("texte", "")).splitlines() if (a := courses.ajouter(l))]
    return jsonify(ok=True, ajoutes=ajoutes, articles=courses.lister())


@bp.post("/api/courses/recette/<int:rid>")
def courses_recette(rid):
    r = db.obtenir(rid)
    if not r:
        return _err(ValueError("Introuvable"), 404)
    n = courses.ajouter_recette(r, int((request.get_json(silent=True) or {}).get("portions") or 0))
    return jsonify(ok=True, articles=n)


@bp.patch("/api/courses/<int:iid>")
def courses_modifier(iid):
    courses.modifier(iid, request.get_json(force=True) or {})
    return jsonify(ok=True, articles=courses.lister())


@bp.delete("/api/courses/<int:iid>")
def courses_supprimer(iid):
    courses.supprimer(iid)
    return jsonify(ok=True, articles=courses.lister())


@bp.post("/api/courses/vider")
def courses_vider():
    d = request.get_json(silent=True) or {}
    courses.supprimer(coches=not d.get("tout"), tout=bool(d.get("tout")))
    return jsonify(ok=True, articles=courses.lister())


@bp.post("/api/courses/imprimer")
def courses_imprimer():
    import documents
    rayons = courses.par_rayon()
    try:
        p = impression.imprimer_document(impression.blocs_courses(rayons),
                                         lambda f: documents.courses(rayons, format_=f), "Liste de courses",
                                         (request.get_json(silent=True) or {}).get("imprimante", ""))
        return jsonify(ok=True, role=p["role"])
    except Exception as exc:
        return _err(exc, 500)


@bp.get("/api/courses.pdf")
def courses_pdf():
    import documents
    return send_file(io.BytesIO(documents.courses(courses.par_rayon())), mimetype="application/pdf",
                     download_name="courses.pdf")


# ════════════════════════════════════════════════════════════ mode cuisine
@bp.post("/api/recettes/<int:rid>/cuisinee")
def recette_cuisinee(rid):
    db.marquer_cuisinee(rid)
    return jsonify(ok=True, recette=db.obtenir(rid))


# ════════════════════════════════════════════════════════════ frigo et idées
from . import suggestions, recherche_web  # noqa: E402


@bp.get("/api/frigo")
def frigo_lister():
    return jsonify(ok=True, frigo=suggestions.stock())


@bp.post("/api/frigo")
def frigo_ajouter():
    return jsonify(ok=True, frigo=suggestions.ajouter_stock((request.get_json(force=True) or {}).get("texte", "")))


@bp.delete("/api/frigo/<int:iid>")
def frigo_retirer(iid):
    return jsonify(ok=True, frigo=suggestions.retirer_stock(iid))


@bp.post("/api/frigo/vider")
def frigo_vider():
    return jsonify(ok=True, frigo=suggestions.retirer_stock(tout=True))


@bp.post("/api/courses/ranger")
def courses_ranger():
    r = suggestions.ranger_courses()
    return jsonify(ok=True, articles=courses.lister(), **r)


@bp.get("/api/idees")
def idees():
    mois = aujourdhui().month
    return jsonify(ok=True, **suggestions.idees(mois), frigo=suggestions.stock(),
                   avec_le_frigo=suggestions.avec_le_frigo())


@bp.get("/api/idees/web")
def idees_web():
    """Nouvelles recettes sur le web, inspirées des goûts et de la saison."""
    requetes = suggestions.requetes_web(aujourdhui().month)
    vus, res = set(), []
    for q in requetes:
        for r in recherche_web.chercher(q)["resultats"][:6]:
            if r["url"] not in vus:
                vus.add(r["url"])
                res.append({**r, "requete": q})
    connues = db.urls_connues([r["url"] for r in res])
    res = [r for r in res if r["url"] not in connues]      # seulement des nouveautés
    return jsonify(ok=True, requetes=requetes, resultats=res[:12])


@bp.get("/api/idees/surprise")
def idees_surprise():
    r = suggestions.surprise()
    return jsonify(ok=True, recette=r) if r else _err(ValueError("Le carnet est vide"), 404)


@bp.post("/api/idees/manquants/<int:rid>")
def idees_manquants(rid):
    """Ajoute aux courses ce qui manque (d'après le frigo) pour une recette."""
    r = db.obtenir(rid)
    if not r:
        return _err(ValueError("Introuvable"), 404)
    st = {s["produit"] for s in suggestions.stock()}
    n = 0
    for ligne in r["ingredients"]:
        a = courses.analyser(ligne)
        p = suggestions.canon(a["nom"]) if a["nom"] else ""
        if p and p not in suggestions.BASIQUES and not suggestions._correspond(st, p):
            if courses.ajouter(ligne, 1.0, r["titre"]):
                n += 1
    return jsonify(ok=True, articles=n)


@bp.post("/api/planning/remplir")
def planning_remplir():
    d = request.get_json(silent=True) or {}
    moments = [m for m in d.get("moments", ["soir"]) if m in planning.MOMENTS] or ["soir"]
    ajoutes = suggestions.remplir_semaine(_debut(), moments, aujourdhui().isoformat())
    return jsonify(ok=True, ajoutes=len(ajoutes))
