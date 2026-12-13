from pathlib import Path
import pytest

from recettes import db, importer, impression, recherche_web
from recettes.quantites import echelle

FIX = Path(__file__).parent / "fixtures"
URL = "https://www.marmiton.org/recettes/recette_gratin-dauphinois_12345.aspx"


@pytest.mark.parametrize("entree,facteur,attendu", [
    ("200 g de farine", 1.5, "300 g de farine"),
    ("3 oeufs", 2, "6 oeufs"),
    ("1/2 litre de lait", 2, "1 litre de lait"),
    ("1,5 kg de pommes", 2, "3 kg de pommes"),
    ("2 à 3 gousses d'ail", 2, "4 à 6 gousses d'ail"),
    ("2 gousses d'ail", 4 / 6, "1,5 gousses d'ail"),
    ("sel, poivre", 3, "sel, poivre"),
    ("½ citron", 2, "1 citron"),
])
def test_echelle(entree, facteur, attendu):
    assert echelle(entree, facteur) == attendu


def test_analyse_jsonld():
    r = importer.analyser((FIX / "recette_jsonld.html").read_text(), URL)
    assert r["titre"] == "Gratin dauphinois de grand-mère"
    assert r["portions"] == 6 and r["total_min"] == 95
    assert len(r["ingredients"]) == 7 and len(r["etapes"]) == 4
    assert r["source"] == "marmiton.org"


def test_page_sans_recette():
    with pytest.raises(ValueError):
        importer.analyser("<html><body>rien</body></html>", "https://exemple.test/")


def test_bibliotheque_et_recherche():
    r = db.ajouter(importer.analyser((FIX / "recette_jsonld.html").read_text(), URL))
    db.modifier(r["id"], {"favori": True, "note": 4, "tags": ["hiver"], "commentaire": "gruyère"})
    assert [x["id"] for x in db.chercher("dauphi")] == [r["id"]]
    assert [x["id"] for x in db.chercher("creme")] == [r["id"]]      # sans accent
    assert [x["id"] for x in db.chercher("gruyere")] == [r["id"]]    # notes perso
    assert db.chercher(favoris=True, note_min=4, tag="hiver", temps_max=120)
    assert not db.chercher(temps_max=30)
    # Ré-import : contenu mis à jour, données perso conservées
    db.ajouter({**db.obtenir(r["id"]), "titre": "Gratin v2", "favori": False, "note": 0})
    x = db.obtenir(r["id"])
    assert x["titre"] == "Gratin v2" and x["favori"] and x["note"] == 4


def test_ticket_et_apercu():
    r = db.chercher("gratin")[0]
    r = db.obtenir(r["id"])
    blocs = impression.mise_en_page(r, impression.Options(portions=3))
    flux = impression.escpos(blocs)
    texte = flux.decode("cp858")
    assert flux.startswith(b"\x1b@") and "1 gousses d'ail" in texte
    assert impression.apercu_png(blocs)[:4] == b"\x89PNG"


def test_extraction_resultats_web():
    html = '''<a href="/recettes/recette_gratin-facile_12.aspx"><img data-src="https://i.test/a.jpg">
              <h4>Gratin facile</h4></a>
              <a href="https://www.marmiton.org/recettes/recette_tarte-aux-pommes_99.aspx?x=1">Voir</a>
              <a href="/autre/page.aspx">Pas une recette</a>'''
    res = recherche_web.extraire_resultats(
        html, "https://www.marmiton.org/recettes/recherche.aspx?aqt=g",
        recherche_web.SOURCES[0]["lien"], 10)
    assert [r["titre"] for r in res] == ["Gratin facile", "Tarte aux pommes"]
    assert res[0]["image"] == "https://i.test/a.jpg"


def test_api():
    from app import app
    c = app.test_client()
    j = c.post("/api/recettes", json={"titre": "Crêpes", "portions": 4,
               "ingredients": "250 g de farine\n4 oeufs", "etapes": "Mélanger\nCuire"}).json
    rid = j["recette"]["id"]
    assert c.get("/api/recettes?q=crepes").json["recettes"][0]["id"] == rid
    assert c.patch(f"/api/recettes/{rid}", json={"note": 5}).json["recette"]["note"] == 5
    assert c.get(f"/api/recettes/{rid}/apercu.png?portions=8").mimetype == "image/png"
    assert c.get("/").status_code == 200
    assert c.delete(f"/api/recettes/{rid}").json["ok"]


def test_pertinence_web():
    mots = recherche_web.mots_cles("Poké bowl")
    assert mots == ["poke", "bowl"]
    ok = {"titre": "Poke bowl au saumon", "url": "https://x/recette/1-poke-bowl"}
    pluriel = {"titre": "Bowls végétariens", "url": "https://x/r/2"}
    hors = {"titre": "Crêpes faciles", "url": "https://www.cuisineaz.com/recettes/crepes-faciles-1.aspx"}
    assert recherche_web.pertinent(ok, mots) and recherche_web.pertinent(pluriel, mots)
    assert not recherche_web.pertinent(hors, mots)
    assert recherche_web.pertinent(hors, recherche_web.mots_cles("crêpe"))


def test_images_srcset_et_voisines():
    html = '''<li><picture><source data-srcset="/p/a-320.webp 320w, /p/a-640.webp 640w">
              <img src="data:image/gif;base64,xx"></picture>
              <a href="/recettes/recette_gratin_1.aspx">Gratin dauphinois</a></li>'''
    res = recherche_web.extraire_resultats(
        html, "https://www.marmiton.org/r", recherche_web.SOURCES[0]["lien"], 10)
    assert res[0]["image"] == "https://www.marmiton.org/p/a-640.webp"


def test_infos_page():
    page = '''<meta property="og:image" content="https://i.test/og.jpg">
      <script type="application/ld+json">{"@type":"Recipe","name":"X","totalTime":"PT1H5M",
      "aggregateRating":{"ratingValue":"4,6","ratingCount":"212"}}</script>'''
    i = recherche_web.infos_page(page, "https://x.test/r")
    assert i == {"image_url": "https://i.test/og.jpg", "total_min": 65, "note": 4.6, "avis": 212}


def test_cache_vignettes_limite_et_priorites(tmp_path, monkeypatch):
    import io, os
    from PIL import Image
    monkeypatch.setattr(recherche_web, "CACHE_DIR", str(tmp_path))
    recherche_web.vider()

    def faux_telecharger(url, timeout=15, cookie=""):
        b = io.BytesIO(); Image.effect_noise((480, 360), 80).convert("RGB").save(b, "JPEG", quality=95)
        return b.getvalue()
    monkeypatch.setattr(recherche_web, "telecharger", faux_telecharger)
    urls = [f"https://x.test/r/{i}" for i in range(6)]
    fav = db.ajouter({"url": urls[0], "titre": "Favorite", "ingredients": ["x"], "etapes": ["y"]})
    db.modifier(fav["id"], {"favori": 1})
    for u in urls:
        recherche_web.compter(u)
    for _ in range(5):
        recherche_web.compter(urls[1])                 # la plus consultée
    monkeypatch.setattr(recherche_web, "ranger", lambda limite=None: 0)
    for u in urls:
        recherche_web._vignette("https://img.test/a.jpg", u)
    monkeypatch.undo()
    monkeypatch.setattr(recherche_web, "CACHE_DIR", str(tmp_path))
    taille = recherche_web.etat()["octets"]
    assert recherche_web.ranger(limite=int(taille * 0.5)) >= 3
    restants = {f[:-4] for f in os.listdir(tmp_path)}
    assert recherche_web.cle(urls[0]) in restants and recherche_web.cle(urls[1]) in restants
    assert recherche_web.etat()["octets"] <= taille * 0.5


def test_titre_ticket_double_hauteur_seulement():
    r = {"titre": "Gratin dauphinois de la grand-mère", "ingredients": ["1 kg de pommes de terre"],
         "etapes": ["Cuire"], "portions": 4}
    blocs = impression.mise_en_page(r, impression.Options())
    titre = next(b for b in blocs if b.texte == r["titre"])
    assert titre.haut and not titre.double
    flux = impression.escpos(blocs)
    assert b"\x1d!\x01" in flux and b"\x1d!\x11" not in flux.split(b"Gratin")[0][-20:]
    assert impression.apercu_png(blocs)[:4] == b"\x89PNG"
