"""Recherche par envies, panier drive, dernières courses -> frigo."""
from email.message import EmailMessage
from recettes import db, courses, suggestions as S, envies as E, drive as D, achats as A


def _carnet():
    for r in db.chercher(limite=1000):
        db.supprimer(r["id"])
    rs = {}
    for t, ing, extra in [
        ("Gratin dauphinois", ["1 kg de pommes de terre", "50 cl de crème fraîche", "1 gousse d'ail"],
         {"favori": True, "note": 5, "categorie": "Plat principal", "total_min": 75}),
        ("Poulet curry coco", ["4 blancs de poulet", "40 cl de lait de coco", "2 c. à soupe de curry", "1 oignon"],
         {"categorie": "Plat principal", "total_min": 25}),
        ("Salade grecque", ["2 tomates", "1 concombre", "200 g de feta", "olives"],
         {"categorie": "Entrée", "total_min": 10}),
        ("Mousse au chocolat", ["200 g de chocolat noir", "6 œufs", "sucre"], {"categorie": "Dessert", "total_min": 20}),
        ("Risotto aux champignons", ["300 g de riz", "250 g de champignons", "parmesan", "bouillon"],
         {"categorie": "Plat principal", "total_min": 35}),
        ("Lasagnes bolognaise", ["lasagnes", "500 g de bœuf haché", "coulis de tomate", "emmental"],
         {"categorie": "Plat principal", "total_min": 90, "note": 4}),
    ]:
        rs[t] = db.ajouter({"titre": t, "ingredients": ing, "portions": 4, "url": f"https://x/{t}", **extra})
    return rs


def titres(q):
    return [r["titre"] for r in E.chercher(q)["recettes"]]


def test_comprendre():
    c = E.comprendre("un plat réconfortant avec ce que j'ai au frigo, rapide, sans champignons")
    assert c["frigo"] and c["temps_max"] == 30 and c["ambiances"] == ["reconfortant"] and c["exclus"] == ["champignon"]
    c = E.comprendre("quelque chose de léger sans fromage ni crème en moins de 20 minutes")
    assert c["temps_max"] == 20 and set(c["exclus"]) == {"fromage", "creme"} and "leger" in c["ambiances"]
    c = E.comprendre("végétarien épicé")
    assert c["regimes"] == ["vegetarien"] and c["ambiances"] == ["epice"] and not c["mots"]
    c = E.comprendre("pâtes à la crème fraîche")
    assert c["ingredients"] == ["pate", "creme"] and not c["ambiances"]
    c = E.comprendre("sans prise de tête avec des patates")
    assert c["facile"] and c["ingredients"] == ["pomme de terre"] and not c["exclus"]
    assert not E.est_naturelle(E.comprendre("poulet curry"))


def test_chercher_carnet():
    _carnet()
    S.retirer_stock(tout=True)
    assert titres("dessert au chocolat")[0] == "Mousse au chocolat"
    assert titres("asiatique avec du poulet")[0] == "Poulet curry coco"
    t = titres("végétarien")
    assert "Lasagnes bolognaise" not in t and "Poulet curry coco" not in t and "Salade grecque" in t
    assert "Risotto aux champignons" not in titres("italien sans champignons")
    assert set(titres("rapide")) == {"Poulet curry coco", "Salade grecque", "Mousse au chocolat"}
    assert titres("un truc réconfortant")[0] in ("Gratin dauphinois", "Lasagnes bolognaise")
    S.ajouter_stock("tomates, concombre, feta")
    assert titres("avec ce que j'ai dans le frigo")[0] == "Salade grecque"
    assert E.chercher("un plat réconfortant")["requete_web"] == "gratin"
    # la recherche du carnet comprend aussi le langage courant
    from app import app
    j = app.test_client().get("/api/recettes?q=rapide+sans+chocolat").json
    assert {r["titre"] for r in j["recettes"]} == {"Poulet curry coco", "Salade grecque"} and "≤ 30 min" in j["compris"]
    j = app.test_client().get("/api/recettes?q=zzzz").json
    assert j["recettes"] == []
    S.retirer_stock(tout=True)
    for r in db.chercher(limite=1000):
        db.supprimer(r["id"])


def test_drive():
    assert D.terme("4 grosses tomates bien mûres") == "Tomates"
    assert D.terme("200 g de lardons fumés") == "Lardons fumés"
    assert D.magasin("https://fd5-courses.leclercdrive.fr/magasin-063101-063101-Clermont/rayon-123.aspx?x=1") \
        == "https://fd5-courses.leclercdrive.fr/magasin-063101-063101-Clermont"
    courses.supprimer(tout=True)
    courses.ajouter("500 g de tomates cerises")
    from app import app
    c = app.test_client()
    j = c.post("/api/drive/reglages", json={"enseigne": "auchan"}).json
    a = j["articles"][0]
    assert a["lien"] == "https://www.auchan.fr/recherche?text=Tomates%20cerises"
    j = c.post("/api/drive/produit", json={"cle": a["cle"], "url": "https://www.auchan.fr/p/tomates-123"}).json
    assert j["articles"][0]["produit"]["url"].endswith("tomates-123")
    j = c.post("/api/drive/reglages", json={"enseigne": "leclerc"}).json
    assert j["articles"][0]["lien"] == "" and j["articles"][0]["produit"] is None      # magasin à choisir
    j = c.post("/api/drive/reglages", json={"magasin": "fd5-courses.leclercdrive.fr/magasin-1-1-X/"}).json
    assert j["articles"][0]["lien"].startswith("https://fd5-courses.leclercdrive.fr/magasin-1-1-X/recherche.aspx?TexteRecherche=Tomates")
    assert c.post("/api/drive/reglages", json={"modeles": {"leclerc": "https://exemple.fr/"}}).status_code == 400
    courses.supprimer(tout=True)


COMMANDE = """Votre commande n° 123456 est prête !
Retrait le 18/12 à 18h00 - Drive Intermarché
2 x Lait demi-écrémé UHT LACTEL 6x1L     8,94 €
Tomates cerises barquette 250g    2,49 €
Filet de poulet x2 400g    6,90 €
Chips saveur poulet rôti 150g   1,99 €
Lessive liquide Le Chat 2L   9,90 €
Papier cuisson 3m     1,20 €
Crème fraîche épaisse 30% 20cl     1,35 €
Total TTC    32,77 €"""


def test_lire_commande():
    l = A.lire(COMMANDE)
    assert [p["produit"] for p in l] == ["lait", "tomate", "poulet", "creme"]
    assert l[1]["texte"] == "Tomate" and "LACTEL" in l[0]["ligne"]


def test_mail_et_rangement():
    m = EmailMessage()
    m["From"], m["Subject"] = "Intermarché <commande@intermarche.com>", "Votre commande est prête"
    m.set_content("texte court")
    m.add_alternative("<html><body><table>" + "".join(f"<tr><td>{l}</td></tr>" for l in COMMANDE.splitlines())
                      + "</table></body></html>", subtype="html")
    assert [p["produit"] for p in A.lire(A.texte_fichier("commande.eml", bytes(m)))] == ["lait", "tomate", "poulet", "creme"]
    S.retirer_stock(tout=True)
    S.ajouter_stock("lait")
    from app import app
    c = app.test_client()
    j = c.post("/api/achats/lire", json={"texte": COMMANDE}).json
    assert j["produits"][0]["deja"] and not j["produits"][1]["deja"]
    j = c.post("/api/achats/ranger", json={"produits": j["produits"], "origine": "Intermarché 18/12"}).json
    assert j["ajoutes"] == 3 and {s["produit"] for s in j["frigo"]} == {"lait", "tomate", "poulet", "creme"}
    assert next(s for s in j["frigo"] if s["produit"] == "poulet")["origine"] == "Intermarché 18/12"
    r = c.post("/api/achats/mail", json={"utilisateur": "moi@gmail.com", "mot_de_passe": "abcd efgh"}).json
    assert r["reglages"]["serveur"] == "imap.gmail.com" and r["reglages"]["mot_de_passe_defini"]
    assert "mot_de_passe" not in r["reglages"] and A.reglages_mail()["mot_de_passe"] == "abcdefgh"
    S.retirer_stock(tout=True)
