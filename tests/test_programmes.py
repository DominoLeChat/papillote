"""Impressions programmées."""
import datetime as dt
import imprimantes as I
import programmes as P


def test_normalisation_et_echeance():
    p = P.normaliser({"quoi": "blague", "heure": "7:5", "jours": [0, 2, "9", "x"]})
    assert p["heure"] == "07:05" and p["jours"] == [0, 2] and p["actif"]
    assert P.normaliser({"quoi": "pirate"})["quoi"] == "meteo"
    lundi = dt.datetime(2026, 12, 14, 7, 5)
    assert P.a_lancer(lundi, [p], {}) == [p]
    assert P.a_lancer(lundi, [p], {p["id"]: "2026-12-14 07:05"}) == []      # déjà fait
    assert P.a_lancer(lundi + dt.timedelta(days=1), [p], {}) == []           # mardi : non
    assert P.a_lancer(lundi.replace(minute=6), [p], {}) == []


def test_api_et_execution(monkeypatch):
    from app import app
    I.enregistrer({"imprimantes": [{"nom": "Epson", "modele": "escpos-80", "uri": "socket://x:9100"}]})
    envois = []
    monkeypatch.setattr(I, "envoyer", lambda p, data, titre="": envois.append((titre, data)) or "ok")
    c = app.test_client()
    j = c.get("/api/programmes").json
    assert {"blague", "menu_jour", "courses"} <= set(j["types"]) and "sudoku" not in j["types"]
    j = c.post("/api/programmes", json={"programmes": [{"quoi": "blague", "heure": "16:30"},
                                                       {"quoi": "courses", "heure": "09:00", "jours": [5]}]}).json
    ids = [p["id"] for p in j["programmes"]]
    assert c.post(f"/api/programmes/{ids[0]}/essayer").json["ok"] and b"Blague" in envois[-1][1]
    from recettes import courses
    courses.supprimer(tout=True)
    r = c.post(f"/api/programmes/{ids[1]}/essayer").json
    assert r["ok"] and "vide" in r["message"]                       # liste vide : rien imprimé
    assert P.etat()[ids[0]]["ok"] is True
    c.post("/api/programmes", json={"programmes": []})
    I.enregistrer({"imprimantes": []})
