# -*- coding: utf-8 -*-
"""Comic strip : bande xkcd aléatoire (API JSON officielle et stable).
Les images sont hautes -> parfait pour un long ticket. Humour en anglais."""
import io, random, textwrap
from PIL import Image
import tickets
from tickets import txt, INIT, CP858, ALIGN_C, BOLD_ON, BOLD_OFF, DOUBLE, \
                    NORMAL, FEED_CUT, COLS
from plugins._commun import http_json, http_bytes

PLUGIN = {"id": "comic", "categorie": "quotidien", "name": "Comic strip", "icon": "😄",
          "desc": "Une bande xkcd au hasard (EN)", "params": []}

def build(params: dict) -> bytes:
    dernier = http_json("https://xkcd.com/info.0.json")["num"]
    n = random.randint(1, dernier)
    c = http_json(f"https://xkcd.com/{n}/info.0.json")
    img = Image.open(io.BytesIO(http_bytes(c["img"]))).convert("L")
    # Largeur 512, hauteur libre (ticket long assumé), tramage Floyd
    img = img.resize((tickets.WIDTH, max(1, round(img.height * tickets.WIDTH / img.width))),
                     Image.LANCZOS)
    img1 = img.convert("1", dither=Image.Dither.FLOYDSTEINBERG)

    doc = bytearray(INIT + tickets.CP858 + ALIGN_C)
    doc += BOLD_ON + DOUBLE + txt(f"xkcd #{n}") + b"\n" + NORMAL + BOLD_OFF
    doc += txt(c["title"]) + b"\n\n"
    doc += tickets._raster(img1) + b"\n"
    for l in textwrap.wrap(c.get("alt", ""), tickets.COLS):     # la punchline cachée
        doc += txt(l) + b"\n"
    doc += tickets.FEED_CUT
    return bytes(doc)
