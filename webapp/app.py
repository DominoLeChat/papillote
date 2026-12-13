#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Serveur d'impression thermique v3 : studio de dithering, galerie,
impression bit-perfect et plugins de tickets. PDF = CUPS/AirPrint uniquement."""
from __future__ import annotations
import io, os, re, json, time, uuid, subprocess
from pathlib import Path
from flask import Flask, request, render_template, jsonify, send_from_directory
from PIL import Image, ImageOps
import threading, queue as qmod
import dither, tickets
from plugins import charger_plugins
import recettes

app = Flask(__name__)
app.json.ensure_ascii = False
PLUGINS = charger_plugins()
recettes.init(app)

DATA = Path(os.environ.get("DATA_DIR", "/data"))
GALERIE = DATA / "galerie"
GALERIE.mkdir(parents=True, exist_ok=True)

ZEBRA = {"queue": "zebra", "width": 800, "height": 1200}
EPSON = {"width": 512}
Z_SPEED   = int(os.environ.get("ZEBRA_SPEED", "1"))
Z_DENSITY = int(os.environ.get("ZEBRA_DENSITY", "10"))

# ============================================================ IMPRESSION
def png_to_epl2(img: Image.Image) -> bytes:
    if img.size != (ZEBRA["width"], ZEBRA["height"]):
        raise ValueError(f"Zebra attend 800x1200, reçu {img.width}x{img.height}")
    data = img.convert("1").tobytes()
    head = (f"\r\nN\r\nq{ZEBRA['width']}\r\nQ{ZEBRA['height']},24\r\n"
            f"S{Z_SPEED}\r\nD{Z_DENSITY}\r\n").encode()
    gw = f"GW0,0,{ZEBRA['width']//8},{ZEBRA['height']},".encode()
    return head + gw + data + b"\r\nP1\r\n"

def png_to_escpos(img: Image.Image) -> bytes:
    if img.width != EPSON["width"]:
        raise ValueError(f"Epson attend 512 px de large, reçu {img.width}")
    return (tickets.INIT + tickets._raster(img.convert("L")) + tickets.FEED_CUT)

def rotation_auto(img: Image.Image, cible: str) -> Image.Image:
    """Rotation 90° sans perte (transposition pure) si format paysage."""
    if cible == "zebra" and (img.width, img.height) == (1200, 800):
        return img.transpose(Image.Transpose.ROTATE_270)
    if cible == "epson" and img.width != 512 and img.height == 512:
        return img.transpose(Image.Transpose.ROTATE_270)
    return img

def choisir_imprimante(img: Image.Image) -> str:
    dims = (img.width, img.height)
    if dims in [(800, 1200), (1200, 800)]: return "zebra"
    if 512 in dims: return "epson"
    dpi = (img.info.get("dpi") or (0, 0))[0]
    if abs(dpi - 203) <= 5: return "zebra"
    if abs(dpi - 180) <= 5: return "epson"
    raise ValueError(f"Routage impossible : {img.width}x{img.height}px / {dpi}dpi")

def envoyer_zebra(data: bytes, titre: str) -> str:
    r = subprocess.run(["lp", "-d", "zebra", "-t", titre, "-o", "raw"],
                       input=data, capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip())
    m = re.search(r"request id is (\S+)", r.stdout.decode())
    return m.group(1) if m else "job envoyé"

def imprimer_png(img: Image.Image, nom: str, force: str = "auto") -> dict:
    cible = force if force in ("zebra", "epson") else choisir_imprimante(img)
    img = rotation_auto(img, cible)
    if cible == "zebra":
        job = envoyer_zebra(png_to_epl2(img), nom)
    else:
        tickets.envoyer_serie(png_to_escpos(img))
        job = "envoyé en direct (série)"
    return {"printer": cible, "job": job}

# ============================================================ GALERIE
def _meta_path(iid): return GALERIE / f"{iid}.json"

def creer_item(nom, original: bytes, ext, dithered: Image.Image, params) -> dict:
    iid = f"{int(time.time())}_{uuid.uuid4().hex[:6]}"
    (GALERIE / f"{iid}_orig{ext}").write_bytes(original)
    dpi = dithered.info.get("dpi", (203, 203))
    dithered.save(GALERIE / f"{iid}_dith.png", dpi=dpi, optimize=True)
    meta = {"id": iid, "name": nom, "date": time.strftime("%d/%m/%Y %H:%M"),
            "printer": params.printer, "w": dithered.width, "h": dithered.height,
            "params": dither.params_dict(params), "ext": ext}
    _meta_path(iid).write_text(json.dumps(meta, ensure_ascii=False))
    return meta

# ============================================================ ROUTES
@app.route("/")
def index(): return render_template("index.html")

@app.route("/api/dither", methods=["POST"])
def api_dither():
    f = request.files.get("file")
    if not f: return jsonify(ok=False, error="Aucun fichier reçu"), 400
    ext = Path(f.filename).suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        return jsonify(ok=False, error="Formats : JPG, PNG, WebP"), 415
    printer = request.form.get("printer", "zebra")
    p = dither.DitherParams.depuis_form(request.form, dither.PROFILS[printer])
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"status": "queued", "stage": "En file d'attente",
                 "progress": 0.0, "name": f.filename}
    FILE.put((jid, f.read(), ext, f.filename, p))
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
    ids = (request.get_json(silent=True) or {}).get("ids", [])
    resultats = []
    for iid in ids:
        try:
            img = Image.open(GALERIE / f"{iid}_dith.png"); img.load()
            r = imprimer_png(img, iid)
            resultats.append({"id": iid, "ok": True, **r})
        except Exception as exc:
            resultats.append({"id": iid, "ok": False, "error": str(exc)})
    return jsonify(ok=all(r["ok"] for r in resultats), resultats=resultats)

@app.route("/api/gallery")
def api_gallery():
    items = [json.loads(m.read_text()) for m in GALERIE.glob("*.json")]
    return jsonify(items=sorted(items, key=lambda i: i["id"], reverse=True))

@app.route("/gallery/<path:fichier>")
def servir(fichier):
    return send_from_directory(GALERIE, fichier)

@app.route("/api/item/<iid>/print", methods=["POST"])
def api_print_item(iid):
    try:
        img = Image.open(GALERIE / f"{iid}_dith.png"); img.load()
        return jsonify(ok=True, **imprimer_png(img, iid))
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
    return jsonify(plugins=[p["meta"] for p in PLUGINS.values()])

@app.route("/api/plugins/<pid>/print", methods=["POST"])
def api_plugin_print(pid):
    if pid not in PLUGINS:
        return jsonify(ok=False, error=f"Plugin inconnu : {pid}"), 404
    try:
        flux = PLUGINS[pid]["build"](request.get_json(silent=True) or {})
        tickets.envoyer_serie(flux)
        return jsonify(ok=True)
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
        jid, brut, ext, nom, p = FILE.get()
        j = JOBS[jid]
        j.update(status="processing", stage="Démarrage", progress=0.0)
        try:
            img = Image.open(io.BytesIO(brut)); img.load()
            res = dither.process(img, p,
                    cb=lambda s, f: j.update(stage=s, progress=round(f, 3)))
            meta = creer_item(nom, brut, ext, res, p)
            j.update(status="done", item=meta, progress=1.0)
        except Exception as exc:
            j.update(status="error", error=str(exc))
        finally:
            FILE.task_done()

threading.Thread(target=_worker, daemon=True).start()


# --- Tickets HA (inchangés) ---------------------------------------------------
@app.route("/ticket/log", methods=["POST"])
def route_ticket_log():
    d = request.get_json(force=True, silent=True) or {}
    try:
        tickets.ticket_log(titre=d.get("title", "LOG"), texte=d.get("text", ""))
        return jsonify(ok=True)
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 500

@app.route("/ticket/wifi", methods=["POST"])
def route_ticket_wifi():
    d = request.get_json(force=True, silent=True) or {}
    try:
        tickets.ticket_wifi(ssid=d.get("ssid", ""), voucher=d.get("voucher", ""),
                            password=d.get("password", ""),
                            validite=d.get("validite", ""), note=d.get("note", ""))
        return jsonify(ok=True)
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 500

if __name__ == "__main__":
    from waitress import serve
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)),
          threads=4, channel_timeout=300)   # dithering long -> timeout généreux
