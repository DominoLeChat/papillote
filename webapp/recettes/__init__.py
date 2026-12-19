# -*- coding: utf-8 -*-
"""Onglet Recettes : bibliothèque, recherche web, synchro Marmiton, impression."""
from __future__ import annotations
import io, json, logging, re, threading, time
from flask import (Blueprint, jsonify, request, send_from_directory, redirect,
                   send_file, Response)
from PIL import Image

import tickets as tickets_mod
from . import db, importer, recherche_web, marmiton, impression

log = logging.getLogger("recettes")
bp = Blueprint("recettes", __name__)


def _err(exc: Exception, code: int = 400):
    log.warning("%s", exc)
    return jsonify(ok=False, error=str(exc)), code


def _bool(v) -> bool:
    return str(v).lower() in ("1", "true", "on", "oui", "yes")


# ------------------------------------------------------------ bibliothèque
@bp.get("/api/recettes")
def lister():
    a = request.args
    q = a.get("q", "").strip()
    filtres = dict(favoris=_bool(a.get("favoris")), note_min=int(a.get("note_min") or 0),
                   temps_max=int(a.get("temps_max") or 0), categorie=a.get("categorie", ""),
                   tag=a.get("tag", ""), source=a.get("source", ""))
    items = db.chercher(q=q, tri=a.get("tri", "recent"), **filtres)
    extra = {}
    # Saisie en langage courant (« rapide sans fromage », « avec ce que j'ai au frigo ») ou
    # mots introuvables tels quels : la recherche par envies prend le relais
    if q:
        from . import envies
        c = envies.comprendre(q)
        naturelle = envies.est_naturelle(c)
        e = envies.chercher(c, limite=500) if naturelle or not items else None
        if e and (naturelle or not e["approche"]):
            ids = [r["id"] for r in e["recettes"]]
            gardes = {r["id"]: r for r in db.chercher(limite=100000, **filtres)} if any(filtres.values()) else None
            items = [db.obtenir(i) for i in ids if gardes is None or i in gardes]
            pourquoi = {r["id"]: r["pourquoi"] for r in e["recettes"]}
            for r in items:
                r["pourquoi"] = pourquoi.get(r["id"], [])
            extra = {"compris": e["puces"], "requete_web": e["requete_web"], "approche": e["approche"]}
    # La liste n'a besoin que du résumé
    for r in items:
        r["nb_ingredients"] = len(r.pop("ingredients"))
        r.pop("etapes")
    return jsonify(ok=True, recettes=items, **extra)


@bp.get("/api/recettes/facettes")
def facettes():
    return jsonify(ok=True, **db.facettes())


@bp.get("/api/recettes/<int:rid>")
def detail(rid):
    r = db.obtenir(rid)
    return jsonify(ok=True, recette=r) if r else _err(ValueError("Introuvable"), 404)


@bp.patch("/api/recettes/<int:rid>")
def modifier(rid):
    r = db.modifier(rid, request.get_json(force=True) or {})
    return jsonify(ok=True, recette=r)


@bp.delete("/api/recettes/<int:rid>")
def supprimer(rid):
    db.supprimer(rid)
    return jsonify(ok=True)


@bp.post("/api/recettes")
def creer():
    """Saisie manuelle : ingrédients/étapes en listes ou en texte (1 par ligne)."""
    d = request.get_json(force=True) or {}
    for k in ("ingredients", "etapes", "tags"):
        if isinstance(d.get(k), str):
            sep = "," if k == "tags" else "\n"
            d[k] = [x.strip() for x in d[k].split(sep) if x.strip()]
    if not (d.get("titre") or "").strip():
        return _err(ValueError("Donnez un titre à la recette"))
    d = {k: v for k, v in d.items() if k in db.EDITABLES}
    d["source"] = "maison"
    return jsonify(ok=True, recette=db.ajouter(d))


@bp.post("/api/recettes/<int:rid>/photo")
def photo(rid):
    f = request.files.get("file")
    if not f:
        return _err(ValueError("Aucun fichier"))
    img = Image.open(f.stream).convert("RGB")
    img.thumbnail((900, 900))
    nom = f"{rid}.jpg"
    img.save(db.IMG_DIR / nom, "JPEG", quality=84)
    db.definir_image(rid, nom)
    return jsonify(ok=True, recette=db.obtenir(rid))


@bp.get("/recettes/img/<path:fichier>")
def image(fichier):
    return send_from_directory(db.IMG_DIR, fichier, max_age=86400)


@bp.get("/api/recettes/export.json")
def export():
    items = db.chercher(limite=100000)
    return Response(json.dumps(items, ensure_ascii=False, indent=1),
                    mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=recettes.json"})


@bp.post("/api/recettes/import-json")
def importer_json():
    """Réimporte un export JSON de Papillote (fusion : rien n'est écrasé sauf le contenu)."""
    f = request.files.get("file")
    try:
        items = json.load(f.stream) if f else (request.get_json(force=True) or [])
        if isinstance(items, dict):
            items = items.get("recettes", [])
        n = 0
        for it in items[:20000]:
            if not isinstance(it, dict) or not str(it.get("titre", "")).strip():
                continue
            champs = {k: v for k, v in it.items() if k in db.EDITABLES | {"url", "source", "note_web", "marmiton"}}
            champs["url"] = champs.get("url") or None
            if not champs["url"] and db.conn().execute(
                    "SELECT 1 FROM recettes WHERE url IS NULL AND titre=?", (champs["titre"],)).fetchone():
                continue                     # recette maison déjà présente
            db.ajouter(champs)
            n += 1
        return jsonify(ok=True, importees=n)
    except (ValueError, TypeError) as exc:
        return _err(ValueError(f"Fichier illisible : {exc}"))


# ------------------------------------------------------------ import
@bp.post("/api/recettes/import")
def importer_une():
    d = request.get_json(force=True) or {}
    try:
        r = importer.importer_url(d.get("url", ""))
        if d.get("favori"):
            r = db.modifier(r["id"], {"favori": True})
        return jsonify(ok=True, recette=r)
    except Exception as exc:
        return _err(exc)


@bp.post("/api/recettes/import-lot")
def importer_lot():
    texte = (request.get_json(force=True) or {}).get("urls", "")
    import re
    urls = list(dict.fromkeys(re.findall(r"https?://\S+", texte)))
    ok, erreurs = [], []
    for u in urls[:200]:
        try:
            ok.append(importer.importer_url(u)["id"])
        except Exception as exc:
            erreurs.append({"url": u, "error": str(exc)})
    return jsonify(ok=True, importees=len(ok), erreurs=erreurs)


@bp.get("/ajouter")
def ajouter_depuis_partage():
    """Cible du favori « + Papillote » et du raccourci iOS (menu Partager)."""
    url = request.args.get("url", "")
    try:
        r = importer.importer_url(url)
        if _bool(request.args.get("favori", "1")):
            db.modifier(r["id"], {"favori": True})
        if _bool(request.args.get("imprimer")):
            impression.imprimer(db.obtenir(r["id"]), impression.Options())
        return redirect(f"/#recette={r['id']}")
    except Exception as exc:
        return Response(f"<meta name=viewport content='width=device-width'>"
                        f"<p style='font:1.1rem sans-serif;padding:1rem'>❌ {exc}</p>"
                        f"<p><a href='/'>Retour</a></p>", status=400)


# ------------------------------------------------------------ recherche web
@bp.get("/api/recettes/web")
def web():
    q = request.args.get("q", "")
    src = [s for s in request.args.get("sources", "").split(",") if s]
    res = recherche_web.chercher(q, src or None)
    connues = db.urls_connues([r["url"] for r in res["resultats"]])
    for r in res["resultats"]:
        r["id"] = connues.get(r["url"])
    return jsonify(ok=True, **res)


@bp.get("/api/recettes/web/infos")
def web_infos():
    url = request.args.get("url", "")
    if not re.match(r"https?://", url):
        return _err(ValueError("URL invalide"))
    return jsonify(ok=True, **recherche_web.infos(url, request.args.get("image", "")))


@bp.get("/api/recettes/cache")
def cache_etat():
    return jsonify(ok=True, **recherche_web.etat())


@bp.post("/api/recettes/cache/vider")
def cache_vider():
    recherche_web.vider()
    return jsonify(ok=True, **recherche_web.etat())


@bp.get("/recettes/vignettes/<fichier>")
def vignette(fichier):
    if not re.fullmatch(r"[0-9a-f]{20}\.jpg", fichier):
        return _err(ValueError("Introuvable"), 404)
    return send_from_directory(recherche_web.CACHE_DIR, fichier, max_age=7 * 86400)


@bp.get("/api/recettes/sources")
def sources():
    return jsonify(ok=True, sources=[{"id": s["id"], "nom": s["nom"]}
                                     for s in recherche_web.SOURCES])


@bp.post("/api/recettes/web/apercu")
def web_apercu():
    try:
        url = (request.get_json(force=True) or {}).get("url", "")
        recherche_web.compter(url, 3)        # une fiche ouverte compte plus qu'un passage
        return jsonify(ok=True, recette=importer.apercu_url(url))
    except Exception as exc:
        return _err(exc)


# ------------------------------------------------------------ impression
def _recette_et_options():
    d = request.get_json(silent=True) or {}
    if request.method == "GET":
        d = {"options": dict(request.args)}
    return d, impression.Options.depuis(d.get("options"))


@bp.post("/api/recettes/<int:rid>/imprimer")
def imprimer(rid):
    _, o = _recette_et_options()
    r = db.obtenir(rid)
    if not r:
        return _err(ValueError("Introuvable"), 404)
    try:
        p = impression.imprimer(r, o)
        return jsonify(ok=True, imprimante=p["id"], role=p["role"])
    except Exception as exc:
        return _err(exc, 500)


def _pdf_recette(rid):
    import documents, imprimantes
    _, o = _recette_et_options()
    r = db.obtenir(rid)
    if not r:
        return None, None
    return r, documents.recette(r, o, impression.format_page(imprimantes.par_role("page")))


@bp.get("/api/recettes/<int:rid>/fiche.pdf")
def fiche_pdf(rid):
    """Fiche A4 : imprimable depuis n'importe quel appareil (bouton PDF)."""
    r, pdf = _pdf_recette(rid)
    if not r:
        return _err(ValueError("Introuvable"), 404)
    nom = re.sub(r"[^\w\- ]+", "", r["titre"])[:60].strip() or "recette"
    return send_file(io.BytesIO(pdf), mimetype="application/pdf", download_name=f"{nom}.pdf",
                     as_attachment=_bool(request.args.get("telecharger")))


@bp.get("/api/recettes/<int:rid>/apercu-page.png")
def apercu_page(rid):
    import documents
    r, pdf = _pdf_recette(rid)
    if not r:
        return _err(ValueError("Introuvable"), 404)
    png = documents.apercu_png(pdf)
    if not png:
        return _err(ValueError("Aperçu indisponible (poppler absent)"), 501)
    return send_file(io.BytesIO(png), mimetype="image/png")


@bp.get("/api/recettes/<int:rid>/apercu.png")
def apercu(rid):
    _, o = _recette_et_options()
    r = db.obtenir(rid)
    if not r:
        return _err(ValueError("Introuvable"), 404)
    import imprimantes
    p = imprimantes.obtenir(o.imprimante) if o.imprimante else None
    if p and p["role"] == "ticket":
        tickets_mod.configurer(p)
    else:
        impression.format_courant()
    png = impression.apercu_png(impression.mise_en_page(r, o))
    return send_file(io.BytesIO(png), mimetype="image/png")


@bp.post("/api/recettes/imprimer-url")
def imprimer_url():
    """Imprime un résultat web sans l'ajouter à la bibliothèque."""
    d, o = _recette_et_options()
    try:
        r = importer.apercu_url(d.get("url", ""))
        impression.imprimer(r, o)
        return jsonify(ok=True)
    except Exception as exc:
        return _err(exc, 500)


# ------------------------------------------------------------ Marmiton
@bp.get("/api/recettes/marmiton")
def marmiton_etat():
    return jsonify(ok=True, carnet_url=db.reglage("marmiton_carnet_url"),
                   cookie_defini=bool(db.reglage("marmiton_cookie")),
                   derniere=int(db.reglage("marmiton_derniere_synchro", "0") or 0),
                   etat=marmiton.ETAT)


@bp.post("/api/recettes/marmiton")
def marmiton_reglages():
    d = request.get_json(force=True) or {}
    if "carnet_url" in d:
        db.definir_reglage("marmiton_carnet_url", d["carnet_url"].strip())
    if d.get("cookie"):
        db.definir_reglage("marmiton_cookie", d["cookie"].strip())
    return marmiton_etat()


@bp.post("/api/recettes/marmiton/sync")
def marmiton_sync():
    try:
        return jsonify(ok=True, etat=marmiton.lancer())
    except Exception as exc:
        return _err(exc)


def init(app):
    from . import organisation, en_ligne   # noqa: F401  (planning, courses, cuisine, drive, envies)
    db.conn()
    app.register_blueprint(bp)
    marmiton.boucle_auto()
    en_ligne.achats.boucle_auto()


# Cache des vignettes web : recalage et rangement au démarrage
threading.Thread(target=recherche_web.demarrage, daemon=True).start()
