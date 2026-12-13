import io, time
from unittest import mock
from PIL import Image, ImageDraw


def _photo():
    im = Image.new("RGB", (300, 200), (200, 180, 160))
    ImageDraw.Draw(im).ellipse((80, 40, 220, 180), fill=(60, 40, 30))
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


def test_une_version_par_imprimante():
    import app as A
    c = A.app.test_client()
    conf = c.post("/api/reglages", json={"imprimantes": [
        {"nom": "Epson", "modele": "escpos-80", "uri": "socket://x:9100"},
        {"nom": "Zebra", "modele": "zpl-203", "uri": "socket://y:9100", "largeur_mm": 50, "hauteur_mm": 30}]}).json["config"]
    ep, ze = [p["id"] for p in conf["imprimantes"]]
    r = c.post("/api/dither", data={"file": (io.BytesIO(_photo()), "chat.png"), "sans_ia": "1",
                                    "dither": "floyd"}).json
    assert r["ok"], r
    for _ in range(100):
        j = c.get("/api/job/" + r["job"]).json
        if j["status"] in ("done", "error"):
            break
        time.sleep(0.1)
    assert j["status"] == "done", j
    item = j["item"]
    vs = {v["printer"]: v for v in item["versions"]}
    assert set(vs) == {ep, ze}
    assert vs[ep]["w"] == 576 and (vs[ze]["w"], vs[ze]["h"]) == (400, 240)
    assert Image.open(A.GALERIE / vs[ze]["fichier"]).mode == "1"

    envoyes = []
    with mock.patch.object(A.imprimantes, "imprimer_image",
                           lambda p, img, nom: envoyes.append((p["id"], img.size)) or "job-1"):
        assert c.post(f"/api/item/{item['id']}/print", json={"printer": ze}).json["printer"] == ze
        assert c.post(f"/api/item/{item['id']}/print", json={}).json["printer"] == ep
        assert c.post("/api/print-batch", json={"ids": [item["id"]], "printer": ze}).json["ok"]
    assert envoyes[0][0] == ze and envoyes[1][0] == ep
    assert c.get("/api/gallery").json["items"][0]["versions"]


def test_ancien_element_galerie():
    import json, app as A
    iid = "1700000000_abcdef"
    Image.new("1", (576, 300), 1).save(A.GALERIE / f"{iid}_dith.png")
    (A.GALERIE / f"{iid}.json").write_text(json.dumps({"id": iid, "name": "vieux", "printer": "epson",
                                                       "w": 576, "h": 300, "ext": ".jpg"}))
    item = A.lire_item(iid)
    assert item["versions"][0]["fichier"] == f"{iid}_dith.png"
    assert A.version(item, "zebra")["printer"] == "zebra"
