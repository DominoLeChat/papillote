#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Papillote : gestionnaire de recettes, avec en option l'impression sur
imprimante classique ou thermique, les photos tramées et les mini-jeux."""
from __future__ import annotations
import io, os, re, json, time, uuid, subprocess
from urllib.parse import quote
from pathlib import Path
from flask import (Flask, request, render_template, jsonify, send_from_directory,
                   redirect, g, make_response)
from werkzeug.middleware.proxy_fix import ProxyFix
from PIL import Image, ImageOps
import threading, queue as qmod
import dither, tickets, imprimantes, comptes, majs, programmes
from plugins import charger_plugins
import recettes

app = Flask(__name__)
app.json.ensure_ascii = False
# Derrière un reverse proxy (Cloudflare Tunnel, Caddy…) : on lit le schéma
# (https), l'hôte et l'adresse du visiteur transmis par le proxy.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
PLUGINS = charger_plugins()
recettes.init(app)
tickets.configurer(imprimantes.par_role("ticket"))
if os.environ.get("PAPILLOTE_CUPS", "1") == "1":
    threading.Thread(target=imprimantes.appliquer_cups, daemon=True).start()

DATA = Path(os.environ.get("DATA_DIR", "/data"))
GALERIE = DATA / "galerie"
GALERIE.mkdir(parents=True, exist_ok=True)

# ============================================================ IMPRESSION
def cible_image(img: Image.Image, force: str = "auto") -> dict:
    """Imprimante pour une image : choix explicite, sinon format le plus proche."""
    if force and force != "auto":
        p = imprimantes.obtenir(force) or imprimantes.par_role(
            {"zebra": "etiquette", "epson": "ticket"}.get(force, force))
        if p:
            return p
    imps = imprimantes.liste()
    if not imps:
        raise ValueError("Aucune imprimante : ajoutez-en une dans ⚙️ Réglages")
    def ecart(p):
        w, h = imprimantes.dimensions(p)
        if p["role"] == "ticket":
            return 0 if img.width == w else abs(img.width - w) + 10_000
        return min(abs(img.width - w) + abs(img.height - h), abs(img.width - h) + abs(img.height - w))
    return min(imps, key=ecart)


def rotation_auto(img: Image.Image, p: dict) -> Image.Image:
    """Rotation 90° sans perte si l'image est en paysage et le support en portrait."""
    w, h = imprimantes.dimensions(p)
    if p["role"] == "etiquette" and img.width > img.height and w < h:
        return img.transpose(Image.Transpose.ROTATE_270)
    if p["role"] == "ticket" and img.width > w and img.height <= w:
        return img.transpose(Image.Transpose.ROTATE_270)
    return img


def imprimer_png(img: Image.Image, nom: str, force: str = "auto") -> dict:
    p = cible_image(img, force)
    job = imprimantes.imprimer_image(p, rotation_auto(img, p), nom)
    return {"printer": p["id"], "job": job}

# ============================================================ GALERIE
# Un élément = une photo et une version tramée par imprimante :
#   {id, name, date, ext, params, versions: [{printer, fichier, w, h}]}
# Les anciens éléments (une seule version « {id}_dith.png ») sont lus tels quels.
def _meta_path(iid): return GALERIE / f"{iid}.json"

def lire_item(iid) -> dict:
    m = json.loads(_meta_path(iid).read_text())
    if "versions" not in m:
        m["versions"] = [{"printer": m.get("printer", "auto"), "fichier": f"{iid}_dith.png",
                          "w": m.get("w"), "h": m.get("h")}]
    return m

def version(item: dict, printer: str = "") -> dict:
    """Version pour une imprimante (sinon la première)."""
    vs = item["versions"]
    p = imprimantes.obtenir(printer) if printer else None
    if p and p["role"] == "page":                    # imprimante classique : la photo d'origine
        return {"printer": printer, "fichier": f"{item['id']}_orig{item.get('ext', '.jpg')}"}
    if printer and printer != "auto":
        v = next((v for v in vs if v["printer"] == printer), None)
        if not v and len(vs) == 1 and vs[0]["fichier"].endswith("_dith.png"):
            return dict(vs[0], printer=printer)      # ancien élément : tel quel
        if not v:
            nom = (imprimantes.obtenir(printer) or {}).get("nom", printer)
            raise ValueError(f"Pas de version pour {nom} : ré-importez la photo "
                             "pour la générer")
        return v
    return vs[0]

def imprimer_item(iid: str, printer: str = "") -> dict:
    v = version(lire_item(iid), printer)
    img = Image.open(GALERIE / v["fichier"]); img.load()
    return imprimer_png(img, iid, v["printer"])

def creer_item(nom, original: bytes, ext, rendus: dict, params) -> dict:
    iid = f"{int(time.time())}_{uuid.uuid4().hex[:6]}"
    (GALERIE / f"{iid}_orig{ext}").write_bytes(original)
    versions = []
    for pid, img in rendus.items():
        fichier = f"{iid}_dith_{pid}.png"
        img.save(GALERIE / fichier, dpi=img.info.get("dpi", (203, 203)), optimize=True)
        versions.append({"printer": pid, "fichier": fichier, "w": img.width, "h": img.height})
    p = dither.params_dict(params); p.pop("printer", None)
    meta = {"id": iid, "name": nom, "date": time.strftime("%d/%m/%Y %H:%M"),
            "params": p, "ext": ext, "versions": versions}
    _meta_path(iid).write_text(json.dumps(meta, ensure_ascii=False))
    return meta

# ============================================================ ROUTES
# ============================================================ CONNEXION
PUBLIC = ("/connexion", "/api/connexion", "/api/premier-compte", "/api/sante", "/static/")
ADMIN = ("/api/reglages", "/api/comptes", "/api/majs")


def _ip() -> str:
    return request.headers.get("CF-Connecting-IP") or request.remote_addr or "?"


def _ip_locale() -> bool:
    """Visiteur du réseau local ? (le premier compte ne se crée que depuis chez soi)"""
    import ipaddress
    try:
        a = ipaddress.ip_address(_ip())
        return a.is_private or a.is_loopback or a.is_link_local
    except ValueError:
        return False


def _meme_site() -> bool:
    """Refuse les requêtes d'écriture venues d'un autre site (CSRF)."""
    sfs = request.headers.get("Sec-Fetch-Site")
    if sfs:
        return sfs in ("same-origin", "none")
    origine = request.headers.get("Origin")
    if not origine:
        return True
    from urllib.parse import urlparse
    return urlparse(origine).netloc in {request.host, request.headers.get("X-Forwarded-Host", "")}


@app.before_request
def controle_acces():
    g.user, g.jeton = None, request.cookies.get(comptes.COOKIE)
    if not comptes.actif():
        g.user = {"id": 0, "nom": "local", "admin": True}
        return None
    if request.method not in ("GET", "HEAD", "OPTIONS") and not _meme_site():
        return jsonify(ok=False, error="Requête refusée (autre site)"), 403
    g.user = comptes.session(g.jeton)
    if request.path.startswith(PUBLIC):
        return None
    if not g.user:
        if request.path.startswith("/api/") or request.method != "GET":
            return jsonify(ok=False, error="Connexion requise", connexion=True), 401
        suite = request.full_path.rstrip("?")
        return redirect("/connexion" + ("" if suite == "/" else "?suite=" + quote(suite)))
    if request.path.startswith(ADMIN) and not g.user["admin"] and not (
            request.path == "/api/reglages" and request.method == "GET"):
        return jsonify(ok=False, error="Réservé aux administrateurs"), 403
    return None


@app.after_request
def entetes_securite(r):
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("Referrer-Policy", "same-origin")
    if request.path.startswith("/api/"):
        r.headers.setdefault("Cache-Control", "no-store")
    return r


def _suite_sure(s: str | None) -> str:
    return s if s and s.startswith("/") and not s.startswith("//") and "\\" not in s else "/"


def _avec_cookie(rep, jeton: str):
    rep.set_cookie(comptes.COOKIE, jeton, max_age=comptes.DUREE_SESSION, httponly=True,
                   secure=request.is_secure, samesite="Lax", path="/")
    return rep


@app.get("/api/sante")
def api_sante():
    """Pour le HEALTHCHECK Docker : ne dévoile rien."""
    return jsonify(ok=True)


@app.get("/connexion")
def page_connexion():
    if g.user and comptes.actif():
        return redirect(_suite_sure(request.args.get("suite")))
    return render_template("connexion.html", premier=comptes.aucun_compte(), local=_ip_locale())


@app.post("/api/connexion")
def api_connexion():
    d = request.get_json(silent=True) or {}
    try:
        u = comptes.authentifier(d.get("nom", ""), d.get("mdp", ""), _ip())
    except comptes.ErreurCompte as exc:
        return jsonify(ok=False, error=str(exc)), 401
    jeton = comptes.ouvrir_session(u["id"], request.headers.get("User-Agent", ""), _ip())
    return _avec_cookie(jsonify(ok=True, user=u, suite=_suite_sure(d.get("suite"))), jeton)


@app.post("/api/premier-compte")
def api_premier_compte():
    d = request.get_json(silent=True) or {}
    if not _ip_locale():
        return jsonify(ok=False, error="Créez le premier compte depuis votre réseau local"), 403
    try:
        u = comptes.creer_premier_admin(d.get("nom", ""), d.get("mdp", ""))
    except comptes.ErreurCompte as exc:
        return jsonify(ok=False, error=str(exc)), 400
    jeton = comptes.ouvrir_session(u["id"], request.headers.get("User-Agent", ""), _ip())
    return _avec_cookie(jsonify(ok=True, user=u, suite="/"), jeton)


@app.post("/api/deconnexion")
def api_deconnexion():
    comptes.fermer_session(g.jeton)
    rep = jsonify(ok=True)
    rep.delete_cookie(comptes.COOKIE, path="/")
    return rep


def _erreur_compte(f):
    from functools import wraps
    @wraps(f)
    def w(*a, **k):
        try:
            return f(*a, **k)
        except comptes.ErreurCompte as exc:
            return jsonify(ok=False, error=str(exc)), 400
    return w


@app.get("/api/moi")
def api_moi():
    u = g.user
    return jsonify(ok=True, user=u, auth=comptes.actif(),
                   sessions=comptes.sessions_de(u["id"], g.jeton) if u["id"] else [])


@app.post("/api/moi/mdp")
@_erreur_compte
def api_moi_mdp():
    d = request.get_json(silent=True) or {}
    comptes.changer_mdp(g.user["id"], d.get("ancien", ""), d.get("nouveau", ""))
    jeton = comptes.ouvrir_session(g.user["id"], request.headers.get("User-Agent", ""), _ip())
    return _avec_cookie(jsonify(ok=True), jeton)


@app.post("/api/moi/deconnecter-autres")
def api_moi_autres():
    return jsonify(ok=True, n=comptes.fermer_autres_sessions(g.user["id"], g.jeton))


@app.get("/api/comptes")
def api_comptes():
    return jsonify(ok=True, comptes=comptes.liste())


@app.post("/api/comptes")
@_erreur_compte
def api_comptes_creer():
    d = request.get_json(silent=True) or {}
    return jsonify(ok=True, compte=comptes.creer(d.get("nom", ""), d.get("mdp", ""), bool(d.get("admin"))))


@app.patch("/api/comptes/<int:uid>")
@_erreur_compte
def api_comptes_modifier(uid):
    d = request.get_json(silent=True) or {}
    if uid == g.user["id"] and d.get("admin") is False:
        raise comptes.ErreurCompte("Vous ne pouvez pas retirer vos propres droits")
    return jsonify(ok=True, compte=comptes.modifier(
        uid, admin=d.get("admin"), mdp=d.get("mdp") or None))


@app.delete("/api/comptes/<int:uid>")
@_erreur_compte
def api_comptes_supprimer(uid):
    if uid == g.user["id"]:
        raise comptes.ErreurCompte("Vous ne pouvez pas supprimer votre propre compte")
    comptes.supprimer(uid)
    return jsonify(ok=True)


@app.route("/")
def index(): return render_template("index.html")

@app.route("/api/dither", methods=["POST"])
def api_dither():
    f = request.files.get("file")
    if not f: return jsonify(ok=False, error="Aucun fichier reçu"), 400
    ext = Path(f.filename).suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        return jsonify(ok=False, error="Formats : JPG, PNG, WebP"), 415
    # Une version par imprimante configurée (ou seulement celles demandées)
    voulues = [x for x in request.form.get("printers", "").split(",") if x]
    cibles = [i["id"] for i in imprimantes.liste()
              if i["role"] != "page" and (not voulues or i["id"] in voulues)]
    if not cibles:
        return jsonify(ok=False, error="Aucune imprimante thermique : ajoutez-en une dans ⚙️ Réglages"), 400
    try:
        p = dither.DitherParams.depuis_form(request.form)
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"status": "queued", "stage": "En file d'attente",
                 "progress": 0.0, "name": f.filename}
    FILE.put((jid, f.read(), ext, f.filename, p, cibles))
    return jsonify(ok=True, job=jid)

@app.route("/api/job/<jid>")
def api_job(jid):
    j = JOBS.get(jid)
    if not j: return jsonify(ok=False, error="Job inconnu"), 404
    if j["status"] == "queued":     # position dans la file
        j = dict(j, stage=f"En file d'attente ({FILE.qsize()} avant)")
    return jsonify(ok=True, **j)

# --- Impression par lot (galerie multi-sélection + "tout imprimer") ----------
@app.route("/api/print-batch", methods=["POST"])
def api_print_batch():
    d = request.get_json(silent=True) or {}
    resultats = []
    for iid in d.get("ids", []):
        try:
            resultats.append({"id": iid, "ok": True, **imprimer_item(iid, d.get("printer", ""))})
        except Exception as exc:
            resultats.append({"id": iid, "ok": False, "error": str(exc)})
    return jsonify(ok=all(r["ok"] for r in resultats), resultats=resultats)

@app.route("/api/gallery")
def api_gallery():
    items = [lire_item(m.stem) for m in GALERIE.glob("*.json")]
    return jsonify(items=sorted(items, key=lambda i: i["id"], reverse=True))

@app.route("/gallery/<path:fichier>")
def servir(fichier):
    return send_from_directory(GALERIE, fichier)

@app.route("/api/item/<iid>/print", methods=["POST"])
def api_print_item(iid):
    if not re.fullmatch(r"[0-9]+_[0-9a-f]{6}", iid):
        return jsonify(ok=False, error="id invalide"), 400
    printer = (request.get_json(silent=True) or {}).get("printer", "")
    try:
        return jsonify(ok=True, **imprimer_item(iid, printer))
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 422

@app.route("/api/item/<iid>", methods=["DELETE"])
def api_delete(iid):
    if not re.fullmatch(r"[0-9]+_[0-9a-f]{6}", iid):
        return jsonify(ok=False, error="id invalide"), 400
    n = 0
    for f in GALERIE.glob(f"{iid}*"):
        f.unlink(); n += 1
    return jsonify(ok=True, supprimes=n)

# --- Impression directe d'un PNG déjà tramé (bit-perfect, sans galerie) -----
@app.route("/print", methods=["POST"])
def api_print_direct():
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith(".png"):
        return jsonify(ok=False, error="PNG 1-bit uniquement (PDF -> AirPrint)"), 415
    try:
        img = Image.open(io.BytesIO(f.read())); img.load()
        r = imprimer_png(img, f.filename, request.form.get("printer", "auto"))
        return jsonify(ok=True, mode="bit-perfect", **r)
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 422

# --- Plugins de tickets -------------------------------------------------------
@app.route("/api/plugins")
def api_plugins():
    conf = imprimantes.charger()
    metas = []
    for p in PLUGINS.values():
        m = json.loads(json.dumps(p["meta"]))
        m.setdefault("categorie", "quotidien")
        if m["categorie"] == "jeu" and not conf["modules"]["jeux"]:
            continue                           # mini-jeux : module facultatif
        for pa in m.get("params", []):
            if m["id"] == "meteo" and pa["id"] == "ville":
                pa["default"] = conf.get("meteo_ville") or pa.get("default", "")
        metas.append(m)
    return jsonify(plugins=metas)

@app.route("/api/plugins/<pid>/print", methods=["POST"])
def api_plugin_print(pid):
    if pid not in PLUGINS:
        return jsonify(ok=False, error=f"Plugin inconnu : {pid}"), 404
    try:
        tickets.imprimante()                    # format du rouleau avant le rendu
        flux = PLUGINS[pid]["build"](request.get_json(silent=True) or {})
        tickets.envoyer(flux, PLUGINS[pid]["meta"]["name"])
        return jsonify(ok=True)
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 500

# --- Impressions programmées --------------------------------------------------
@app.get("/api/programmes")
def api_programmes():
    conf = imprimantes.charger()
    types = {k: {"nom": n, "page": pg} for k, (n, pg) in programmes.TYPES.items()
             if k in PLUGINS or k in ("menu_jour", "menu_semaine", "courses")}
    return jsonify(ok=True, programmes=programmes.lister(), etat=programmes.etat(), types=types,
                   fuseau=conf.get("fuseau"), maintenant=programmes.maintenant().strftime("%H:%M"))

@app.post("/api/programmes")
def api_programmes_enregistrer():
    d = request.get_json(force=True) or {}
    return jsonify(ok=True, programmes=programmes.enregistrer(d.get("programmes", [])))

@app.post("/api/programmes/<pid>/essayer")
def api_programme_essayer(pid):
    p = next((x for x in programmes.lister() if x["id"] == pid), None)
    if not p:
        return jsonify(ok=False, error="Programme introuvable"), 404
    r = programmes.lancer(p, PLUGINS)
    return (jsonify(ok=True, message=r["message"]) if r["ok"]
            else (jsonify(ok=False, error=r["message"]), 500))

threading.Thread(target=programmes.boucle, args=(PLUGINS,), daemon=True).start()

# --- Réglages : imprimantes, AirPrint, préférences ---------------------------
@app.get("/api/reglages")
def api_reglages():
    c = imprimantes.charger()
    for p in c["imprimantes"]:
        p["resume"] = imprimantes.resume(p)
        p["dimensions"] = imprimantes.dimensions(p)
    return jsonify(ok=True, config=c, modeles=imprimantes.MODELES,
                   langages=imprimantes.LANGAGES, codepages=list(imprimantes.CODEPAGES))

@app.post("/api/reglages")
def api_reglages_enregistrer():
    d = request.get_json(force=True) or {}
    c = imprimantes.charger()
    for k in ("imprimantes", "ticket", "etiquette", "page", "meteo_ville",
              "marmiton_sync_heures", "bienvenue", "modules", "cache_vignettes_mo",
              "verifier_majs", "maj_ignoree", "fuseau"):
        if k in d:
            c[k] = d[k]
    c = imprimantes.enregistrer(c)
    tickets.configurer(imprimantes.par_role("ticket"))
    msgs = imprimantes.appliquer_cups()
    if "cache_vignettes_mo" in d:
        from recettes import recherche_web
        threading.Thread(target=recherche_web.ranger, daemon=True).start()
    return jsonify(ok=True, config=c, messages=msgs)

# --- Sauvegarde complète (administrateurs) ------------------------------------
@app.get("/api/reglages/sauvegarde.zip")
def api_sauvegarde():
    """Recettes, photos, planning, courses, comptes et réglages dans un zip.
    Les bases SQLite sont copiées à chaud avec l'API de sauvegarde (cohérentes)."""
    import sqlite3, tempfile, zipfile
    buf = tempfile.SpooledTemporaryFile(max_size=64 << 20)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z, tempfile.TemporaryDirectory() as tmp:
        for nom in ("recettes.db", "comptes.db"):
            src = DATA / nom
            if src.exists():
                dst = Path(tmp) / nom
                with sqlite3.connect(src) as a, sqlite3.connect(dst) as b:
                    a.backup(b)
                z.write(dst, nom)
        for f in ("config.json", "programmes-etat.json"):
            if (DATA / f).exists():
                z.write(DATA / f, f)
        for dossier in ("recettes/img", "galerie"):
            for f in sorted((DATA / dossier).rglob("*")) if (DATA / dossier).exists() else []:
                if f.is_file():
                    z.write(f, str(f.relative_to(DATA)))
    buf.seek(0)
    from flask import send_file
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"papillote-{time.strftime('%Y-%m-%d')}.zip")

# --- Mises à jour (discret : pastille + carte dans Réglages, admins seulement)
@app.get("/api/majs")
def api_majs():
    return jsonify(ok=True, **majs.etat(), ignoree=imprimantes.charger().get("maj_ignoree", ""))

@app.post("/api/majs/verifier")
def api_majs_verifier():
    majs.verifier(forcer=True)
    return jsonify(ok=True, **majs.etat(), ignoree=imprimantes.charger().get("maj_ignoree", ""))

threading.Thread(target=majs.boucle, daemon=True).start()

@app.get("/api/reglages/detecter")
def api_detecter():
    return jsonify(ok=True, trouvees=imprimantes.detecter())

@app.get("/api/reglages/pilotes")
def api_pilotes():
    return jsonify(ok=True, pilotes=imprimantes.pilotes(request.args.get("q", "")))

@app.post("/api/reglages/test/<pid>")
def api_test(pid):
    p = imprimantes.obtenir(pid)
    if not p:
        return jsonify(ok=False, error="Imprimante inconnue"), 404
    try:
        return jsonify(ok=True, job=imprimantes.page_test(p))
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 500

# --- Recherche de villes (autocomplete, geocoding Open-Meteo) ----------------
@app.route("/api/geo")
def api_geo():
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify(resultats=[])
    try:
        import urllib.request, urllib.parse
        url = ("https://geocoding-api.open-meteo.com/v1/search?"
               f"name={urllib.parse.quote(q)}&count=10&language=fr")
        with urllib.request.urlopen(url, timeout=8) as r:
            data = json.load(r)
        resultats = []
        for v in data.get("results", []):
            cp = (v.get("postcodes") or [""])[0]
            region = v.get("admin1", "")
            label = f"{v['name']}" + (f" ({cp})" if cp else "") + \
                    (f" — {region}" if region else "") + f" [{v.get('country_code','')}]"
            resultats.append({"label": label,
                              "value": f"{v['latitude']}|{v['longitude']}|{v['name']}"})
        return jsonify(resultats=resultats)
    except Exception as exc:
        return jsonify(resultats=[], error=str(exc))
# FILE DE JOBS
JOBS: dict = {}    # jid -> {status, stage, progress, item?, error?}
FILE = qmod.Queue()

def _worker():
    """Worker unique : sérialise les entraînements CPU (dithering + IA)."""
    while True:
        jid, brut, ext, nom, p, cibles = FILE.get()
        j = JOBS[jid]
        j.update(status="processing", stage="Démarrage", progress=0.0)
        try:
            img = Image.open(io.BytesIO(brut)); img.load()
            rendus = dither.process_multi(img, p, cibles,
                    cb=lambda s, f: j.update(stage=s, progress=round(f, 3)))
            meta = creer_item(nom, brut, ext, rendus, p)
            j.update(status="done", item=meta, progress=1.0)
        except Exception as exc:
            j.update(status="error", error=str(exc))
        finally:
            FILE.task_done()

threading.Thread(target=_worker, daemon=True).start()


if __name__ == "__main__":
    from waitress import serve
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)),
          threads=4, channel_timeout=300)   # dithering long -> timeout généreux
