"""Fiches A4 (PDF), impression sur imprimante classique, options."""
from unittest import mock
import json

import documents
import imprimantes as I
from recettes import db, impression

RECETTE = {"titre": "Gratin dauphinois de mamie", "portions": 4, "prep_min": 20, "cuisson_min": 60,
           "ingredients": ["1 kg de pommes de terre", "50 cl de crème", "½ gousse d'ail"],
           "etapes": ["Éplucher les pommes de terre.", "Cuire 1 h à 160 °C."] * 6,
           "commentaire": "Doubler l'ail.", "url": "https://exemple.fr/gratin", "source": "exemple.fr"}


def test_pdf_recette_courses_menu():
    pdf = documents.recette(RECETTE, impression.Options(portions=8))
    assert pdf.startswith(b"%PDF") and len(pdf) > 2000
    assert documents.courses([("Crèmerie", [{"texte": "crème", "quantite": "50 cl"}])]).startswith(b"%PDF")
    assert documents.menu([("Lundi 14", [("Soir", "Gratin")]), ("Mardi 15", [])]).startswith(b"%PDF")
    png = documents.apercu_png(pdf)
    assert png is None or png.startswith(b"\x89PNG")


def test_options_depuis_texte():
    o = impression.Options.depuis({"photo": "0", "qr": "1", "imprimante": "bureau", "portions": "6"})
    assert o.photo is False and o.qr is True and o.imprimante == "bureau" and o.portions == 6


def test_recette_sur_imprimante_classique(monkeypatch):
    from app import app
    I.enregistrer({"imprimantes": [{"nom": "Bureau", "modele": "page-a4", "uri": "ipp://b/ipp/print"}]})
    r = db.ajouter({**RECETTE, "url": "https://exemple.fr/gratin-a4"})
    envoyes = []
    monkeypatch.setattr(I, "imprimer_pdf", lambda p, pdf, titre="", copies=1: envoyes.append((p["id"], pdf)) or "ok")
    c = app.test_client()
    j = c.post(f"/api/recettes/{r['id']}/imprimer", json={"options": {}}).json
    assert j["ok"] and j["role"] == "page" and envoyes[0][1].startswith(b"%PDF")
    rep = c.get(f"/api/recettes/{r['id']}/fiche.pdf?photo=0")
    assert rep.status_code == 200 and rep.data.startswith(b"%PDF")
    # Sans imprimante du tout : message clair, le PDF reste disponible
    I.enregistrer({"imprimantes": []})
    j = c.post(f"/api/recettes/{r['id']}/imprimer", json={"options": {}})
    assert j.status_code == 500 and "PDF" in j.json["error"]
    db.supprimer(r["id"])
