# -*- coding: utf-8 -*-
"""Impressions programmées : météo du matin, blague du goûter, menu du jour,
liste de courses du samedi… Chaque programme a des jours, une heure et une
imprimante ; une boucle vérifie toutes les 20 secondes dans le fuseau des
Réglages. Les programmes vivent dans config.json (clé « programmes »)."""
from __future__ import annotations
import datetime as dt, json, logging, os, threading, time, uuid
from pathlib import Path

import imprimantes

log = logging.getLogger("programmes")
ETAT = Path(os.environ.get("DATA_DIR", "/data")) / "programmes-etat.json"
_VERROU = threading.Lock()

# quoi -> (libellé, accepte une imprimante classique ?)
TYPES = {
    "meteo": ("🌤 Météo du jour", False),
    "blague": ("😂 Blague du jour", False),
    "citation": ("💬 Citation", False),
    "comic": ("😄 Comic strip", False),
    "menu_jour": ("🍽 Menu du jour (planning)", True),
    "menu_semaine": ("📅 Menu de la semaine", True),
    "courses": ("🛒 Liste de courses", True),
}


def maintenant() -> dt.datetime:
    from zoneinfo import ZoneInfo
    try:
        return dt.datetime.now(ZoneInfo(imprimantes.charger().get("fuseau") or "Europe/Paris"))
    except Exception:
        return dt.datetime.now()


def normaliser(p: dict) -> dict:
    heure = str(p.get("heure") or "07:30")
    try:
        h, m = (int(x) for x in heure.split(":")[:2])
        heure = f"{max(0, min(23, h)):02d}:{max(0, min(59, m)):02d}"
    except ValueError:
        heure = "07:30"
    quoi = p.get("quoi") if p.get("quoi") in TYPES else "meteo"
    jours = sorted({int(j) for j in (p.get("jours") if p.get("jours") is not None else range(7))
                    if str(j).isdigit() and 0 <= int(j) <= 6})
    params = {k: str(v)[:80] for k, v in (p.get("params") or {}).items() if isinstance(k, str)}
    return {"id": str(p.get("id") or uuid.uuid4().hex[:8])[:16], "quoi": quoi, "heure": heure,
            "jours": jours, "imprimante": str(p.get("imprimante") or ""), "actif": bool(p.get("actif", True)),
            "params": params}


def lister() -> list[dict]:
    return [normaliser(p) for p in imprimantes.charger().get("programmes", [])]


def enregistrer(liste: list[dict]) -> list[dict]:
    c = imprimantes.charger()
    c["programmes"] = [normaliser(p) for p in liste][:50]
    imprimantes.enregistrer(c)
    return c["programmes"]


def etat() -> dict:
    try:
        return json.loads(ETAT.read_text())
    except (OSError, ValueError):
        return {}


def _noter(pid: str, **kw) -> None:
    e = etat()
    e[pid] = {**e.get(pid, {}), **kw}
    try:
        ETAT.write_text(json.dumps(e, ensure_ascii=False))
    except OSError:
        pass


# ════════════════════════════════════════════════════════════ exécution
def executer(p: dict, plugins: dict | None = None) -> str:
    """Imprime un programme maintenant. Renvoie un message (ou lève une erreur)."""
    import tickets
    from recettes import impression, planning, courses
    import documents
    quoi = p["quoi"]
    with _VERROU:
        if quoi in ("menu_jour", "menu_semaine", "courses"):
            auj = maintenant().date()
            if quoi == "courses":
                rayons = courses.par_rayon()
                if not rayons:
                    return "liste vide : rien imprimé"
                imp = impression.imprimer_document(impression.blocs_courses(rayons),
                                                   lambda f: documents.courses(rayons, format_=f),
                                                   "Liste de courses", p["imprimante"])
            else:
                debut = auj if quoi == "menu_jour" else planning.lundi(auj)
                jours = 1 if quoi == "menu_jour" else 7
                m = planning.menu(debut.isoformat(), jours)
                if not any(r for _, r in m):
                    return "rien de prévu : rien imprimé"
                titre = ("Menu du " + planning.nom_jour(debut, mois=True).lower() if jours == 1
                         else "Menu de la semaine")
                imp = impression.imprimer_document(impression.blocs_menu(m, titre),
                                                   lambda f: documents.menu(m, titre, f), titre, p["imprimante"])
            return f"imprimé sur {imp['nom']}"
        # Petits tickets (plugins) : imprimante à tickets uniquement
        if plugins is None:
            from plugins import charger_plugins
            plugins = charger_plugins()
        if quoi not in plugins:
            raise ValueError(f"Ticket inconnu : {quoi}")
        imp = imprimantes.obtenir(p["imprimante"]) if p["imprimante"] else None
        if not imp or imp["role"] != "ticket":
            imp = imprimantes.par_role("ticket")
        if not imp:
            raise RuntimeError("Aucune imprimante à tickets")
        params = dict(p["params"])
        if quoi == "meteo" and not params.get("ville"):
            params["ville"] = imprimantes.charger().get("meteo_ville") or "Paris"
        tickets.configurer(imp)
        try:
            flux = plugins[quoi]["build"](params)
            imprimantes.envoyer(imp, flux, TYPES[quoi][0])
        finally:
            tickets.configurer(imprimantes.par_role("ticket"))
        return f"imprimé sur {imp['nom']}"


def lancer(p: dict, plugins: dict | None = None) -> dict:
    quand = int(time.time())
    try:
        msg = executer(p, plugins)
        _noter(p["id"], quand=quand, ok=True, message=msg)
        return {"ok": True, "message": msg}
    except Exception as exc:
        log.warning("Programme %s (%s) : %s", p["id"], p["quoi"], exc)
        _noter(p["id"], quand=quand, ok=False, message=str(exc))
        return {"ok": False, "message": str(exc)}


def a_lancer(maint: dt.datetime, programmes: list[dict], deja: dict) -> list[dict]:
    """Programmes dont l'heure est venue (minute courante, pas encore faits)."""
    cle_min = maint.strftime("%Y-%m-%d %H:%M")
    out = []
    for p in programmes:
        if not p["actif"] or maint.weekday() not in p["jours"]:
            continue
        if p["heure"] == maint.strftime("%H:%M") and deja.get(p["id"]) != cle_min:
            out.append(p)
    return out


def boucle(plugins: dict) -> None:
    deja = {pid: e.get("minute") for pid, e in etat().items()}
    while True:
        try:
            maint = maintenant()
            for p in a_lancer(maint, lister(), deja):
                cle_min = maint.strftime("%Y-%m-%d %H:%M")
                deja[p["id"]] = cle_min
                _noter(p["id"], minute=cle_min)
                threading.Thread(target=lancer, args=(p, plugins), daemon=True).start()
        except Exception as exc:                  # la boucle ne doit jamais mourir
            log.error("Boucle des programmes : %s", exc)
        time.sleep(20)
