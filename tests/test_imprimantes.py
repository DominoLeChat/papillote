import re
from unittest import mock
from PIL import Image
import pytest

import imprimantes as I
import tickets


def test_modeles_et_dimensions():
    assert I.dimensions(I.normaliser({"modele": "escpos-58"}))[0] == 384
    assert I.dimensions(I.normaliser({"modele": "escpos-80-512"}))[0] == 512
    w, h = I.dimensions(I.normaliser({"modele": "zpl-203"}))
    assert w % 8 == 0 and (w, h) == (808, 1218)
    w, h = I.dimensions(I.normaliser({"modele": "zpl-300", "largeur_mm": 50, "hauteur_mm": 30}))
    assert (w, h) == (584, 354)


@pytest.mark.parametrize("modele,debut", [
    ("escpos-80", b"\x1b@\x1dv0\x00"),
    ("zpl-203", b"^XA"),
    ("epl2-203", b"\r\nN\r\n"),
    ("tspl-203", b"SIZE 101.6 mm,152.4 mm"),
])
def test_encodage(modele, debut):
    p = I.normaliser({"modele": modele})
    flux = I.encoder_image(p, Image.new("L", (200, 300), 0))
    assert flux.startswith(debut)


def test_zpl_relu():
    p = I.normaliser({"modele": "zpl-203", "largeur_mm": 10, "hauteur_mm": 10})
    img = Image.new("L", (80, 80), 255)
    img.paste(0, (0, 0, 40, 80))                          # moitié gauche noire
    s = I.encoder_image(p, img).decode()
    m = re.search(r"\^GFA,(\d+),\d+,(\d+),([0-9A-F]+)", s)
    data = bytes.fromhex(m[3])
    assert int(m[1]) == len(data)
    assert data[0] == 0xFF and data[int(m[2]) - 1] == 0x00   # bit 1 = noir en ZPL


def test_config_roles_et_ids():
    c = I.enregistrer({"imprimantes": [
        {"modele": "escpos-58", "nom": "Cuisine", "uri": "serial:/dev/ttyUSB0?baud=9600"},
        {"modele": "zpl-203", "nom": "Cuisine", "uri": "usb://Zebra/ZD421"}]})
    ids = [p["id"] for p in c["imprimantes"]]
    assert ids == ["Cuisine", "Cuisine-2"]
    assert c["ticket"] == "Cuisine" and c["etiquette"] == "Cuisine-2"
    tickets.configurer(I.par_role("ticket"))
    assert (tickets.WIDTH, tickets.COLS) == (384, 32)
    assert I._serie_params(I.obtenir("Cuisine")["uri"]) == ("/dev/ttyUSB0", 9600, "dtrdsr")


def test_envoi_serie_direct():
    p = I.normaliser({"modele": "escpos-58", "uri": "serial:/dev/ttyUSB3?baud=38400"})
    with mock.patch.object(tickets, "envoyer_serie") as es:
        I.envoyer(p, b"abc")
    es.assert_called_once_with(b"abc", port="/dev/ttyUSB3", baud=38400)


def test_detection():
    sortie = """Device: uri = usb://Zebra/LP2844?serial=42A0
        class = direct
        info = Zebra LP2844
        make-and-model = Zebra LP2844
Device: uri = socket
        class = network
        info = AppSocket/HP JetDirect
Device: uri = usb://EPSON/TM-T20III?serial=X
        class = direct
        info = EPSON TM-T20III
"""
    with mock.patch.object(I, "_cmd", return_value=mock.Mock(stdout=sortie)), \
         mock.patch.object(I.glob, "glob", return_value=[]):
        t = I.detecter()
    assert [x["uri"].split("?")[0] for x in t] == ["usb://Zebra/LP2844", "usb://EPSON/TM-T20III"]
    assert [x["modele"] for x in t] == ["epl2-203", "escpos-80"]


def test_ppd_ticket():
    ppd = I._ppd(I.normaliser({"modele": "escpos-80-512", "nom": "Epson"}))
    assert "papillote-filtre" in ppd and "*DefaultResolution: 180dpi" in ppd


def test_assistant_et_modules():
    from app import app
    c = app.test_client()
    I.CONFIG.unlink(missing_ok=True)
    conf = c.get("/api/reglages").json["config"]
    # Nouvelle installation : photos et mini-jeux désactivés
    assert conf["bienvenue"] is False and conf["modules"] == {"photos": False, "jeux": False}
    ids = {p["id"] for p in c.get("/api/plugins").json["plugins"]}
    assert {"meteo", "blague"} <= ids and "sudoku" not in ids
    conf = c.post("/api/reglages", json={"bienvenue": True,
                                         "modules": {"photos": True, "jeux": True}}).json["config"]
    assert conf["bienvenue"] is True and conf["modules"] == {"photos": True, "jeux": True}
    assert "sudoku" in {p["id"] for p in c.get("/api/plugins").json["plugins"]}


def test_migration_onglets():
    import json
    I.CONFIG.write_text(json.dumps({"bienvenue": True, "onglets": {"images": True, "autres": False}}))
    c = I.charger()
    assert c["modules"] == {"photos": True, "jeux": False} and "onglets" not in c
    I.CONFIG.write_text(json.dumps({"bienvenue": True}))
    assert I.charger()["modules"] == {"photos": True, "jeux": True}   # installation existante


def test_imprimante_classique(monkeypatch):
    p = I.normaliser({"modele": "page-a4", "uri": "ipp://bureau.local/ipp/print"})
    assert p["role"] == "page" and p["langage"] == "cups" and p["airprint"] is False
    assert "A4" in I.resume(p)
    assert I.deviner_modele("HP LaserJet Pro M404") == "page-a4"
    envois = []
    monkeypatch.setattr(I.subprocess, "run", lambda args, **k: envois.append((args, k["input"])) or
                        mock.Mock(returncode=0, stdout=b"request id is bureau-3 (0 file(s))", stderr=b""))
    assert I.imprimer_pdf(p, b"%PDF-1.4 test") == "bureau-3"
    args, data = envois[0]
    assert args[:3] == ["lp", "-d", p["id"]] and "media=A4" in args and data.startswith(b"%PDF")
    with pytest.raises(ValueError):
        I.imprimer_pdf(I.normaliser({"modele": "escpos-80", "uri": "socket://x"}), b"%PDF")


def test_blague_tete_en_bas():
    from plugins import blague
    vus = {blague.tirer("cuisine") for _ in range(len(blague.CATEGORIES["cuisine"]))}
    assert len(vus) == len(blague.CATEGORIES["cuisine"])          # pas de répétition
    flux = blague.build({"genre": "devinettes"})
    assert b"\x1b{\x01" in flux and flux.index(b"\x1b{\x01") < flux.index(b"\x1b{\x00")


def test_airprint_par_imprimante(monkeypatch):
    import json
    c = I.charger()
    I.CONFIG.write_text(json.dumps({**c, "airprint": False, "wifi_ssid": "x", "imprimantes": [
        {"nom": "Epson", "modele": "escpos-80", "uri": "socket://a:9100", "airprint": True}]}))
    c = I.charger()
    assert "airprint" not in c and "wifi_ssid" not in c
    assert c["imprimantes"][0]["airprint"] is False           # ancien réglage global respecté
    cmds = []
    monkeypatch.setenv("PAPILLOTE_CUPS", "1")
    monkeypatch.setattr(I, "_cmd", lambda *a, **k: cmds.append(a) or type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    c["imprimantes"][0]["airprint"] = True
    I.enregistrer(c)
    I.appliquer_cups()
    assert any("printer-is-shared=true" in a for a in cmds)
    assert ("cupsctl", "--share-printers") in cmds
