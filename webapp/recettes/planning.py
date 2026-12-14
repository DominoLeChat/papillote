# -*- coding: utf-8 -*-
"""Planning des repas : midi et soir, semaine par semaine."""
from __future__ import annotations
import datetime as dt, time

from . import db

MOMENTS = ["midi", "soir"]
JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]


def _date(s: str) -> dt.date:
    return dt.date.fromisoformat(str(s)[:10])


def nom_jour(d: dt.date, mois: bool = False) -> str:
    return f"{JOURS[d.weekday()]} {d.day}" + (f" {MOIS[d.month - 1]}" if mois else "")


def lister(debut: str, jours: int = 7) -> list[dict]:
    d0 = _date(debut)
    d1 = d0 + dt.timedelta(days=max(1, min(62, jours)) - 1)
    rows = db.conn().execute(
        "SELECT p.*, r.titre AS r_titre, r.image AS r_image, r.total_min AS r_total, r.portions AS r_portions, "
        "r.maj_le AS r_maj FROM planning p LEFT JOIN recettes r ON r.id = p.recette_id "
        "WHERE p.jour BETWEEN ? AND ? ORDER BY p.jour, CASE p.moment WHEN 'midi' THEN 0 ELSE 1 END, p.id",
        (d0.isoformat(), d1.isoformat())).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if d["recette_id"] and d["r_titre"] is None:      # recette supprimée : on garde le titre
            d["recette_id"] = None
        d["titre"] = d.pop("r_titre") or d["texte"]
        out.append(d)
    return out


def ajouter(jour: str, moment: str = "soir", recette_id: int | None = None, texte: str = "",
            portions: int = 0) -> dict:
    jour = _date(jour).isoformat()
    moment = moment if moment in MOMENTS else "soir"
    if recette_id:
        r = db.obtenir(int(recette_id))
        if not r:
            raise ValueError("Recette introuvable")
        texte = r["titre"]
        portions = portions or r.get("portions") or 0
    texte = (texte or "").strip()
    if not texte:
        raise ValueError("Choisissez une recette ou écrivez un plat")
    with db._LOCK:
        c = db.conn()
        cur = c.execute("INSERT INTO planning (jour, moment, recette_id, texte, portions, cree_le) "
                        "VALUES (?,?,?,?,?,?)", (jour, moment, recette_id or None, texte[:200],
                                                 int(portions or 0), int(time.time())))
        c.commit()
    return obtenir(cur.lastrowid)


def obtenir(pid: int) -> dict | None:
    r = db.conn().execute("SELECT * FROM planning WHERE id=?", (pid,)).fetchone()
    return dict(r) if r else None


def modifier(pid: int, champs: dict) -> dict | None:
    sets, args = [], []
    if champs.get("jour"):
        sets.append("jour=?"); args.append(_date(champs["jour"]).isoformat())
    if champs.get("moment") in MOMENTS:
        sets.append("moment=?"); args.append(champs["moment"])
    if "portions" in champs:
        sets.append("portions=?"); args.append(max(0, int(champs["portions"] or 0)))
    if champs.get("texte"):
        sets.append("texte=?"); args.append(str(champs["texte"])[:200])
    if sets:
        with db._LOCK:
            c = db.conn()
            c.execute(f"UPDATE planning SET {', '.join(sets)} WHERE id=?", [*args, pid])
            c.commit()
    return obtenir(pid)


def supprimer(pid: int) -> None:
    with db._LOCK:
        c = db.conn()
        c.execute("DELETE FROM planning WHERE id=?", (pid,))
        c.commit()


def vers_courses(debut: str, jours: int = 7) -> dict:
    """Ajoute à la liste de courses les ingrédients des recettes prévues."""
    from . import courses
    n, recettes = 0, 0
    for p in lister(debut, jours):
        if p["recette_id"]:
            r = db.obtenir(p["recette_id"])
            if r:
                n += courses.ajouter_recette(r, p["portions"])
                recettes += 1
    return {"articles": n, "recettes": recettes}


def menu(debut: str, jours: int = 7) -> list[tuple[str, list[tuple[str, str]]]]:
    """[(« Lundi 14 », [(« Midi », « Gratin »)…])…] pour l'impression."""
    d0 = _date(debut)
    items = lister(debut, jours)
    out = []
    for i in range(jours):
        d = (d0 + dt.timedelta(days=i)).isoformat()
        repas = [(p["moment"].capitalize(), p["titre"] + (f" ({p['portions']} pers.)" if p["portions"] else ""))
                 for p in items if p["jour"] == d]
        out.append((nom_jour(d0 + dt.timedelta(days=i)), repas))
    return out


def lundi(d: dt.date | None = None) -> dt.date:
    d = d or dt.date.today()
    return d - dt.timedelta(days=d.weekday())
