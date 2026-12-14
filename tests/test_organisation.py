"""Planning des repas, liste de courses, mode cuisine."""
from recettes import db, courses, planning


def test_analyse_et_rayons():
    a = courses.analyser("2 c. à soupe d'huile d'olive")
    assert a["nom"] == "huile d'olive" and a["unite"] == "c. à soupe" and a["qte"] == 2
    a = courses.analyser("1,5 kg de boeuf haché")
    assert (a["nom"], a["qte"], a["unite"]) == ("boeuf haché", 1500, "g")
    assert courses.analyser("½ gousse d'ail")["qte"] == 0.5
    assert courses.rayon("pommes de terre") == "Fruits et légumes"
    assert courses.rayon("lait de coco") == "Épicerie"
    assert courses.rayon("bouillon de volaille") == "Épicerie"
    assert courses.rayon("crème fraîche") == "Crèmerie et frais"
    assert courses.rayon("truc inconnu") == "Autres"


def test_cumul_des_quantites():
    courses.supprimer(tout=True)
    courses.ajouter("200 g de farine")
    courses.ajouter("0,3 kg de Farine")
    courses.ajouter("50 cl de lait")
    courses.ajouter("50 cl de lait")
    courses.ajouter("Eau")                         # ignorée
    l = {i["texte"]: i for i in courses.lister()}
    assert l["Farine"]["quantite"] == "500 g" and l["Lait"]["quantite"] == "1 l"
    assert "Eau" not in l
    courses.modifier(l["Farine"]["id"], {"coche": True})
    courses.ajouter("100 g de farine")             # un article coché n'est pas complété
    assert len([i for i in courses.lister() if i["cle"] == "farine"]) == 2
    courses.supprimer(coches=True)
    assert len(courses.lister()) == 2


def test_planning_vers_courses_et_impression(monkeypatch):
    from app import app
    import imprimantes as I
    courses.supprimer(tout=True)
    r = db.ajouter({"titre": "Crêpes", "portions": 4, "url": "https://x/crepes",
                    "ingredients": ["250 g de farine", "4 œufs", "50 cl de lait", "sel, poivre"]})
    c = app.test_client()
    j = c.post("/api/planning", json={"jour": "2026-12-14", "moment": "soir", "recette_id": r["id"],
                                       "portions": 8}).json
    assert j["ok"] and j["repas"]["texte"] == "Crêpes"
    c.post("/api/planning", json={"jour": "2026-12-15", "moment": "midi", "texte": "Restes"})
    sem = c.get("/api/planning?debut=2026-12-14").json["repas"]
    assert [x["titre"] for x in sem] == ["Crêpes", "Restes"]
    assert c.post("/api/planning/courses", json={"debut": "2026-12-14"}).json["recettes"] == 1
    arts = {a["texte"]: a for a in c.get("/api/courses").json["articles"]}
    assert arts["Farine"]["quantite"] == "500 g" and arts["Œufs"]["quantite"] == "8"
    assert {"Sel", "Poivre"} <= set(arts)
    # Impression sur ticket
    I.enregistrer({"imprimantes": [{"nom": "Epson", "modele": "escpos-80", "uri": "socket://x:9100"}]})
    envois = []
    monkeypatch.setattr(I, "envoyer", lambda p, data, titre="": envois.append(data) or "ok")
    assert c.post("/api/courses/imprimer", json={}).json["ok"]
    assert c.post("/api/planning/imprimer", json={"debut": "2026-12-14"}).json["ok"]
    assert b"FARINE" not in envois[0] and b"Farine" in envois[0] and b"Cr" in envois[1]
    assert c.get("/api/courses.pdf").data.startswith(b"%PDF")
    assert c.get("/api/planning/menu.pdf?debut=2026-12-14").data.startswith(b"%PDF")
    # Mode cuisine
    assert c.post(f"/api/recettes/{r['id']}/cuisinee").json["recette"]["cuisinee"] == 1
    # Une recette supprimée reste lisible dans le planning
    db.supprimer(r["id"])
    assert c.get("/api/planning?debut=2026-12-14").json["repas"][0]["titre"] == "Crêpes"
    for x in planning.lister("2026-12-14"):
        planning.supprimer(x["id"])
    courses.supprimer(tout=True)
    I.enregistrer({"imprimantes": []})
