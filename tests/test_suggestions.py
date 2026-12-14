"""Suggestions : frigo, goûts, saison, planning automatique."""
import time
from recettes import db, courses, planning, suggestions as S


def _carnet():
    for r in db.chercher(limite=1000):
        db.supprimer(r["id"])
    rs = {}
    for t, ing, extra in [
        ("Gratin dauphinois", ["1 kg de pommes de terre", "50 cl de crème fraîche", "1 gousse d'ail", "sel, poivre"],
         {"favori": True, "note": 5, "categorie": "Plat"}),
        ("Tarte aux pommes", ["6 pommes", "1 pâte brisée", "50 g de sucre"], {"note": 4, "categorie": "Dessert"}),
        ("Soupe de potiron", ["1 kg de potiron", "1 oignon", "20 cl de crème"], {"categorie": "Entrée"}),
        ("Omelette", ["6 œufs", "50 g de gruyère", "sel"], {"note": 2, "categorie": "Plat"}),
        ("Poireaux vinaigrette", ["4 poireaux", "2 œufs", "vinaigre", "huile"], {"categorie": "Entrée"}),
    ]:
        rs[t] = db.ajouter({"titre": t, "ingredients": ing, "portions": 4, "url": f"https://x/{t}", **extra})
    return rs


def test_produits_et_frigo():
    assert S.canon("tomates cerises") == "tomate" and S.canon("crème fraîche épaisse") == "creme"
    assert not S._correspond({"pomme"}, "pomme de terre")
    rs = _carnet()
    S.retirer_stock(tout=True)
    S.ajouter_stock("pommes de terre, crème, 3 oeufs")
    assert {s["produit"] for s in S.stock()} == {"pomme de terre", "creme", "oeuf"}
    l = S.avec_le_frigo()
    assert l[0]["titre"] == "Gratin dauphinois" and l[0]["manquants"] == ["ail"]   # sel et poivre : basiques
    assert "Tarte aux pommes" not in [x["titre"] for x in l]                         # pomme ≠ pomme de terre
    from app import app
    c = app.test_client()
    courses.supprimer(tout=True)
    assert c.post(f"/api/idees/manquants/{rs['Gratin dauphinois']['id']}").json["articles"] == 1
    assert [a["texte"] for a in courses.lister()] == ["Ail"]
    # Courses cochées -> frigo
    courses.modifier(courses.lister()[0]["id"], {"coche": True})
    j = c.post("/api/courses/ranger").json
    assert j["ranges"] == 1 and "ail" in {s["produit"] for s in j["frigo"]} and j["articles"] == []
    S.retirer_stock(tout=True)


def test_gouts_saison_et_planning():
    rs = _carnet()
    db.marquer_cuisinee(rs["Soupe de potiron"]["id"])
    pr = S.profil()
    assert "pomme de terre" in pr["aime"] and "oeuf" not in pr["aime"][:1]
    i = S.idees(mois=12)
    assert i["a_refaire"][0]["titre"] == "Gratin dauphinois"
    assert "Soupe de potiron" in [x["titre"] for x in i["saison"]]
    assert "Omelette" not in [x["titre"] for x in i["jamais"]]          # mal notée
    assert S.requetes_web(mois=12) and S.surprise()
    # Remplir la semaine : pas de dessert, pas de recette mal notée, créneaux pris respectés
    for x in planning.lister("2026-12-14"):
        planning.supprimer(x["id"])
    planning.ajouter("2026-12-15", "soir", texte="Restaurant")
    ajoutes = S.remplir_semaine("2026-12-14", ["soir"], depuis="2026-12-14")
    titres = [planning.obtenir(a["id"])["texte"] for a in ajoutes]
    assert "Tarte aux pommes" not in titres and "Omelette" not in titres
    assert len(titres) == 3 and "2026-12-15" not in [a["jour"] for a in ajoutes]
    for x in planning.lister("2026-12-14"):
        planning.supprimer(x["id"])
    for r in rs.values():
        db.supprimer(r["id"])
